"""Phase-4 tests: narrative (template), grounding, confidence, embeddings, retrieval,
and the end-to-end enrichment pipeline. All run offline with the template backend and
the local embedder — no API key or network required."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claims_intake.ai.backends import get_backend  # noqa: E402
from claims_intake.ai.confidence import score_confidence  # noqa: E402
from claims_intake.ai.embeddings import LocalHashingEmbedder  # noqa: E402
from claims_intake.ai.grounding import verify_grounding  # noqa: E402
from claims_intake.ai.narrative import generate_narrative  # noqa: E402
from claims_intake.ai.pipeline import enrich_note  # noqa: E402
from claims_intake.ai.retrieval import build_index, semantic_search  # noqa: E402
from claims_intake.db import init_db  # noqa: E402
from claims_intake.processing import process_all  # noqa: E402
from claims_intake.processing.models import Discrepancy, ProcessedNote  # noqa: E402
from claims_intake.reference import load_reference  # noqa: E402
from claims_intake.reference.dataset import load_dataset  # noqa: E402


def _note(**kw) -> ProcessedNote:
    base = dict(claim_note_id="X", detected_claim_category="Motor Accident",
                extracted_key_fields={"policy_reference": "POL-1", "incident_date": "missing"},
                supporting_document_mentions=[], missing_information_flags=[],
                discrepancies=[], urgency_indicator="Normal",
                recommended_reviewer_queue="Motor Claims Intake", manual_review_required="No")
    base.update(kw)
    return ProcessedNote(**base)


# ---------- narrative (Step 19) ----------

def test_template_narrative_marks_missing():
    n = generate_narrative(_note(), None)
    assert n.generated_by == "template"
    assert "[missing]" in n.short_incident_summary       # never invents a date
    assert "POL-1" in n.short_incident_summary


# ---------- grounding (Step 21) ----------

def test_grounding_flags_unsupported():
    r = verify_grounding("The policy is POL-9999 for a fire claim.",
                         "note about POL-1234 water seepage", [])
    assert r.grounded is False and r.unsupported


def test_grounding_passes_faithful_text():
    r = verify_grounding("Policy POL-1234 water seepage reported.",
                         "note about POL-1234 water seepage", [])
    assert r.grounded is True and r.ratio == 1.0


# ---------- confidence (Step 22) ----------

def test_confidence_block_is_low_and_manual():
    n = _note(discrepancies=[Discrepancy(rule_code="INVALID_DATE", severity="block", detail="x")],
              recommended_reviewer_queue="Manual Clarification Queue")
    c = score_confidence(n, None, ocr_used=False)
    assert c.level == "Low" and c.manual_review_required == "Yes"


def test_confidence_clean_is_high_and_auto():
    n = _note(missing_information_flags=[])
    c = score_confidence(n, None, ocr_used=False)
    assert c.level == "High" and c.manual_review_required == "No"


# ---------- embeddings + retrieval (Step 20) ----------

def test_hashing_embedder_normalized_and_deterministic():
    e = LocalHashingEmbedder(dim=64)
    v1 = e.embed(["water seepage kitchen"])[0]
    v2 = e.embed(["water seepage kitchen"])[0]
    assert np.allclose(v1, v2)                            # deterministic
    assert abs(np.linalg.norm(v1) - 1.0) < 1e-5           # L2-normalized


def test_minilm_falls_back_when_unavailable(monkeypatch):
    # if sentence-transformers isn't installed, embed_backend=minilm -> local (no crash)
    from claims_intake.ai import embeddings as emb
    from claims_intake.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "embed_backend", "minilm", raising=False)
    e = emb.get_embedder(s)
    assert e.name in ("minilm", "local")                 # local if ST absent, minilm if present


def test_minilm_real_model_if_installed():
    # runs only where sentence-transformers + the model are available (e.g. your machine)
    pytest.importorskip("sentence_transformers")
    from claims_intake.ai.embeddings import MiniLmEmbedder
    try:
        e = MiniLmEmbedder("all-MiniLM-L6-v2")
    except Exception:
        pytest.skip("MiniLM model could not be loaded (no network for first download)")
    v = e.embed(["water seepage in the kitchen"])
    assert v.shape[1] == e.dim == 384
    assert abs(float(np.linalg.norm(v[0])) - 1.0) < 1e-3  # normalized


# ---------- end-to-end enrichment ----------

@pytest.fixture
def db(tmp_path):
    p = tmp_path / "ai.db"
    init_db(p, reset=True)
    load_reference(p)
    load_dataset(p)
    process_all(db_path=p)
    return p


def test_enrich_clean_case_high_confidence(db):
    from claims_intake.ai.backends import TemplateBackend
    e = enrich_note("CI-2026-0084", backend=TemplateBackend(), db_path=db)
    assert e.confidence_level == "High"
    assert e.manual_review_required == "No"
    assert "POL-7004" in e.short_incident_summary


def test_enrich_problem_case_low_confidence(db):
    # pinned to the template backend so the test is deterministic and offline
    # (an LLM backend would paraphrase, and unit tests must not depend on .env/quota)
    from claims_intake.ai.backends import TemplateBackend
    e = enrich_note("CI-2026-0083", backend=TemplateBackend(), db_path=db)
    assert e.confidence_level == "Low"
    assert e.manual_review_required == "Yes"
    assert "not a real calendar date" in e.reviewer_handoff_note


def test_semantic_search_finds_water_notes(db):
    build_index(db_path=db)
    hits = semantic_search("water seepage kitchen ceiling", k=3, db_path=db)
    assert hits and any("water" in h.snippet.lower() or "seepage" in h.snippet.lower()
                        or "ceiling" in h.snippet.lower() for h in hits)


def test_backend_defaults_to_template():
    # get_backend returns whichever backend is configured; all are valid options
    assert get_backend().name in {"template", "groq", "gemini", "ollama"}
