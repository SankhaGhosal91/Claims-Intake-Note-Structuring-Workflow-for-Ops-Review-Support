"""Phase-6 API tests (Step 27) using FastAPI's TestClient against a temp database."""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pytest

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claims_intake.config import get_settings  # noqa: E402
from claims_intake.db import init_db  # noqa: E402
from claims_intake.processing import process_all  # noqa: E402
from claims_intake.reference import load_reference  # noqa: E402
from claims_intake.reference.dataset import load_dataset  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    # point the whole app at a temp DB by overriding the cached settings' db path
    db = tmp_path / "api.db"
    init_db(db, reset=True)
    load_reference(db)
    load_dataset(db)
    process_all(db_path=db)
    monkeypatch.setattr(get_settings(), "db_path", db, raising=False)

    from fastapi.testclient import TestClient
    from claims_intake.api import create_app
    return TestClient(create_app())


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_stats(client):
    s = client.get("/stats").json()
    assert s["processed"] == 85
    assert len(s["by_queue"]) >= 1


def test_list_and_filter_claims(client):
    all_claims = client.get("/claims?limit=500").json()
    assert len(all_claims) == 85
    manual = client.get("/claims?manual_review=Yes&limit=500").json()
    assert all(c["manual_review_required"] == "Yes" for c in manual)


def test_get_claim_detail(client):
    d = client.get("/claims/CI-2026-0012").json()
    assert d["detected_claim_category"] == "Motor Accident"
    assert "extracted_key_fields" in d and "timeline" in d and "relationships" in d


def test_get_missing_claim_404(client):
    assert client.get("/claims/DOES-NOT-EXIST").status_code == 404


def test_ingest_and_process(client):
    body = {"text": "Parked car scratched. Policy POL-2222, CLMNT-3333. Loss date 10-Jun-2026. Loc: Pune.",
            "process": True}
    r = client.post("/ingest", json=body).json()
    assert r["status"] == "ingested"
    nid = r["claim_note_id"]
    detail = client.get(f"/claims/{nid}").json()
    assert detail["detected_claim_category"] == "Motor Accident"


def test_ingest_is_idempotent(client):
    body = {"text": "Duplicate content test note POL-9090.", "process": False}
    first = client.post("/ingest", json=body).json()
    second = client.post("/ingest", json=body).json()
    assert first["status"] == "ingested"
    assert second["status"] == "duplicate"
    assert second["claim_note_id"] == first["claim_note_id"]


def test_review_action_records(client):
    r = client.post("/claims/CI-2026-0012/review",
                    json={"action": "reviewed", "note": "ok"}).json()
    assert r["status"] == "recorded"
    # workflow-only: an invalid (decision-like) action is rejected
    bad = client.post("/claims/CI-2026-0012/review",
                      json={"action": "approve_payout", "note": "x"}).json()
    assert bad["status"] == "rejected"


def test_batch_ingest(client):
    body = {"notes": [
        {"text": "Note one POL-1111 CLMNT-1111", "process": False},
        {"text": "Note two POL-2222 CLMNT-2222", "process": False},
    ]}
    r = client.post("/ingest/batch", json=body).json()
    assert r["summary"]["ingested"] == 2
