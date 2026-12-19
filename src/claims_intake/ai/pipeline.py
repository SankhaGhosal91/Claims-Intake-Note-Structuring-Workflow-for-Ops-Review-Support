"""AI enrichment pipeline (orchestrates Steps 19, 21, 22).

Takes each Phase-3 processed note and adds the generated + verified layer: a narrative
summary and handoff note (Step 19), a grounding check (Step 21), and a confidence
level + refined manual-review decision (Step 22). It fills the ``processed_notes``
columns that Phase 3 deliberately left empty, keeping generated text separate from the
extracted facts.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from claims_intake.ai.backends import LLMBackend, get_backend
from claims_intake.ai.confidence import score_confidence
from claims_intake.ai.grounding import verify_grounding
from claims_intake.ai.narrative import generate_narrative
from claims_intake.common.logging import get_logger
from claims_intake.db import get_connection
from claims_intake.ingestion.normalize import normalize_document
from claims_intake.processing.models import Discrepancy, DocumentMention, ProcessedNote

log = get_logger(__name__)


@dataclass
class EnrichedNote:
    claim_note_id: str
    short_incident_summary: str
    reviewer_handoff_note: str
    source_grounding_note: str
    confidence_level: str
    manual_review_required: str
    generated_by: str


def _load_processed_note(conn, claim_note_id: str) -> ProcessedNote:
    row = conn.execute("SELECT * FROM processed_notes WHERE claim_note_id=?",
                       (claim_note_id,)).fetchone()
    if row is None:
        raise KeyError(f"note not processed yet (run Phase 3 first): {claim_note_id}")
    disc = [Discrepancy(rule_code=d["rule_code"], severity=d["severity"], detail=d["detail"])
            for d in conn.execute("SELECT rule_code, severity, detail FROM discrepancies "
                                  "WHERE claim_note_id=?", (claim_note_id,))]
    mentions = [DocumentMention(**m) for m in
                json.loads(row["supporting_document_mentions"] or "[]")]
    return ProcessedNote(
        claim_note_id=claim_note_id,
        detected_claim_category=row["detected_claim_category"],
        extracted_key_fields=json.loads(row["extracted_key_fields"] or "{}"),
        supporting_document_mentions=mentions,
        missing_information_flags=json.loads(row["missing_information_flags"] or "[]"),
        discrepancies=disc,
        urgency_indicator=row["urgency_indicator"],
        recommended_reviewer_queue=row["recommended_reviewer_queue"],
        manual_review_required=row["manual_review_required"] or "No",
    )


def enrich_note(claim_note_id: str, *, backend: LLMBackend | None = None, db_path=None) -> EnrichedNote:
    backend = backend or get_backend()
    with get_connection(db_path) as conn:
        note = _load_processed_note(conn, claim_note_id)
        raw = conn.execute("SELECT intake_note_text, normalized_text, ocr_used "
                           "FROM raw_notes WHERE claim_note_id=?", (claim_note_id,)).fetchone()
        source_text = raw["normalized_text"] or normalize_document(raw["intake_note_text"]).normalized
        ocr_used = bool(raw["ocr_used"])

        # Step 19 — generate
        narr = generate_narrative(note, backend)

        # Step 21 — verify against source + provenance-backed extracted facts + category
        grounded_values = [v for v in note.extracted_key_fields.values()
                           if v not in ("missing", "invalid")]
        if note.detected_claim_category:
            grounded_values.append(note.detected_claim_category)
        grounded_values.append(claim_note_id)      # the record's own id is a known fact
        grounding = verify_grounding(
            f"{narr.short_incident_summary} {narr.reviewer_handoff_note}",
            source_text, grounded_values)

        # Step 22 — confidence + final manual-review decision
        conf = score_confidence(note, grounding, ocr_used)

        conn.execute(
            "UPDATE processed_notes SET short_incident_summary=?, reviewer_handoff_note=?,"
            " source_grounding_note=?, confidence_level=?, manual_review_required=? "
            "WHERE claim_note_id=?",
            (narr.short_incident_summary, narr.reviewer_handoff_note, grounding.note,
             conf.level, conf.manual_review_required, claim_note_id))
        conn.execute(
            "INSERT INTO audit_log(claim_note_id, stage, level, message, payload) "
            "VALUES (?,?,?,?,?)",
            (claim_note_id, "ai_enrichment", "info", "narrative + grounding + confidence",
             json.dumps({"generated_by": narr.generated_by, "grounded": grounding.grounded,
                         "grounding_ratio": grounding.ratio, "confidence": conf.level,
                         "confidence_score": conf.score, "manual_review": conf.manual_review_required,
                         "reasons": conf.reasons})))

    return EnrichedNote(claim_note_id, narr.short_incident_summary, narr.reviewer_handoff_note,
                        grounding.note, conf.level, conf.manual_review_required, narr.generated_by)


def enrich_all(*, backend: LLMBackend | None = None, db_path=None,
               limit: int | None = None) -> list[EnrichedNote]:
    backend = backend or get_backend()
    with get_connection(db_path) as conn:
        ids = [r["claim_note_id"] for r in conn.execute(
            "SELECT claim_note_id FROM processed_notes ORDER BY claim_note_id"
            + (f" LIMIT {int(limit)}" if limit else ""))]
    results = [enrich_note(i, backend=backend, db_path=db_path) for i in ids]
    log.info("Enriched %d notes (backend=%s)", len(results), backend.name)
    return results
