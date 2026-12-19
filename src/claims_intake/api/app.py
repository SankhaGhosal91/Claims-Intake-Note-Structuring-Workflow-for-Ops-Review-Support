"""FastAPI backend & batch processing APIs (Step 27).

A thin HTTP layer over the service layer. Every endpoint receives the current user via
the auth seam (single-reviewer today). The app exposes claim reads, single/batch
ingestion + processing, semantic search, quality-control views, and reviewer workflow
actions. It never makes claim decisions — reviewer actions are workflow-only.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from claims_intake import __version__
from claims_intake.api import service
from claims_intake.api.schemas import (
    ClaimSummary, GenericResult, IngestBatchRequest, IngestRequest, ReviewRequest, SearchHitOut,
)
from claims_intake.api.security import User, api_key_is_valid, get_current_user
from claims_intake.config import get_settings
from claims_intake import qc


def _api_key_guard(request: Request, x_api_key: str | None = Header(default=None)):
    """Global dependency: enforce X-API-Key when CLAIMS_API_KEY is set (health exempt)."""
    if request.url.path == "/health":
        return
    if not api_key_is_valid(x_api_key):
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Claims Intake Intelligence API",
        version=__version__,
        description="First-pass claim intake structuring. Supports reviewers; makes no "
                    "claim decisions.",
        dependencies=[Depends(_api_key_guard)],       # no-op unless CLAIMS_API_KEY is set
    )
    origins = [o.strip() for o in (settings.cors_origins or "*").split(",")]
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"],
    )

    # ---- health ----
    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    # ---- dashboard ----
    @app.get("/stats")
    def get_stats(user: User = Depends(get_current_user)) -> dict:
        return service.stats()

    # ---- claims ----
    @app.get("/claims", response_model=list[ClaimSummary])
    def list_claims(
        queue: str | None = None, manual_review: str | None = None,
        confidence: str | None = None, category: str | None = None,
        limit: int = Query(100, le=500), offset: int = 0,
        user: User = Depends(get_current_user),
    ):
        return service.list_claims(queue=queue, manual_review=manual_review,
                                   confidence=confidence, category=category,
                                   limit=limit, offset=offset)

    @app.get("/claims/{claim_note_id}")
    def get_claim(claim_note_id: str, user: User = Depends(get_current_user)) -> dict:
        claim = service.get_claim(claim_note_id)
        if claim is None:
            raise HTTPException(status_code=404, detail="claim not found")
        return claim

    @app.post("/claims/{claim_note_id}/reprocess")
    def reprocess(claim_note_id: str, enrich: bool = True,
                  user: User = Depends(get_current_user)) -> dict:
        claim = service.get_claim(claim_note_id)
        if claim is None:
            raise HTTPException(status_code=404, detail="claim not found")
        return service.process_and_enrich(claim_note_id, enrich=enrich)

    @app.post("/claims/{claim_note_id}/review", response_model=GenericResult)
    def review(claim_note_id: str, body: ReviewRequest,
               user: User = Depends(get_current_user)) -> GenericResult:
        if service.get_claim(claim_note_id) is None:
            raise HTTPException(status_code=404, detail="claim not found")
        res = service.review_action(claim_note_id, body.action, body.note, user.username)
        return GenericResult(**{"status": res.get("status", "error"), **res})

    # ---- ingestion (single + batch) ----
    @app.post("/ingest", response_model=GenericResult)
    def ingest(body: IngestRequest, user: User = Depends(get_current_user)) -> GenericResult:
        res = service.ingest_text(body.text, claim_note_id=body.claim_note_id,
                                  source_channel=body.source_channel)
        if body.process and res.get("status") == "ingested":
            service.process_and_enrich(res["claim_note_id"])
        return GenericResult(**res)

    @app.post("/ingest/batch")
    def ingest_batch(body: IngestBatchRequest,
                     user: User = Depends(get_current_user)) -> dict:
        results = []
        for n in body.notes:
            res = service.ingest_text(n.text, claim_note_id=n.claim_note_id,
                                      source_channel=n.source_channel)
            if n.process and res.get("status") == "ingested":
                service.process_and_enrich(res["claim_note_id"])
            results.append(res)
        summary = {"ingested": sum(r["status"] == "ingested" for r in results),
                   "duplicate": sum(r["status"] == "duplicate" for r in results),
                   "rejected": sum(r["status"] == "rejected" for r in results)}
        return {"summary": summary, "results": results}

    # ---- search ----
    @app.get("/search", response_model=list[SearchHitOut])
    def search(q: str, k: int = Query(5, le=25), user: User = Depends(get_current_user)):
        return service.search(q, k=k)

    # ---- RAG assistant (Step 29) ----
    @app.get("/assistant")
    def assistant(q: str, k: int = Query(5, le=15),
                  user: User = Depends(get_current_user)) -> dict:
        from claims_intake.ai import ask
        ans = ask(q, k=k)
        return {"question": ans.question, "answer": ans.answer,
                "sources": ans.sources, "generated_by": ans.generated_by}

    # ---- quality control ----
    @app.get("/quarantine")
    def quarantine(resolved: bool = False, user: User = Depends(get_current_user)) -> list[dict]:
        return service.list_quarantine(resolved=resolved)

    @app.post("/quarantine/{item_id}/resolve", response_model=GenericResult)
    def resolve_quarantine(item_id: int, note: str = "",
                           user: User = Depends(get_current_user)) -> GenericResult:
        ok = qc.resolve_quarantine(item_id, note)
        return GenericResult(status="resolved" if ok else "not_found")

    @app.get("/duplicates")
    def duplicates(user: User = Depends(get_current_user)) -> list[dict]:
        return service.list_duplicates()

    @app.post("/recover")
    def recover(user: User = Depends(get_current_user)) -> dict:
        rep = qc.recover()
        return {"processed": rep.processed_now, "enriched": rep.enriched_now,
                "failures": rep.failures}

    return app


app = create_app()
