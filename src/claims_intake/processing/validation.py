"""Validation engine (Step 12).

Takes the extracted fields and judges their *business* validity, emitting a
discrepancy for anything wrong (e.g. an impossible date). Extraction finds values;
validation decides whether they're acceptable. Kept separate so each concern is
auditable on its own.
"""
from __future__ import annotations

from claims_intake.processing.models import Discrepancy, ExtractedField


def validate_fields(fields: list[ExtractedField]) -> list[Discrepancy]:
    """Return discrepancies for invalid/inconsistent extracted fields."""
    discrepancies: list[Discrepancy] = []
    by_name = {f.name: f for f in fields}

    date = by_name.get("incident_date")
    if date and date.status == "invalid":
        discrepancies.append(Discrepancy(
            rule_code="INVALID_DATE", severity="block",
            detail=f"incident date '{date.value}' is not a real calendar date"))

    # a policy reference that is present must match the canonical shape
    pol = by_name.get("policy_reference")
    if pol and pol.status == "present" and pol.value and not pol.value.upper().startswith("POL-"):
        discrepancies.append(Discrepancy(
            rule_code="MALFORMED_POLICY_REF", severity="warn",
            detail=f"policy reference '{pol.value}' has an unexpected format"))

    return discrepancies
