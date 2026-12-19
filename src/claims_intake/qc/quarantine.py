"""Quarantine Management System (Step 25).

Files/notes the pipeline can't safely process (empty, unreadable, unsupported, or
failing a hard rule) are set aside in the ``quarantine`` table rather than dropped or
force-processed. This module is the reviewer-facing workflow over that table: list
what's held and why, resolve items, and quarantine a note on demand.
"""
from __future__ import annotations

from dataclasses import dataclass

from claims_intake.common.logging import get_logger
from claims_intake.db import get_connection

log = get_logger(__name__)


@dataclass
class QuarantineItem:
    id: int
    claim_note_id: str | None
    reason_code: str
    detail: str
    resolved: bool
    created_at: str


def quarantine_note(claim_note_id: str | None, reason_code: str, detail: str = "",
                    run_id: str | None = None, db_path=None) -> int:
    """Place a note/item into quarantine. Returns the quarantine row id."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO quarantine(claim_note_id, run_id, reason_code, detail) "
            "VALUES (?,?,?,?)", (claim_note_id, run_id, reason_code, detail))
        if claim_note_id:
            conn.execute("INSERT INTO note_timeline(claim_note_id, event_type, detail) "
                         "VALUES (?, 'quarantined', ?)", (claim_note_id, f"{reason_code}: {detail}"))
        return cur.lastrowid


def list_quarantine(resolved: bool | None = False, db_path=None) -> list[QuarantineItem]:
    """List quarantine items. resolved=False (open), True (closed), None (all)."""
    q = "SELECT id, claim_note_id, reason_code, detail, resolved, created_at FROM quarantine"
    params: tuple = ()
    if resolved is not None:
        q += " WHERE resolved=?"
        params = (int(resolved),)
    q += " ORDER BY created_at DESC, id DESC"
    with get_connection(db_path) as conn:
        rows = conn.execute(q, params).fetchall()
    return [QuarantineItem(r["id"], r["claim_note_id"], r["reason_code"], r["detail"] or "",
                           bool(r["resolved"]), r["created_at"]) for r in rows]


def resolve_quarantine(item_id: int, note: str = "", db_path=None) -> bool:
    """Mark a quarantine item resolved. Returns True if a row was updated."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE quarantine SET resolved=1, detail=COALESCE(detail,'')||' | resolved: '||? "
            "WHERE id=? AND resolved=0", (note or "ok", item_id))
        item = conn.execute("SELECT claim_note_id FROM quarantine WHERE id=?", (item_id,)).fetchone()
        if cur.rowcount and item and item["claim_note_id"]:
            conn.execute("INSERT INTO note_timeline(claim_note_id, event_type, detail) "
                         "VALUES (?, 'quarantine_resolved', ?)", (item["claim_note_id"], note))
    return bool(cur.rowcount)


def summary(db_path=None) -> dict[str, int]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT reason_code, COUNT(*) n FROM quarantine WHERE resolved=0 "
            "GROUP BY reason_code").fetchall()
        total_open = conn.execute("SELECT COUNT(*) n FROM quarantine WHERE resolved=0").fetchone()["n"]
    out = {r["reason_code"]: r["n"] for r in rows}
    out["_open_total"] = total_open
    return out
