"""Load the synthetic dataset pack into the database (Step 5).

Reads ``claim_intake_notes.csv`` and writes:
  * raw_notes       — the immutable source notes (idempotent via content_hash)
  * starter_labels  — dataset hint labels, kept separate (evaluation only)

Re-running is safe: raw_notes uses INSERT OR IGNORE on the unique claim_note_id,
and starter_labels uses INSERT OR REPLACE.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from claims_intake.common.logging import get_logger
from claims_intake.common.text import content_hash
from claims_intake.config import get_settings
from claims_intake.db import get_connection

log = get_logger(__name__)


def _clean(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    s = str(value).strip()
    return s if s and s.lower() != "nan" else None


def load_dataset(db_path: Path | None = None, dataset_dir: Path | None = None) -> dict[str, int]:
    """Ingest the pack's main CSV into raw_notes + starter_labels."""
    dataset_dir = dataset_dir or get_settings().dataset_dir_abs
    csv_path = dataset_dir / "data" / "claim_intake_notes.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset CSV not found: {csv_path}")

    df = pd.read_csv(csv_path)
    log.info("Read %d records from %s", len(df), csv_path.name)

    inserted = skipped = 0
    with get_connection(db_path) as conn:
        for _, row in df.iterrows():
            note_id = _clean(row["claim_note_id"])
            text = _clean(row["intake_note_text"]) or ""
            chash = content_hash(text)

            cur = conn.execute(
                "INSERT OR IGNORE INTO raw_notes"
                "(claim_note_id, source_channel, received_date, intake_note_text,"
                " content_hash, source_file) VALUES (?,?,?,?,?,?)",
                (note_id, _clean(row["source_channel"]), _clean(row["received_date"]),
                 text, chash, csv_path.name),
            )
            if cur.rowcount:
                inserted += 1
                # timeline entry (Step 24 groundwork)
                conn.execute(
                    "INSERT INTO note_timeline(claim_note_id, event_type, detail)"
                    " VALUES (?, 'ingested', ?)",
                    (note_id, f"from {csv_path.name}"),
                )
            else:
                skipped += 1

            # starter labels — evaluation only, never trusted as system output
            conn.execute(
                "INSERT OR REPLACE INTO starter_labels"
                "(claim_note_id, starter_claim_category, starter_urgency, current_review_stage,"
                " supporting_docs_mentioned, missing_detail_hint, recommended_queue,"
                " starter_confidence, expected_manual_review, notes_for_evaluation)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (note_id, _clean(row["starter_claim_category_label"]),
                 _clean(row["starter_urgency_label"]), _clean(row["current_review_stage"]),
                 _clean(row["supporting_docs_mentioned"]), _clean(row["missing_detail_hint"]),
                 _clean(row["recommended_queue_label"]), _clean(row["starter_confidence_label"]),
                 _clean(row["expected_manual_review"]), _clean(row["notes_for_evaluation"])),
            )

    counts = {"records_in_csv": len(df), "raw_notes_inserted": inserted,
              "raw_notes_skipped_duplicate": skipped}
    log.info("Dataset load complete: %s", counts)
    return counts
