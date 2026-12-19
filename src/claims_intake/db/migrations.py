"""Additive schema migrations (schema v2, Phase 2).

Phase 1 froze the core schema. Phase 2 needs to track *files* (not just notes) and a
few descriptive columns on raw_notes. These changes are strictly additive and
backward-compatible (new nullable columns + a new table), applied idempotently so
re-running is safe. This is the "versioned migration" path anticipated in assumption A9.
"""
from __future__ import annotations

from pathlib import Path

from claims_intake.common.logging import get_logger
from claims_intake.db.database import get_connection

log = get_logger(__name__)

TARGET_VERSION = "3"

# --- Phase 5 (schema v3): tamper-evident timeline seals (Step 24) ---
_TIMELINE_SEALS_DDL = """
CREATE TABLE IF NOT EXISTS timeline_seals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    sealed_hash  TEXT NOT NULL,            -- hash-chain seal over the note's timeline
    event_count  INTEGER NOT NULL,
    sealed_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_seal_note ON timeline_seals(claim_note_id);
"""

# new columns on raw_notes: (name, definition)
_RAW_NOTES_COLUMNS = [
    ("source_format", "TEXT"),          # txt | csv | jsonl | pdf | docx | image | eml
    ("normalized_text", "TEXT"),        # cleaned view (Step 9), distinct from raw
    ("ocr_used", "INTEGER DEFAULT 0"),  # 1 if text came via OCR (quality signal)
]

_INGESTED_FILES_DDL = """
CREATE TABLE IF NOT EXISTS ingested_files (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        TEXT REFERENCES processing_runs(run_id),
    source_path   TEXT NOT NULL,
    file_kind     TEXT,                     -- detected type (Step 6)
    file_hash     TEXT NOT NULL,            -- sha256 of raw bytes (file-level idempotency)
    byte_size     INTEGER,
    ocr_used      INTEGER DEFAULT 0,
    char_count    INTEGER,
    status        TEXT NOT NULL,            -- ingested | duplicate | quarantined
    claim_note_id TEXT REFERENCES raw_notes(claim_note_id),
    detail        TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def _existing_columns(conn, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def migrate(db_path: Path | None = None) -> str:
    """Apply Phase 2 additive migrations. Returns the resulting schema version."""
    with get_connection(db_path) as conn:
        cols = _existing_columns(conn, "raw_notes")
        for name, ddl in _RAW_NOTES_COLUMNS:
            if name not in cols:
                conn.execute(f"ALTER TABLE raw_notes ADD COLUMN {name} {ddl}")
                log.info("Added column raw_notes.%s", name)
        conn.executescript(_INGESTED_FILES_DDL)
        conn.executescript(_TIMELINE_SEALS_DDL)
        conn.execute(
            "INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('schema_version', ?)",
            (TARGET_VERSION,),
        )
    log.info("Migrated database to schema v%s", TARGET_VERSION)
    return TARGET_VERSION
