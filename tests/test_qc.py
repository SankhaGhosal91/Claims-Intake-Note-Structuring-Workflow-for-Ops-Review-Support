"""Phase-5 tests: duplicate detection, tamper-evident timeline, quarantine workflow,
and retry/recovery. All offline (template backend)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claims_intake.common.text import content_hash  # noqa: E402
from claims_intake.db import get_connection, init_db  # noqa: E402
from claims_intake.processing import process_all, process_note  # noqa: E402
from claims_intake.reference import load_reference  # noqa: E402
from claims_intake.reference.dataset import load_dataset  # noqa: E402
from claims_intake import qc  # noqa: E402


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "qc.db"
    init_db(p, reset=True)
    load_reference(p)
    load_dataset(p)
    process_all(db_path=p)
    return p


# ---------- Step 23: duplicate detection ----------

def test_detects_near_duplicate(db):
    with get_connection(db) as c:
        base = c.execute("SELECT intake_note_text FROM raw_notes WHERE claim_note_id='CI-2026-0002'").fetchone()[0]
        near = base.replace("seepage", "leakage") + " (re-reported)"
        c.execute("INSERT INTO raw_notes(claim_note_id, intake_note_text, content_hash, source_format) "
                  "VALUES (?,?,?,?)", ("DUP-1", near, content_hash(near), "txt"))
    pairs = qc.detect_duplicates(threshold=0.6, db_path=db)
    assert any("DUP-1" in (p.claim_note_id, p.duplicate_of) for p in pairs)


def test_no_duplicates_at_high_threshold(db):
    pairs = qc.detect_duplicates(threshold=0.95, db_path=db)
    assert pairs == []                                   # distinct notes, strict threshold


# ---------- Step 24: tamper-evident timeline ----------

def test_timeline_seal_intact(db):
    qc.seal_timeline("CI-2026-0002", db_path=db)
    ok, msg = qc.verify_integrity("CI-2026-0002", db_path=db)
    assert ok and "intact" in msg


def test_timeline_detects_tampering(db):
    qc.seal_timeline("CI-2026-0002", db_path=db)
    with get_connection(db) as c:                        # secretly alter an event
        c.execute("UPDATE note_timeline SET detail='ALTERED' WHERE claim_note_id='CI-2026-0002' "
                  "AND id=(SELECT MIN(id) FROM note_timeline WHERE claim_note_id='CI-2026-0002')")
    ok, msg = qc.verify_integrity("CI-2026-0002", db_path=db)
    assert not ok and "TAMPER" in msg.upper()


def test_relationships_same_claimant(db):
    rel = qc.get_relationships("CI-2026-0002", db_path=db)
    assert isinstance(rel.same_claimant, list)           # present (may be empty in the pack)


# ---------- Step 25: quarantine workflow ----------

def test_quarantine_list_and_resolve(db):
    qc.quarantine_note("CI-2026-0002", "manual_hold", "needs a second look", db_path=db)
    open_items = qc.list_quarantine(resolved=False, db_path=db)
    assert any(it.reason_code == "manual_hold" for it in open_items)
    item_id = next(it.id for it in open_items if it.reason_code == "manual_hold")
    assert qc.resolve_quarantine(item_id, "checked, fine", db_path=db) is True
    assert not any(it.id == item_id for it in qc.list_quarantine(resolved=False, db_path=db))


# ---------- Step 26: retry & recovery ----------

def test_with_retry_succeeds_after_transient_failures():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ValueError("transient")
        return "ok"

    assert qc.with_retry(flaky, retries=5, base_delay=0.0) == "ok"
    assert calls["n"] == 3


def test_recover_reprocesses_gap(db):
    # simulate a lost result: delete one processed row
    with get_connection(db) as c:
        c.execute("DELETE FROM processed_notes WHERE claim_note_id='CI-2026-0002'")
    assert "CI-2026-0002" in qc.find_unprocessed(db_path=db)
    rep = qc.recover(process=True, enrich=False, db_path=db)
    assert rep.processed_now >= 1
    assert "CI-2026-0002" not in qc.find_unprocessed(db_path=db)   # healed
