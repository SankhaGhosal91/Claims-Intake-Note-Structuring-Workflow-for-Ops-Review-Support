"""Evaluation Suite (Step 30).

A reproducible scorecard for the deterministic pipeline, scored against the dataset's
starter labels. Starter labels are imperfect hints, so these are *directional* quality
metrics, not certified accuracy — the report says so. Metrics:

  * category agreement       — detected vs starter category
  * manual-review agreement  — our flag vs expected_manual_review
  * queue agreement          — recommended queue vs starter queue
  * extraction coverage      — % of key fields extracted (present) per field
  * edge-case detection      — did we catch the known invalid-date / mismatch cases
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from claims_intake.db import get_connection


@dataclass
class EvalReport:
    n: int
    category_agreement: float
    manual_review_agreement: float
    queue_agreement: float
    extraction_coverage: dict[str, float] = field(default_factory=dict)
    edge_cases: dict[str, bool] = field(default_factory=dict)
    caveat: str = ("Starter labels are imperfect synthetic hints; figures are "
                   "directional, not certified accuracy.")

    def to_dict(self) -> dict:
        return {"n": self.n, "category_agreement": self.category_agreement,
                "manual_review_agreement": self.manual_review_agreement,
                "queue_agreement": self.queue_agreement,
                "extraction_coverage": self.extraction_coverage,
                "edge_cases": self.edge_cases, "caveat": self.caveat}


def _pct(num: int, den: int) -> float:
    return round(num / den, 3) if den else 0.0


def evaluate(db_path=None) -> EvalReport:
    with get_connection(db_path) as c:
        rows = c.execute(
            "SELECT p.claim_note_id, p.detected_claim_category, p.manual_review_required,"
            " p.recommended_reviewer_queue, p.extracted_key_fields,"
            " s.starter_claim_category, s.expected_manual_review, s.recommended_queue "
            "FROM processed_notes p JOIN starter_labels s USING(claim_note_id)").fetchall()

    n = len(rows)
    cat = man = queue = 0
    field_present: dict[str, int] = {}
    field_total: dict[str, int] = {}

    for r in rows:
        if (r["detected_claim_category"] or "") == (r["starter_claim_category"] or ""):
            cat += 1
        ours = r["manual_review_required"] == "Yes"
        theirs = str(r["expected_manual_review"]).strip().lower() == "yes"
        if ours == theirs:
            man += 1
        if (r["recommended_reviewer_queue"] or "") == (r["recommended_queue"] or ""):
            queue += 1
        for name, val in json.loads(r["extracted_key_fields"] or "{}").items():
            field_total[name] = field_total.get(name, 0) + 1
            if val not in ("missing", "invalid"):
                field_present[name] = field_present.get(name, 0) + 1

    coverage = {k: _pct(field_present.get(k, 0), v) for k, v in sorted(field_total.items())}

    # known edge cases (see dataset): did the pipeline catch them?
    edge = {}
    with get_connection(db_path) as c:
        def has_disc(nid, code):
            return c.execute("SELECT 1 FROM discrepancies WHERE claim_note_id=? AND rule_code=?",
                             (nid, code)).fetchone() is not None
        edge["invalid_date_0083"] = has_disc("CI-2026-0083", "INVALID_DATE")
        edge["category_mismatch_0083"] = has_disc("CI-2026-0083", "CATEGORY_MISMATCH")
        edge["amount_mismatch_0082"] = has_disc("CI-2026-0082", "AMOUNT_MISMATCH")
        edge["doc_unavailable_0085"] = has_disc("CI-2026-0085", "DOC_UNAVAILABLE")

    return EvalReport(n=n, category_agreement=_pct(cat, n),
                      manual_review_agreement=_pct(man, n), queue_agreement=_pct(queue, n),
                      extraction_coverage=coverage, edge_cases=edge)
