"""Phase-3 tests: extraction, validation, classification, documents, missing,
rules, routing, urgency, and the end-to-end deterministic pipeline.

The pipeline tests seed a temp database with the pack, then assert on the four
deliberately-hard notes (clean / invalid-date+mismatch / amount-mismatch /
doc-unavailable)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claims_intake.db import get_connection, init_db  # noqa: E402
from claims_intake.processing import process_note  # noqa: E402
from claims_intake.processing.classification import classify  # noqa: E402
from claims_intake.processing.documents import detect_documents  # noqa: E402
from claims_intake.processing.extraction import extract_fields  # noqa: E402
from claims_intake.processing.routing import route  # noqa: E402
from claims_intake.processing.urgency import detect_urgency  # noqa: E402
from claims_intake.processing.validation import validate_fields  # noqa: E402
from claims_intake.processing.models import CategoryResult  # noqa: E402
from claims_intake.reference import load_reference  # noqa: E402
from claims_intake.reference.dataset import load_dataset  # noqa: E402


# ---------- unit: extraction (Step 11) ----------

def test_extract_ids_and_amount():
    f = {x.name: x for x in extract_fields("Pol. ref POL-5462, CLMNT-3546, Est amt: approx Rs 1.2L")}
    assert f["policy_reference"].value == "POL-5462"
    assert f["claimant_reference"].value == "CLMNT-3546"
    assert f["amount_or_estimate"].status == "present"


def test_extract_missing_when_absent():
    f = {x.name: x for x in extract_fields("no ids here, policy not given")}
    assert f["policy_reference"].status == "missing"
    assert f["claimant_reference"].status == "missing"


def test_invalid_date_detected():
    f = {x.name: x for x in extract_fields("Date field filled as 2026-04-31, likely invalid")}
    assert f["incident_date"].status == "invalid"


def test_valid_date_ok():
    f = {x.name: x for x in extract_fields("loss date 18-May-2026")}
    assert f["incident_date"].status == "present"


# ---------- unit: validation (Step 12) ----------

def test_validation_flags_invalid_date():
    fields = extract_fields("Date field filled as 2026-04-31")
    codes = [d.rule_code for d in validate_fields(fields)]
    assert "INVALID_DATE" in codes


# ---------- unit: classification (Step 13) ----------

def test_classify_motor():
    r = classify("parked car found with scratch and dent on left door, garage estimate")
    assert r.category_code == "MOTOR_ACCIDENT"


def test_classify_none_when_no_keywords():
    r = classify("please advise on next steps")
    assert r.category_code is None and r.confident is False


# ---------- unit: documents (Step 14) ----------

def test_document_available_vs_not():
    m = {x.doc_code: x for x in detect_documents(
        "vehicle photos attached. repair estimate not attached.")}
    assert m["DAMAGE_PHOTOS"].available is True
    assert m["REPAIR_ESTIMATE"].available is False


# ---------- unit: urgency (Step 18) ----------

def test_urgency_cue():
    assert detect_urgency("please treat as urgent") == "Urgent"


def test_emergency_is_not_urgent():
    # medical descriptor must not raise operational urgency
    assert detect_urgency("after emergency admission the patient...") == "Normal"


# ---------- unit: routing (Step 17) ----------

def test_route_clean_to_category_queue():
    cat = CategoryResult(category_code="MOTOR_ACCIDENT", category_label="Motor Accident",
                         score=3, confident=True)
    queue, manual, _ = route(cat, [], [])
    assert queue == "Motor Claims Intake" and manual is False


def test_route_discrepancy_to_manual():
    from claims_intake.processing.models import Discrepancy
    cat = CategoryResult(category_code="MOTOR_ACCIDENT", category_label="Motor Accident",
                         score=3, confident=True)
    queue, manual, _ = route(cat, [Discrepancy(rule_code="INVALID_DATE", severity="block",
                                               detail="x")], [])
    assert queue == "Manual Clarification Queue" and manual is True


# ---------- end-to-end pipeline on the hard cases ----------

@pytest.fixture
def db(tmp_path):
    p = tmp_path / "proc.db"
    init_db(p, reset=True)
    load_reference(p)
    load_dataset(p)
    return p


def test_clean_case_0084(db):
    r = process_note("CI-2026-0084", db_path=db)
    assert r.detected_claim_category == "Motor Accident"
    assert r.extracted_key_fields["policy_reference"] == "POL-7004"
    assert r.recommended_reviewer_queue == "Motor Claims Intake"
    assert r.manual_review_required == "No"
    assert r.discrepancies == []


def test_invalid_date_and_mismatch_0083(db):
    r = process_note("CI-2026-0083", db_path=db)
    codes = {d.rule_code for d in r.discrepancies}
    assert "INVALID_DATE" in codes
    assert "CATEGORY_MISMATCH" in codes
    assert r.extracted_key_fields["incident_date"] == "invalid"
    assert r.detected_claim_category == "Device/Personal Item Damage"   # reclassified
    assert r.manual_review_required == "Yes"


def test_amount_mismatch_0082(db):
    r = process_note("CI-2026-0082", db_path=db)
    assert "AMOUNT_MISMATCH" in {d.rule_code for d in r.discrepancies}
    assert r.urgency_indicator == "Normal"        # 'emergency admission' must not be Urgent
    assert r.manual_review_required == "Yes"


def test_doc_unavailable_0085(db):
    r = process_note("CI-2026-0085", db_path=db)
    assert "DOC_UNAVAILABLE" in {d.rule_code for d in r.discrepancies}
    assert r.extracted_key_fields["location"] == "Hyderabad"


def test_reprocess_is_idempotent(db):
    process_note("CI-2026-0084", db_path=db)
    process_note("CI-2026-0084", db_path=db)      # run twice
    with get_connection(db) as c:
        n = c.execute("SELECT COUNT(*) n FROM processed_notes WHERE claim_note_id=?",
                      ("CI-2026-0084",)).fetchone()["n"]
    assert n == 1                                  # latest result replaces prior
