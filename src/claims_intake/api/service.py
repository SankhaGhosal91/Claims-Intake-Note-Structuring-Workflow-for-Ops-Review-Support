"""Service layer (Step 27).

The single boundary between the application layer (API + portal) and the database.
Routers and the Streamlit portal call these functions; they never write SQL directly.
That makes a future SQLite -> Postgres move a change *here*, not across the app.

These functions compose the existing pipeline modules (processing, ai, qc) for writes
and add read/query helpers for the UI.
"""
from __future__ import annotations

import json
from typing import Any

from claims_intake.ai import enrich_note, get_backend
from claims_intake.ai.retrieval import semantic_search
from claims_intake.common.text import content_hash
from claims_intake.db import get_connection
from claims_intake.processing import process_note
from claims_intake import qc


# ---------- reads ----------

def stats() -> dict[str, Any]:
    """Operational dashboard counts."""
    with get_connection() as c:
        total = c.execute("SELECT COUNT(*) n FROM processed_notes").fetchone()["n"]
        by_queue = {r["recommended_reviewer_queue"]: r["n"] for r in c.execute(
            "SELECT recommended_reviewer_queue, COUNT(*) n FROM processed_notes "
            "GROUP BY recommended_reviewer_queue")}
        by_conf = {r["confidence_level"]: r["n"] for r in c.execute(
            "SELECT confidence_level, COUNT(*) n FROM processed_notes GROUP BY confidence_level")}
        by_cat = {(r["detected_claim_category"] or "Unclassified"): r["n"] for r in c.execute(
            "SELECT detected_claim_category, COUNT(*) n FROM processed_notes "
            "GROUP BY detected_claim_category")}
        manual = c.execute("SELECT COUNT(*) n FROM processed_notes "
                           "WHERE manual_review_required='Yes'").fetchone()["n"]
        raw = c.execute("SELECT COUNT(*) n FROM raw_notes").fetchone()["n"]
        quarantined = c.execute("SELECT COUNT(*) n FROM quarantine WHERE resolved=0").fetchone()["n"]
        by_urgency = {r["urgency_indicator"]: r["n"] for r in c.execute(
            "SELECT urgency_indicator, COUNT(*) n FROM processed_notes GROUP BY urgency_indicator")}
        by_discrepancy = {r["rule_code"]: r["n"] for r in c.execute(
            "SELECT rule_code, COUNT(*) n FROM discrepancies GROUP BY rule_code ORDER BY n DESC")}
        ocr_used = c.execute("SELECT COUNT(*) n FROM raw_notes WHERE ocr_used=1").fetchone()["n"]
        duplicates = c.execute("SELECT COUNT(*) n FROM duplicate_links").fetchone()["n"]
    return {"raw_notes": raw, "processed": total, "manual_review": manual,
            "quarantined_open": quarantined, "ocr_used": ocr_used, "duplicate_links": duplicates,
            "by_queue": by_queue, "by_confidence": by_conf, "by_category": by_cat,
            "by_urgency": by_urgency, "by_discrepancy": by_discrepancy}


def list_claims(*, queue: str | None = None, manual_review: str | None = None,
                confidence: str | None = None, category: str | None = None,
                limit: int = 100, offset: int = 0) -> list[dict]:
    where, params = [], []
    if queue:
        where.append("recommended_reviewer_queue=?"); params.append(queue)
    if manual_review:
        where.append("manual_review_required=?"); params.append(manual_review)
    if confidence:
        where.append("confidence_level=?"); params.append(confidence)
    if category:
        where.append("detected_claim_category=?"); params.append(category)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    with get_connection() as c:
        rows = c.execute(
            "SELECT claim_note_id, detected_claim_category, urgency_indicator,"
            " recommended_reviewer_queue, confidence_level, manual_review_required,"
            " short_incident_summary FROM processed_notes" + clause +
            " ORDER BY claim_note_id LIMIT ? OFFSET ?", (*params, limit, offset)).fetchall()
    return [dict(r) for r in rows]


def get_claim(claim_note_id: str) -> dict | None:
    """Full detail for one claim: facts, generated text, flags, timeline, relationships."""
    with get_connection() as c:
        p = c.execute("SELECT * FROM processed_notes WHERE claim_note_id=?",
                      (claim_note_id,)).fetchone()
        raw = c.execute("SELECT source_channel, received_date, source_format, ocr_used,"
                        " intake_note_text, normalized_text FROM raw_notes WHERE claim_note_id=?",
                        (claim_note_id,)).fetchone()
        if p is None or raw is None:
            return None
        disc = [dict(r) for r in c.execute(
            "SELECT rule_code, severity, detail FROM discrepancies WHERE claim_note_id=?",
            (claim_note_id,))]
        fields = [dict(r) for r in c.execute(
            "SELECT field_name, field_value, status, source_span, extractor "
            "FROM extracted_fields WHERE claim_note_id=?", (claim_note_id,))]
    detail = dict(p)
    detail["extracted_key_fields"] = json.loads(p["extracted_key_fields"] or "{}")
    detail["supporting_document_mentions"] = json.loads(p["supporting_document_mentions"] or "[]")
    detail["missing_information_flags"] = json.loads(p["missing_information_flags"] or "[]")
    detail["discrepancies"] = disc
    detail["extracted_fields_detail"] = fields
    detail["source"] = dict(raw)
    detail["timeline"] = [vars(e) for e in qc.get_timeline(claim_note_id)]
    rel = qc.get_relationships(claim_note_id)
    detail["relationships"] = {"duplicates": rel.duplicates, "duplicate_of": rel.duplicate_of,
                               "same_claimant": rel.same_claimant}
    return detail


def search(query: str, k: int = 5) -> list[dict]:
    # auto-build the index on first use so search never silently returns nothing
    with get_connection() as c:
        empty = c.execute("SELECT COUNT(*) n FROM note_chunks").fetchone()["n"] == 0
    if empty:
        from claims_intake.ai.retrieval import build_index
        build_index()
    return [{"claim_note_id": h.claim_note_id, "score": round(h.score, 3), "snippet": h.snippet}
            for h in semantic_search(query, k=k)]


def list_quarantine(resolved: bool | None = False) -> list[dict]:
    return [vars(it) for it in qc.list_quarantine(resolved=resolved)]


def list_duplicates() -> list[dict]:
    with get_connection() as c:
        return [dict(r) for r in c.execute(
            "SELECT claim_note_id, duplicate_of, method, score FROM duplicate_links "
            "ORDER BY score DESC")]


# ---------- writes / actions ----------

def ingest_text(text: str, *, claim_note_id: str | None = None,
                source_channel: str | None = None) -> dict:
    """Ingest a single raw note (text). Idempotent on content hash."""
    text = (text or "").strip()
    if not text:
        return {"status": "rejected", "detail": "empty text"}
    chash = content_hash(text)
    with get_connection() as c:
        existing = c.execute("SELECT claim_note_id FROM raw_notes WHERE content_hash=?",
                             (chash,)).fetchone()
        if existing:
            return {"status": "duplicate", "claim_note_id": existing["claim_note_id"]}
        note_id = claim_note_id or f"API-{chash[:10]}"
        c.execute("INSERT INTO raw_notes(claim_note_id, source_channel, intake_note_text,"
                  " content_hash, source_format) VALUES (?,?,?,?,?)",
                  (note_id, source_channel, text, chash, "api"))
        c.execute("INSERT INTO note_timeline(claim_note_id, event_type, detail) "
                  "VALUES (?, 'ingested', 'via API')", (note_id,))
    return {"status": "ingested", "claim_note_id": note_id}


def process_and_enrich(claim_note_id: str, *, enrich: bool = True) -> dict:
    """Run deterministic processing (+ optional AI enrichment) for one note."""
    process_note(claim_note_id)
    if enrich:
        enrich_note(claim_note_id, backend=get_backend())
    return get_claim(claim_note_id)


def review_action(claim_note_id: str, action: str, note: str, actor: str) -> dict:
    """Record a reviewer *workflow* action (NOT a claim decision).

    Allowed actions are workflow-only: 'reviewed', 'needs_info', 'comment'. The system
    never approves/rejects/prices a claim — it records that a human looked at it.
    """
    allowed = {"reviewed", "needs_info", "comment"}
    if action not in allowed:
        return {"status": "rejected", "detail": f"action must be one of {sorted(allowed)}"}
    with get_connection() as c:
        c.execute("INSERT INTO note_timeline(claim_note_id, event_type, detail) "
                  "VALUES (?, ?, ?)", (claim_note_id, f"review:{action}", f"{actor}: {note}"))
        c.execute("INSERT INTO audit_log(claim_note_id, stage, level, message, payload) "
                  "VALUES (?, 'review', 'info', ?, ?)",
                  (claim_note_id, f"reviewer action: {action}",
                   json.dumps({"actor": actor, "note": note})))
    return {"status": "recorded", "action": action}
