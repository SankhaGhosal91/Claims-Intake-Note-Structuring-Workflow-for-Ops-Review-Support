"""RAG Assistant (Step 29).

Answers natural-language questions about the claims by *retrieving* the most relevant
note excerpts (MiniLM / local embeddings) and asking the LLM to answer using ONLY those
excerpts, citing the claim IDs it used. This is retrieval-augmented generation: the
model may phrase, but it is grounded in real retrieved notes and must cite them.

Safety:
  * The context handed to the model is real note text with explicit [CI-...] tags.
  * The system prompt forbids using outside knowledge and requires citations.
  * With the template backend (no key) it degrades to an *extractive* answer — it
    returns the retrieved excerpts and their IDs without synthesis, so it still never
    fabricates.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from claims_intake.ai.backends import LLMBackend, TemplateBackend, get_backend
from claims_intake.ai.retrieval import semantic_search
from claims_intake.common.logging import get_logger
from claims_intake.db import get_connection

log = get_logger(__name__)

_SYSTEM = (
    "You are a claims-intake analyst assistant. Answer ONLY from the provided claim "
    "excerpts. Do not use outside knowledge or invent details. Cite the claim IDs you "
    "use in square brackets, e.g. [CI-2026-0002]. If the excerpts do not contain the "
    "answer, say so plainly. You never make claim decisions."
)


@dataclass
class RagAnswer:
    question: str
    answer: str
    sources: list[dict] = field(default_factory=list)      # [{claim_note_id, score, snippet}]
    generated_by: str = "template"


def _retrieve(question: str, k: int) -> list[dict]:
    # ensure an index exists (auto-build on first use)
    with get_connection() as c:
        empty = c.execute("SELECT COUNT(*) n FROM note_chunks").fetchone()["n"] == 0
    if empty:
        from claims_intake.ai.retrieval import build_index
        build_index()
    return [{"claim_note_id": h.claim_note_id, "score": round(h.score, 3), "snippet": h.snippet}
            for h in semantic_search(question, k=k)]


def _context_block(sources: list[dict]) -> str:
    return "\n".join(f"[{s['claim_note_id']}] {s['snippet']}" for s in sources)


def _extractive_answer(question: str, sources: list[dict]) -> str:
    """No-LLM fallback: report what was retrieved, without synthesis."""
    if not sources:
        return "No relevant claims were found for that question."
    ids = ", ".join(s["claim_note_id"] for s in sources)
    lines = [f"Found {len(sources)} relevant claim(s): {ids}.",
             "Most relevant excerpts:"]
    lines += [f"  [{s['claim_note_id']}] {s['snippet']}" for s in sources[:3]]
    lines.append("(Set an LLM backend — e.g. groq — for a synthesized answer.)")
    return "\n".join(lines)


def ask(question: str, *, k: int = 5, backend: LLMBackend | None = None) -> RagAnswer:
    """Answer a question about the claims, grounded in retrieved excerpts."""
    backend = backend or get_backend()
    sources = _retrieve(question, k)

    if isinstance(backend, TemplateBackend) or backend.name == "template" or not sources:
        return RagAnswer(question=question, answer=_extractive_answer(question, sources),
                         sources=sources, generated_by="template")

    prompt = (f"Claim excerpts:\n{_context_block(sources)}\n\n"
              f"Question: {question}\n\n"
              "Answer using only the excerpts above, citing claim IDs in brackets.")
    try:
        answer = backend.generate(prompt, system=_SYSTEM)
    except Exception as e:  # noqa: BLE001 — never crash; fall back to extractive
        log.warning("RAG LLM call failed (%s); returning extractive answer", e)
        return RagAnswer(question=question, answer=_extractive_answer(question, sources),
                         sources=sources, generated_by="template")
    return RagAnswer(question=question, answer=answer, sources=sources,
                     generated_by=backend.name)
