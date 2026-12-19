"""Narrative Generation Agent (Step 19).

Produces the two pieces of *generated* text a reviewer reads: a short incident
summary and a concise handoff note. Two paths, same output shape:

* template path — assembles sentences directly from the extracted facts. Cannot
  hallucinate because it only arranges values it was given.
* LLM path (Gemini/Ollama) — a tightly constrained prompt that is handed ONLY the
  extracted facts and is told never to invent anything. Its output is then checked by
  the grounding engine (Step 21) before it is trusted.

Either way, generated text is kept separate from the extracted facts.
"""
from __future__ import annotations

from dataclasses import dataclass

from claims_intake.ai.backends import LLMBackend, TemplateBackend
from claims_intake.processing.models import ProcessedNote


@dataclass
class Narrative:
    short_incident_summary: str
    reviewer_handoff_note: str
    generated_by: str            # 'template' | 'gemini' | 'ollama'


_SYSTEM = (
    "You are a claims intake assistant that prepares first-pass handoff notes for human "
    "reviewers. You NEVER make claim decisions, assess liability, or approve/reject. You "
    "use ONLY the facts provided. If a fact is marked missing or invalid, say so plainly "
    "— never guess or fill it in. Keep it to 2-3 short sentences per section."
)


def _facts_block(note: ProcessedNote) -> str:
    f = note.extracted_key_fields
    docs = ", ".join(
        f"{m.surface_text}{'' if m.available else ' (not available)'}"
        for m in note.supporting_document_mentions) or "none mentioned"
    disc = "; ".join(f"{d.rule_code} ({d.severity})" for d in note.discrepancies) or "none"
    missing = ", ".join(note.missing_information_flags) or "none"
    return (
        f"claim_note_id: {note.claim_note_id}\n"
        f"claim_category: {note.detected_claim_category or 'undetermined'}\n"
        f"policy_reference: {f.get('policy_reference')}\n"
        f"claimant_reference: {f.get('claimant_reference')}\n"
        f"incident_date: {f.get('incident_date')}\n"
        f"location: {f.get('location')}\n"
        f"amount_or_estimate: {f.get('amount_or_estimate')}\n"
        f"supporting_documents: {docs}\n"
        f"missing_information: {missing}\n"
        f"discrepancies: {disc}\n"
        f"recommended_queue: {note.recommended_reviewer_queue}\n"
    )


def _template_narrative(note: ProcessedNote) -> Narrative:
    f = note.extracted_key_fields
    cat = note.detected_claim_category or "Unclassified"

    def val(name):
        v = f.get(name)
        return v if v not in (None, "missing", "invalid") else f"[{v or 'missing'}]"

    summary = (
        f"{cat} claim {note.claim_note_id}. "
        f"Policy {val('policy_reference')}, claimant {val('claimant_reference')}; "
        f"incident dated {val('incident_date')} at {val('location')}. "
        f"Amount/estimate: {val('amount_or_estimate')}."
    )

    parts: list[str] = []
    if note.recommended_reviewer_queue == "Manual Clarification Queue":
        parts.append("Hold for manual clarification.")
    else:
        parts.append(f"Route to {note.recommended_reviewer_queue}.")
    if note.discrepancies:
        parts.append("Issues: " + "; ".join(d.detail for d in note.discrepancies) + ".")
    if note.missing_information_flags:
        parts.append("Still needed: " + ", ".join(note.missing_information_flags) + ".")
    if not note.discrepancies and not note.missing_information_flags:
        parts.append("All key fields present; no discrepancies detected.")
    handoff = " ".join(parts)

    return Narrative(short_incident_summary=summary, reviewer_handoff_note=handoff,
                     generated_by="template")


def _llm_narrative(note: ProcessedNote, backend: LLMBackend) -> Narrative:
    facts = _facts_block(note)
    # ONE call produces both sections (halves request volume vs. two calls) —
    # important for rate-limited free tiers.
    prompt = (
        f"{facts}\n"
        "Using ONLY the facts above, produce exactly two labelled sections:\n"
        "SUMMARY: a 2-3 sentence factual incident summary.\n"
        "HANDOFF: a concise reviewer handoff note (what to do next, what is missing, "
        "any discrepancies).\n"
        "Output exactly in the form 'SUMMARY: ...' then 'HANDOFF: ...'."
    )
    text = backend.generate(prompt, system=_SYSTEM)

    summary, handoff = _split_sections(text)
    # if the model didn't follow the format, fall back to the template for structure
    if not summary or not handoff:
        tmpl = _template_narrative(note)
        summary = summary or tmpl.short_incident_summary
        handoff = handoff or tmpl.reviewer_handoff_note
    return Narrative(short_incident_summary=summary, reviewer_handoff_note=handoff,
                     generated_by=backend.name)


def _split_sections(text: str) -> tuple[str, str]:
    """Split 'SUMMARY: ... HANDOFF: ...' into its two parts (tolerant of formatting)."""
    import re
    m = re.search(r"summary\s*:\s*(.+?)\s*handoff\s*:\s*(.+)", text,
                  re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return text.strip(), ""


def generate_narrative(note: ProcessedNote, backend: LLMBackend | None = None) -> Narrative:
    """Generate narrative via the template (default) or an LLM backend."""
    backend = backend or TemplateBackend()
    if backend.name == "template":
        return _template_narrative(note)
    try:
        return _llm_narrative(note, backend)
    except Exception:  # noqa: BLE001 — on any LLM failure, fall back to the safe template
        return _template_narrative(note)
