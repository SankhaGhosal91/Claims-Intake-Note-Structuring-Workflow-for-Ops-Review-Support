"""Phase 4 — AI layer (Steps 19-22) + RAG assistant (Step 29)."""
from claims_intake.ai.backends import get_backend
from claims_intake.ai.pipeline import enrich_note, enrich_all, EnrichedNote
from claims_intake.ai.retrieval import build_index, semantic_search
from claims_intake.ai.rag import ask, RagAnswer

__all__ = ["get_backend", "enrich_note", "enrich_all", "EnrichedNote",
           "build_index", "semantic_search", "ask", "RagAnswer"]
