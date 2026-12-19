"""Missing information detection (Step 15).

Flags required details that are absent or invalid — both key fields and the
category-specific supporting documents a reviewer would expect. These flags tell a
reviewer exactly what to chase, and feed routing/manual-review decisions.
"""
from __future__ import annotations

from claims_intake.processing.models import DocumentMention, ExtractedField

# fields every claim note should carry
_REQUIRED_FIELDS = ["policy_reference", "claimant_reference", "incident_date",
                    "location", "amount_or_estimate"]

# documents a reviewer expects, by category code
_REQUIRED_DOCS: dict[str, list[str]] = {
    "MOTOR_ACCIDENT": ["DAMAGE_PHOTOS", "REPAIR_ESTIMATE"],
    "PROPERTY_WATER": ["DAMAGE_PHOTOS"],
    "PROPERTY_FIRE": ["DAMAGE_PHOTOS"],
    "HEALTH_REIMB": ["HOSPITAL_BILL", "DISCHARGE_SUMMARY"],
    "TRAVEL_BAGGAGE": ["BOARDING_PASS"],
    "DEVICE_DAMAGE": ["PURCHASE_INVOICE"],
    "COMMERCIAL_EQUIP": ["PURCHASE_INVOICE"],
}

_DOC_LABEL = {
    "DAMAGE_PHOTOS": "damage photos", "REPAIR_ESTIMATE": "repair estimate",
    "HOSPITAL_BILL": "hospital bill", "DISCHARGE_SUMMARY": "discharge summary",
    "BOARDING_PASS": "boarding pass", "PURCHASE_INVOICE": "purchase invoice",
}


def detect_missing(fields: list[ExtractedField], mentions: list[DocumentMention],
                   category_code: str | None) -> list[str]:
    flags: list[str] = []
    by_name = {f.name: f for f in fields}

    for name in _REQUIRED_FIELDS:
        f = by_name.get(name)
        if not f or f.status == "missing":
            flags.append(f"{name} missing")
        elif f.status == "invalid":
            flags.append(f"{name} invalid")

    # category-specific documents that are absent or present-but-unavailable
    available_docs = {m.doc_code for m in mentions if m.available}
    for doc_code in _REQUIRED_DOCS.get(category_code or "", []):
        if doc_code not in available_docs:
            flags.append(f"{_DOC_LABEL.get(doc_code, doc_code)} missing")

    return flags
