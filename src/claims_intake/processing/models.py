"""Structured output contracts (Pydantic) for the deterministic layer.

The brief asks for Pydantic validation of structured output. These models are the
typed contract every processed note must satisfy before it is written or exported —
they also keep extracted facts and (later) generated text in separate fields.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel

FieldStatus = Literal["present", "missing", "invalid"]
Severity = Literal["info", "warn", "block"]


class ExtractedField(BaseModel):
    """One deterministically extracted fact, with provenance."""
    name: str
    value: Optional[str] = None
    status: FieldStatus
    source_span: Optional[str] = None      # the substring it came from
    extractor: Optional[str] = None        # which rule produced it

    def display_value(self) -> str:
        """value when present, else the literal status ('missing'/'invalid')."""
        return self.value if self.status == "present" and self.value else self.status


class DocumentMention(BaseModel):
    doc_code: Optional[str] = None
    surface_text: str
    available: Optional[bool] = None       # True / False / None (unknown)


class Discrepancy(BaseModel):
    rule_code: str
    severity: Severity
    detail: str


class CategoryResult(BaseModel):
    category_code: Optional[str] = None
    category_label: Optional[str] = None
    score: int = 0
    matched_keywords: list[str] = []
    confident: bool = False


class ProcessedNote(BaseModel):
    """The reviewer-ready structured record (deterministic layer output)."""
    claim_note_id: str
    detected_claim_category: Optional[str] = None
    extracted_key_fields: dict[str, str]                 # name -> value|'missing'|'invalid'
    supporting_document_mentions: list[DocumentMention]
    missing_information_flags: list[str]
    discrepancies: list[Discrepancy]
    urgency_indicator: str
    recommended_reviewer_queue: str
    manual_review_required: str                          # 'Yes' | 'No' (preliminary; Step 22 refines)
    # narrative + confidence fields are intentionally absent here — they belong to
    # the AI layer (Steps 19-22) and must not be produced deterministically.
