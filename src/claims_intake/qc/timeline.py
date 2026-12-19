"""Timeline Builder & Immutable Record Relationships (Step 24).

Every note already accumulates an append-only event log in ``note_timeline``
(ingested, processed, ...). This module makes that history *tamper-evident* and
surfaces how notes relate to each other.

Tamper-evidence: ``seal_timeline`` computes a hash chain over a note's events (each
event hashed together with the previous hash) and stores the final ``sealed_hash``.
``verify_integrity`` recomputes the chain later — if any event was altered, inserted,
or removed, the recomputed seal won't match, and tampering is detected. This does not
prevent edits; it makes them *detectable*, which is the audit property that matters.

Relationships: a note's duplicates (Step 23) and other notes sharing its claimant
reference are gathered into a single view for reviewers.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from claims_intake.common.logging import get_logger
from claims_intake.db import get_connection

log = get_logger(__name__)


@dataclass
class TimelineEvent:
    event_time: str
    event_type: str
    detail: str


@dataclass
class Relationships:
    duplicates: list[str] = field(default_factory=list)         # notes flagged as dupes of this one
    duplicate_of: list[str] = field(default_factory=list)       # notes this one duplicates
    same_claimant: list[str] = field(default_factory=list)      # notes sharing the claimant ref


def get_timeline(claim_note_id: str, db_path=None) -> list[TimelineEvent]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT event_time, event_type, detail FROM note_timeline "
            "WHERE claim_note_id=? ORDER BY id", (claim_note_id,)).fetchall()
    return [TimelineEvent(r["event_time"], r["event_type"], r["detail"] or "") for r in rows]


def _chain_hash(rows) -> tuple[str, int]:
    """Fold the ordered events into a single hash-chain seal."""
    prev = ""
    n = 0
    for r in rows:
        payload = f"{prev}|{r['id']}|{r['event_time']}|{r['event_type']}|{r['detail'] or ''}"
        prev = hashlib.sha256(payload.encode()).hexdigest()
        n += 1
    return prev, n


def seal_timeline(claim_note_id: str, db_path=None) -> str:
    """Compute and store a tamper-evident seal over the note's current timeline."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, event_time, event_type, detail FROM note_timeline "
            "WHERE claim_note_id=? ORDER BY id", (claim_note_id,)).fetchall()
        sealed_hash, count = _chain_hash(rows)
        conn.execute(
            "INSERT INTO timeline_seals(claim_note_id, sealed_hash, event_count) VALUES (?,?,?)",
            (claim_note_id, sealed_hash, count))
    return sealed_hash


def verify_integrity(claim_note_id: str, db_path=None) -> tuple[bool, str]:
    """Recompute the chain and compare to the most recent seal.

    Returns (ok, message). ok=False means the timeline changed since it was sealed.
    """
    with get_connection(db_path) as conn:
        seal = conn.execute(
            "SELECT sealed_hash, event_count FROM timeline_seals WHERE claim_note_id=? "
            "ORDER BY id DESC LIMIT 1", (claim_note_id,)).fetchone()
        rows = conn.execute(
            "SELECT id, event_time, event_type, detail FROM note_timeline "
            "WHERE claim_note_id=? ORDER BY id", (claim_note_id,)).fetchall()
    if seal is None:
        return True, "no seal recorded yet"
    current, count = _chain_hash(rows)
    if current == seal["sealed_hash"]:
        return True, f"intact ({count} events)"
    return False, (f"TAMPERING DETECTED: timeline now has {count} events "
                   f"(sealed at {seal['event_count']}); hash mismatch")


def seal_all(db_path=None) -> int:
    with get_connection(db_path) as conn:
        ids = [r["claim_note_id"] for r in conn.execute(
            "SELECT DISTINCT claim_note_id FROM note_timeline")]
    for nid in ids:
        seal_timeline(nid, db_path=db_path)
    log.info("Sealed timelines for %d notes", len(ids))
    return len(ids)


def get_relationships(claim_note_id: str, db_path=None) -> Relationships:
    with get_connection(db_path) as conn:
        dupes = [r["claim_note_id"] for r in conn.execute(
            "SELECT claim_note_id FROM duplicate_links WHERE duplicate_of=?", (claim_note_id,))]
        dupe_of = [r["duplicate_of"] for r in conn.execute(
            "SELECT duplicate_of FROM duplicate_links WHERE claim_note_id=?", (claim_note_id,))]
        # notes sharing this note's claimant reference (from extracted_fields)
        my_ref = conn.execute(
            "SELECT field_value FROM extracted_fields WHERE claim_note_id=? "
            "AND field_name='claimant_reference' AND status='present'", (claim_note_id,)).fetchone()
        same = []
        if my_ref and my_ref["field_value"]:
            same = [r["claim_note_id"] for r in conn.execute(
                "SELECT DISTINCT claim_note_id FROM extracted_fields WHERE "
                "field_name='claimant_reference' AND field_value=? AND claim_note_id!=?",
                (my_ref["field_value"], claim_note_id))]
    return Relationships(duplicates=dupes, duplicate_of=dupe_of, same_claimant=same)
