"""Phase-7 tests: RAG assistant (Step 29), evaluation suite (Step 30), and the
optional API-key security gate (Step 30). All offline (template backend/local embed)."""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pytest

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claims_intake.ai.backends import TemplateBackend  # noqa: E402
from claims_intake.ai.rag import ask  # noqa: E402
from claims_intake.ai.retrieval import build_index  # noqa: E402
from claims_intake.config import get_settings  # noqa: E402
from claims_intake.db import init_db  # noqa: E402
from claims_intake.eval import evaluate  # noqa: E402
from claims_intake.processing import process_all  # noqa: E402
from claims_intake.reference import load_reference  # noqa: E402
from claims_intake.reference.dataset import load_dataset  # noqa: E402


@pytest.fixture
def db(tmp_path, monkeypatch):
    p = tmp_path / "p7.db"
    init_db(p, reset=True)
    load_reference(p)
    load_dataset(p)
    process_all(db_path=p)
    build_index(db_path=p)
    # point the default connection (used by rag/eval) at this temp DB
    monkeypatch.setattr(get_settings(), "db_path", p, raising=False)
    return p


# ---------- Step 29: RAG assistant ----------

def test_rag_returns_cited_sources(db):
    ans = ask("which claims mention water damage in the kitchen?", k=3, backend=TemplateBackend())
    assert ans.sources                                  # retrieved something
    assert all(s["claim_note_id"].startswith(("CI-", "ING-", "API-")) for s in ans.sources)
    # extractive (template) answer names the sources it used
    assert any(s["claim_note_id"] in ans.answer for s in ans.sources)


def test_rag_no_hallucination_when_empty(db, monkeypatch):
    # force retrieval to return nothing -> assistant must not invent an answer
    monkeypatch.setattr("claims_intake.ai.rag._retrieve", lambda q, k: [])
    ans = ask("totally unrelated question about spaceships", backend=TemplateBackend())
    assert "No relevant claims" in ans.answer and ans.sources == []


# ---------- Step 30: evaluation suite ----------

def test_evaluation_report_shape(db):
    rep = evaluate(db_path=db)
    assert rep.n == 85
    assert 0.0 <= rep.category_agreement <= 1.0
    assert set(rep.edge_cases) == {"invalid_date_0083", "category_mismatch_0083",
                                   "amount_mismatch_0082", "doc_unavailable_0085"}


def test_evaluation_catches_edge_cases(db):
    rep = evaluate(db_path=db)
    assert all(rep.edge_cases.values())                 # all known edge cases detected


# ---------- Step 30: API-key security gate ----------

def test_api_open_by_default(monkeypatch):
    monkeypatch.setattr(get_settings(), "api_key", None, raising=False)
    from fastapi.testclient import TestClient
    from claims_intake.api import create_app
    c = TestClient(create_app())
    assert c.get("/health").status_code == 200
    assert c.get("/stats").status_code == 200           # no key needed when disabled


def test_api_key_enforced_when_set(monkeypatch):
    monkeypatch.setattr(get_settings(), "api_key", "secret123", raising=False)
    from fastapi.testclient import TestClient
    from claims_intake.api import create_app
    c = TestClient(create_app())
    assert c.get("/health").status_code == 200          # health stays open
    assert c.get("/stats").status_code == 401           # blocked without key
    assert c.get("/stats", headers={"X-API-Key": "secret123"}).status_code == 200
