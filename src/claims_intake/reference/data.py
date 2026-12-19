"""Canonical reference taxonomies (Step 4).

These are the *system-owned* controlled vocabularies. They are defined in code (so
they are reviewable and version-controlled) and loaded into the DB by ``loader.py``.

Sources:
  * Queue taxonomy      -> dataset pack ``reviewer_queue_mapping.csv``
  * Category set         -> distinct starter categories observed in the pack
  * Keywords / synonyms  -> derived from the intake-note language in the pack
Keywords power deterministic classification (Step 13) and doc detection (Step 14);
they are hints for routing, not claim decisions.
"""
from __future__ import annotations

# ── Claim categories ────────────────────────────────────────────────────────
# (code, label, description, [keywords])
CATEGORIES: list[tuple[str, str, str, list[str]]] = [
    ("MOTOR_ACCIDENT", "Motor Accident",
     "Vehicle collision, body damage, or parked-vehicle damage.",
     ["collision", "bumper", "grill", "vehicle", "car", "dent", "scratch",
      "garage", "traffic signal", "side panel", "door dent", "rear bumper",
      "vehicle body", "parked"]),
    ("PROPERTY_WATER", "Property Water Damage",
     "Water seepage, leakage, or rain ingress affecting property.",
     ["water seepage", "seepage", "leak", "leakage", "rainwater", "ceiling",
      "kitchen cabinet", "wall paint", "balcony door", "damp"]),
    ("PROPERTY_FIRE", "Property Fire/Smoke",
     "Fire or smoke damage to property.",
     ["fire", "smoke", "short circuit", "electrical panel", "burn", "appliance short"]),
    ("TRAVEL_BAGGAGE", "Travel Delay/Baggage",
     "Travel delay, baggage delay, or baggage damage.",
     ["baggage", "flight delay", "boarding pass", "airline", "travel delay",
      "onward connection", "checked baggage", "hotel stay", "delay confirmation"]),
    ("DEVICE_DAMAGE", "Device/Personal Item Damage",
     "Damage to a personal device or item.",
     ["laptop", "tablet", "phone", "device", "display", "screen", "liquid spill",
      "flickering", "bag impact", "personal item"]),
    ("HEALTH_REIMB", "Health Reimbursement",
     "Reimbursement of medical/hospital expenses.",
     ["reimbursement", "hospital", "hospital bill", "discharge", "diagnosis",
      "medical", "admission", "emergency visit", "bill breakup"]),
    ("COMMERCIAL_EQUIP", "Commercial Equipment",
     "Damage to business/commercial equipment.",
     ["printer", "equipment", "office printer", "asset tag", "machine",
      "commercial", "supervisor note", "internal move"]),
    ("THIRD_PARTY", "Third-Party Contact",
     "Standalone third-party contact note; usually needs human clarification.",
     ["third party", "third-party", "other vehicle", "counterparty"]),
]

# ── Reviewer queues (from reviewer_queue_mapping.csv) ────────────────────────
# queue_label -> (reviewer_use, [typical_missing_details], is_manual_clarification)
QUEUES: dict[str, tuple[str, list[str], bool]] = {
    "Motor Claims Intake": (
        "First-pass motor claim note structuring and document readiness check.",
        ["incident date", "vehicle photos", "garage estimate", "third-party details"], False),
    "Property Claims Intake": (
        "Property damage intake preparation and supporting document check.",
        ["damage photos", "cause description", "repair estimate", "property address"], False),
    "Health Reimbursement Review": (
        "Health expense reimbursement document readiness check.",
        ["bill breakup", "discharge summary", "payment receipt", "diagnosis note"], False),
    "Travel Claims Intake": (
        "Travel delay, baggage delay, or baggage damage intake sorting.",
        ["boarding pass", "airline confirmation", "baggage report", "expense receipts"], False),
    "Asset and Device Claims": (
        "Personal item or device damage intake structuring.",
        ["purchase invoice", "item photos", "repair estimate", "serial number"], False),
    "Commercial Equipment Review": (
        "Business equipment damage note triage and document readiness check.",
        ["asset tag", "equipment invoice", "damage photos", "supervisor note"], False),
    "Manual Clarification Queue": (
        "Human review needed before normal queue routing.",
        ["multiple missing fields", "category mismatch", "unclear incident sequence",
         "invalid date"], True),
}

# ── Category -> Queue routing (Step 17 default map) ──────────────────────────
# THIRD_PARTY has no dedicated queue in the pack; it defaults to manual review.
CATEGORY_TO_QUEUE: dict[str, str] = {
    "MOTOR_ACCIDENT": "Motor Claims Intake",
    "PROPERTY_WATER": "Property Claims Intake",
    "PROPERTY_FIRE": "Property Claims Intake",
    "HEALTH_REIMB": "Health Reimbursement Review",
    "TRAVEL_BAGGAGE": "Travel Claims Intake",
    "DEVICE_DAMAGE": "Asset and Device Claims",
    "COMMERCIAL_EQUIP": "Commercial Equipment Review",
    "THIRD_PARTY": "Manual Clarification Queue",
}

# ── Supporting-document taxonomy (Step 14) ───────────────────────────────────
# (doc_code, doc_label, [synonyms], [relevant category codes])
DOCUMENT_TYPES: list[tuple[str, str, list[str], list[str]]] = [
    ("DAMAGE_PHOTOS", "damage photos", ["damage photo", "photos", "vehicle photos", "item photos"],
     ["MOTOR_ACCIDENT", "PROPERTY_WATER", "PROPERTY_FIRE", "DEVICE_DAMAGE", "COMMERCIAL_EQUIP"]),
    ("REPAIR_ESTIMATE", "repair estimate", ["repair quote", "repair quotation", "garage estimate"],
     ["MOTOR_ACCIDENT", "PROPERTY_WATER", "DEVICE_DAMAGE"]),
    ("POLICE_INTIMATION", "police intimation", ["police report", "police intimation"],
     ["MOTOR_ACCIDENT"]),
    ("DRIVER_STATEMENT", "driver statement", ["driver statement"], ["MOTOR_ACCIDENT"]),
    ("INSPECTION_REQUEST", "inspection request", ["inspection request"],
     ["PROPERTY_WATER", "PROPERTY_FIRE"]),
    ("INCIDENT_STATEMENT", "incident statement", ["incident statement"],
     ["PROPERTY_FIRE", "DEVICE_DAMAGE"]),
    ("HOSPITAL_BILL", "hospital bill", ["hospital bill", "bill", "bill breakup"], ["HEALTH_REIMB"]),
    ("DISCHARGE_SUMMARY", "discharge summary", ["discharge summary", "discharge paper"],
     ["HEALTH_REIMB"]),
    ("PAYMENT_RECEIPT", "payment receipt", ["payment receipt", "receipt"], ["HEALTH_REIMB"]),
    ("PURCHASE_INVOICE", "purchase invoice", ["purchase invoice", "invoice", "appliance invoice"],
     ["DEVICE_DAMAGE", "COMMERCIAL_EQUIP", "PROPERTY_FIRE"]),
    ("BOARDING_PASS", "boarding pass", ["boarding pass"], ["TRAVEL_BAGGAGE"]),
    ("AIRLINE_LETTER", "airline letter", ["airline letter", "airline confirmation",
     "delay confirmation"], ["TRAVEL_BAGGAGE"]),
    ("BAGGAGE_REPORT", "baggage report", ["baggage report", "baggage tag"], ["TRAVEL_BAGGAGE"]),
    ("TRAVEL_INVOICE", "travel invoice", ["travel invoice", "expense receipts"], ["TRAVEL_BAGGAGE"]),
    ("SERVICE_CENTER_NOTE", "service center note", ["service center note"], ["DEVICE_DAMAGE"]),
]

# ── Urgency cue phrases (Step 18) ────────────────────────────────────────────
# phrase -> urgency level. Matching is case-insensitive substring.
URGENCY_CUES: dict[str, str] = {
    "urgent": "Urgent",
    "urgently": "Urgent",
    "immediately": "Urgent",
    "asap": "Urgent",
    "escalate": "Urgent",
    # NOTE: "emergency" is deliberately NOT a cue — in health claims it describes the
    # admission type ("emergency admission"), not the operational urgency of the note.
    "call back requested": "Normal",
    "callback": "Normal",
    "email follow-up preferred": "Low",
    "not urgent": "Low",
    "low priority": "Low",
    "marked low": "Low",
}

# Phrases that indicate a document is mentioned but NOT actually available (Step 14).
DOC_UNAVAILABLE_CUES: list[str] = [
    "one attachment unreadable", "not visible", "not accessible", "pending",
    "to be sent", "unreadable", "no attachments found", "not available",
    "mentioned but not visible",
]
