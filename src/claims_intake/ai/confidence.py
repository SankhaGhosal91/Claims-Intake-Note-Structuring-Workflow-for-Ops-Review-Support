"""Confidence scoring & manual-review decision engine (Step 22).

Combines every risk signal produced upstream into a single confidence level
(High / Medium / Low) and a final manual-review decision. This refines the
preliminary flag from Step 17 by also accounting for grounding and OCR quality.

The scoring is a transparent deductive rubric — no black box. Each risk subtracts
points from a perfect score; the remaining score maps to a level.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from claims_intake.ai.grounding import GroundingReport
from claims_intake.processing.models import ProcessedNote


@dataclass
class ConfidenceResult:
    level: str                                     # High | Medium | Low
    score: int
    manual_review_required: str                    # Yes | No
    reasons: list[str] = field(default_factory=list)


def score_confidence(note: ProcessedNote, grounding: GroundingReport | None = None,
                     ocr_used: bool = False) -> ConfidenceResult:
    score = 100
    reasons: list[str] = []

    has_block = any(d.severity == "block" for d in note.discrepancies)
    warns = [d for d in note.discrepancies if d.severity == "warn"]

    if has_block:
        score -= 60
        reasons.append("blocking discrepancy")
    for _ in warns:
        score -= 20
    if warns:
        reasons.append(f"{len(warns)} warning discrepancy(ies)")

    if note.detected_claim_category is None:
        score -= 20
        reasons.append("category undetermined")

    n_missing = len(note.missing_information_flags)
    if n_missing:
        score -= min(30, n_missing * 5)
        reasons.append(f"{n_missing} missing field(s)")

    if ocr_used:
        score -= 10
        reasons.append("text obtained via OCR (may contain recognition noise)")

    if grounding and not grounding.grounded:
        score -= 25
        reasons.append("narrative not fully grounded in source")

    score = max(0, score)
    level = "High" if score >= 75 else "Medium" if score >= 50 else "Low"

    # Routing (Step 17) is the primary manual-review driver; confidence refines it by
    # additionally holding LOW-confidence notes. Medium-confidence notes that routing
    # already sent to a category queue are allowed through (with the level recorded).
    manual = has_block or level == "Low" or \
        note.recommended_reviewer_queue == "Manual Clarification Queue"
    return ConfidenceResult(level=level, score=score,
                            manual_review_required="Yes" if manual else "No",
                            reasons=reasons or ["no risk factors detected"])
