"""Phase-1 foundation tests: DB init, reference load, dataset load, idempotency."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from claims_intake.common.text import content_hash, normalize_text  # noqa: E402
from claims_intake.db import get_connection, init_db, table_counts  # noqa: E402
from claims_intake.reference import load_reference  # noqa: E402
from claims_intake.reference.dataset import load_dataset  # noqa: E402


@pytest.fixture
def db(tmp_path):
    """A fresh temp database with schema, reference data, and dataset loaded."""
    path = tmp_path / "test.db"
    init_db(path, reset=True)
    load_reference(path)
    load_dataset(path)
    return path


def test_schema_has_all_tables(tmp_path):
    path = tmp_path / "schema.db"
    init_db(path, reset=True)
    counts = table_counts(path)
    for expected in ["raw_notes", "starter_labels", "processed_notes",
                     "reference_queues", "audit_log", "quarantine", "note_chunks"]:
        assert expected in counts


def test_reference_loaded(db):
    counts = table_counts(db)
    assert counts["reference_categories"] == 8
    assert counts["reference_queues"] == 7
    assert counts["reference_document_types"] == 15


def test_dataset_loaded(db):
    counts = table_counts(db)
    assert counts["raw_notes"] == 85
    assert counts["starter_labels"] == 85


def test_ingestion_is_idempotent(db):
    """Re-loading the same dataset must not create duplicate raw_notes."""
    before = table_counts(db)["raw_notes"]
    result = load_dataset(db)
    after = table_counts(db)["raw_notes"]
    assert before == after == 85
    assert result["raw_notes_skipped_duplicate"] == 85
    assert result["raw_notes_inserted"] == 0


def test_starter_labels_are_separate_from_output(db):
    """Starter labels must live only in starter_labels, never in processed_notes."""
    with get_connection(db) as conn:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(processed_notes)")]
    assert not any("starter" in c for c in cols)


def test_content_hash_stable_and_normalizing():
    a = content_hash("Water   leak\r\nin  kitchen")
    b = content_hash("water leak\nin kitchen")
    assert a == b  # normalization makes these identical
    assert normalize_text("  A  B \n\n C ") == "a b\nc"


def test_category_queue_mapping_resolves(db):
    with get_connection(db) as conn:
        rows = conn.execute(
            "SELECT c.category_label, q.queue_label "
            "FROM reference_category_queue m "
            "JOIN reference_categories c ON c.category_code = m.category_code "
            "JOIN reference_queues q ON q.queue_label = m.queue_label"
        ).fetchall()
    mapping = {r["category_label"]: r["queue_label"] for r in rows}
    assert mapping["Motor Accident"] == "Motor Claims Intake"
    assert mapping["Health Reimbursement"] == "Health Reimbursement Review"
