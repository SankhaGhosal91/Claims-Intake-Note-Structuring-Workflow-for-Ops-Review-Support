"""API request/response schemas (Step 27) — the public HTTP contract."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class IngestRequest(BaseModel):
    text: str
    claim_note_id: Optional[str] = None
    source_channel: Optional[str] = None
    process: bool = True                    # process + enrich immediately after ingest


class IngestBatchRequest(BaseModel):
    notes: list[IngestRequest]


class ReviewRequest(BaseModel):
    action: str                             # reviewed | needs_info | comment
    note: str = ""


class ClaimSummary(BaseModel):
    claim_note_id: str
    detected_claim_category: Optional[str] = None
    urgency_indicator: Optional[str] = None
    recommended_reviewer_queue: Optional[str] = None
    confidence_level: Optional[str] = None
    manual_review_required: Optional[str] = None
    short_incident_summary: Optional[str] = None


class SearchHitOut(BaseModel):
    claim_note_id: str
    score: float
    snippet: str


class GenericResult(BaseModel):
    status: str
    detail: Optional[str] = None
    claim_note_id: Optional[str] = None
    data: Optional[dict[str, Any]] = None
