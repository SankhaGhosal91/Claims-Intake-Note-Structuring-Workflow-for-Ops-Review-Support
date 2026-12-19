"""Load canonical reference taxonomies into the database (Step 4).

Idempotent: uses INSERT OR REPLACE so it can be re-run safely.
"""
from __future__ import annotations

import json
from pathlib import Path

from claims_intake.common.logging import get_logger
from claims_intake.db import get_connection
from claims_intake.reference import data as ref

log = get_logger(__name__)


def load_reference(db_path: Path | None = None) -> dict[str, int]:
    """Populate all reference_* tables. Returns row counts written."""
    with get_connection(db_path) as conn:
        # categories
        conn.executemany(
            "INSERT OR REPLACE INTO reference_categories"
            "(category_code, category_label, description, keywords) VALUES (?,?,?,?)",
            [(c, lbl, desc, json.dumps(kw)) for c, lbl, desc, kw in ref.CATEGORIES],
        )
        # queues
        conn.executemany(
            "INSERT OR REPLACE INTO reference_queues"
            "(queue_label, reviewer_use, typical_missing_details, is_manual_clarification)"
            " VALUES (?,?,?,?)",
            [(q, use, json.dumps(miss), int(man)) for q, (use, miss, man) in ref.QUEUES.items()],
        )
        # category -> queue
        conn.executemany(
            "INSERT OR REPLACE INTO reference_category_queue(category_code, queue_label)"
            " VALUES (?,?)",
            list(ref.CATEGORY_TO_QUEUE.items()),
        )
        # document types
        conn.executemany(
            "INSERT OR REPLACE INTO reference_document_types"
            "(doc_code, doc_label, synonyms, relevant_categories) VALUES (?,?,?,?)",
            [(dc, dl, json.dumps(syn), json.dumps(cats))
             for dc, dl, syn, cats in ref.DOCUMENT_TYPES],
        )
        # urgency cues
        conn.executemany(
            "INSERT OR REPLACE INTO reference_urgency_cues(cue_phrase, urgency_level) VALUES (?,?)",
            list(ref.URGENCY_CUES.items()),
        )

        counts = {
            "reference_categories": len(ref.CATEGORIES),
            "reference_queues": len(ref.QUEUES),
            "reference_category_queue": len(ref.CATEGORY_TO_QUEUE),
            "reference_document_types": len(ref.DOCUMENT_TYPES),
            "reference_urgency_cues": len(ref.URGENCY_CUES),
        }
    log.info("Loaded reference data: %s", counts)
    return counts
