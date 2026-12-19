"""Retrieval layer: chunking, embeddings, and semantic search (Step 20).

Builds a searchable index over the notes so a reviewer can ask "show me claims like
this" or "notes mentioning water seepage". Chunks each note, embeds the chunks, and
stores the vectors in ``note_chunks``. Search embeds the query and ranks chunks by
cosine similarity (vectors are L2-normalized, so cosine == dot product).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from claims_intake.ai.embeddings import Embedder, get_embedder
from claims_intake.common.logging import get_logger
from claims_intake.db import get_connection
from claims_intake.ingestion.normalize import normalize_document

log = get_logger(__name__)

_CHUNK_CHARS = 400


def _chunk(text: str) -> list[str]:
    """Split a note into sentence-ish chunks of roughly _CHUNK_CHARS characters."""
    sentences = re.split(r"(?<=[.!?\n])\s+", text.strip())
    chunks, cur = [], ""
    for s in sentences:
        if not s:
            continue
        if len(cur) + len(s) + 1 > _CHUNK_CHARS and cur:
            chunks.append(cur.strip())
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur.strip())
    return chunks or [text.strip()]


@dataclass
class SearchHit:
    claim_note_id: str
    score: float
    snippet: str


def build_index(*, embedder: Embedder | None = None, db_path=None) -> int:
    """(Re)build the chunk + embedding index for every note. Returns chunk count."""
    embedder = embedder or get_embedder()
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT claim_note_id, intake_note_text, normalized_text FROM raw_notes").fetchall()
        conn.execute("DELETE FROM note_chunks")
        total = 0
        for r in rows:
            text = r["normalized_text"] or normalize_document(r["intake_note_text"]).normalized
            chunks = _chunk(text)
            vecs = embedder.embed(chunks)
            for i, (chunk, vec) in enumerate(zip(chunks, vecs)):
                conn.execute(
                    "INSERT INTO note_chunks(claim_note_id, chunk_index, chunk_text, embedding)"
                    " VALUES (?,?,?,?)",
                    (r["claim_note_id"], i, chunk, vec.astype(np.float32).tobytes()))
                total += 1
    log.info("Indexed %d chunks from %d notes (embedder=%s)", total, len(rows), embedder.name)
    return total


def semantic_search(query: str, *, k: int = 5, embedder: Embedder | None = None,
                    db_path=None) -> list[SearchHit]:
    """Return the top-k notes most similar to the query."""
    embedder = embedder or get_embedder()
    qvec = embedder.embed([query])[0]
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT claim_note_id, chunk_text, embedding FROM note_chunks").fetchall()
    if not rows:
        return []
    best: dict[str, SearchHit] = {}
    skipped = 0
    for r in rows:
        vec = np.frombuffer(r["embedding"], dtype=np.float32)
        if vec.shape != qvec.shape:
            skipped += 1
            continue
        score = float(np.dot(qvec, vec))
        nid = r["claim_note_id"]
        if nid not in best or score > best[nid].score:
            best[nid] = SearchHit(nid, score, r["chunk_text"][:160])
    if skipped and not best:
        log.warning("All %d indexed vectors have a different dimension than the query "
                    "(%d). You likely changed embed_backend — rebuild with "
                    "`python scripts/search.py --build`.", skipped, qvec.shape[0])
    return sorted(best.values(), key=lambda h: h.score, reverse=True)[:k]
