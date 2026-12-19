"""Reviewer queue routing (Step 17).

Maps the detected category to its reviewer queue, but overrides to the Manual
Clarification Queue when the note isn't clean: a blocking discrepancy, an uncertain
category, several missing fields, or any warning-level discrepancy. Returns the
queue, a preliminary manual-review flag, and the reason (for the audit trail).
"""
from __future__ import annotations

from claims_intake.processing.models import CategoryResult, Discrepancy
from claims_intake.reference.data import CATEGORY_TO_QUEUE

MANUAL_QUEUE = "Manual Clarification Queue"


def route(category: CategoryResult, discrepancies: list[Discrepancy],
          missing_flags: list[str]) -> tuple[str, bool, str]:
    """Return (queue_label, manual_review_required, reason)."""
    reasons: list[str] = []

    has_block = any(d.severity == "block" for d in discrepancies)
    has_warn = any(d.severity == "warn" for d in discrepancies)
    many_missing = len(missing_flags) >= 3
    uncertain = not category.confident or not category.category_code

    if has_block:
        reasons.append("blocking discrepancy")
    if has_warn:
        reasons.append("unresolved discrepancy")
    if uncertain:
        reasons.append("uncertain category")
    if many_missing:
        reasons.append(f"{len(missing_flags)} missing fields")

    if reasons:
        return MANUAL_QUEUE, True, "; ".join(reasons)

    base_queue = CATEGORY_TO_QUEUE.get(category.category_code or "", MANUAL_QUEUE)
    if base_queue == MANUAL_QUEUE:
        return MANUAL_QUEUE, True, "no dedicated queue for category"
    return base_queue, False, f"routed by category ({category.category_label})"
