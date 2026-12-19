"""Duplicate Detection Engine (Step 23).

Phase 2 caught *exact* re-ingestion via content hash. This catches *near*-duplicates:
the same claim arriving twice through different channels, or as a clean document and a
noisy scan, where the text differs slightly but the claim is the same.

Two signals, combined:
  * text similarity — token Jaccard + sequence ratio on normalized text (offline);
  * reference match — a shared claimant reference is a strong duplicate signal.
An optional semantic mode uses embeddings (MiniLM) for meaning-level matching.

Matches are written to ``duplicate_links`` (the later note recorded as a duplicate of
the earlier one). This never deletes anything — it links, for a human to adjudicate.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from claims_intake.common.logging import get_logger
from claims_intake.db import get_connection
from claims_intake.ingestion.normalize import normalize_document

log = get_logger(__name__)

_TOKEN = re.compile(r"[a-z0-9][a-z0-9\-]{1,}")
_REF = re.compile(r"\b(?:POL|CLMNT)-\d+\b", re.I)


@dataclass
class DuplicatePair:
    claim_note_id: str
    duplicate_of: str
    score: float
    method: str
    detail: str = ""


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.lower()))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _text_similarity(t1: str, t2: str) -> float:
    """Blend token-set overlap with sequence ratio (both 0..1)."""
    jac = _jaccard(_tokens(t1), _tokens(t2))
    seq = SequenceMatcher(None, t1, t2).ratio()
    return round(0.6 * jac + 0.4 * seq, 3)


def _shared_refs(t1: str, t2: str) -> set[str]:
    return {m.upper() for m in _REF.findall(t1)} & {m.upper() for m in _REF.findall(t2)}


def detect_duplicates(*, threshold: float = 0.80, method: str = "fuzzy",
                      db_path=None) -> list[DuplicatePair]:
    """Find near-duplicate note pairs and record them in duplicate_links.

    method: 'fuzzy' (offline text similarity) or 'semantic' (embedding cosine).
    A shared claimant reference boosts the score (strong duplicate signal).
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT claim_note_id, intake_note_text, normalized_text FROM raw_notes "
            "ORDER BY claim_note_id").fetchall()
    notes = [(r["claim_note_id"],
              r["normalized_text"] or normalize_document(r["intake_note_text"]).normalized)
             for r in rows]

    sem_vecs = None
    if method == "semantic":
        from claims_intake.ai.embeddings import get_embedder
        emb = get_embedder()
        sem_vecs = emb.embed([t for _, t in notes])

    pairs: list[DuplicatePair] = []
    for i in range(len(notes)):
        id_i, txt_i = notes[i]
        for j in range(i + 1, len(notes)):
            id_j, txt_j = notes[j]
            shared = _shared_refs(txt_i, txt_j)

            if method == "semantic" and sem_vecs is not None:
                score = float((sem_vecs[i] * sem_vecs[j]).sum())
            else:
                score = _text_similarity(txt_i, txt_j)

            boosted = min(1.0, score + (0.15 if shared else 0.0))
            if boosted >= threshold:
                detail = (f"shared reference {', '.join(sorted(shared))}"
                          if shared else "high text similarity")
                # the later id (j) is recorded as a duplicate of the earlier (i)
                pairs.append(DuplicatePair(id_j, id_i, round(boosted, 3), method, detail))

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM duplicate_links")
        conn.executemany(
            "INSERT INTO duplicate_links(claim_note_id, duplicate_of, method, score) "
            "VALUES (?,?,?,?)",
            [(p.claim_note_id, p.duplicate_of, p.method, p.score) for p in pairs])
    log.info("Duplicate detection (%s): %d pair(s) at threshold %.2f",
             method, len(pairs), threshold)
    return pairs
