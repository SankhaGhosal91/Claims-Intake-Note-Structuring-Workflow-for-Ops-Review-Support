# Limitations Note

## Scope limitations (by design)
- The system performs **first-pass structuring only**. It never decides, approves,
  rejects, prices, or assesses liability on a claim.
- Detected category and recommended queue are **routing suggestions** for a human
  reviewer, not determinations.
- Where information is absent, the system flags it as missing. It does not infer or
  fabricate values.

## Current limitations at end of Phase 1
- Only the **foundation** exists so far: project structure, database, reference data,
  and the loaded synthetic dataset. No extraction, classification, narrative, or UI
  has been built yet (those are Phases 2–8).
- Ingestion currently reads the pack's **CSV**. Multi-format intake (raw `.txt`
  exports, JSONL, attachments, OCR) arrives in Phase 2 (Steps 6–10).
- The category keyword lists were derived from the 85 synthetic notes and will need
  tuning against real intake language.

## Current limitations at end of Phase 7
- Phases 1–7 exist: full backend, application layer, and **enterprise features** — a RAG
  assistant (grounded, cited), richer operational dashboards, a reproducible evaluation
  suite, opt-in API-key/CORS hardening, and Docker/compose deployment. Only the **AI
  observability & explainability lab** (Phase 8, Step 31) remains.
- **RAG recall** is bounded by the embedder: MiniLM is good, the local hashing fallback is
  lexical. The assistant answers only from retrieved excerpts (by design) so it can miss
  claims that weren't retrieved.
- **Evaluation is directional** against synthetic starter labels — a sanity signal, not a
  certified benchmark.
- **Security is opt-in** and basic (API key + CORS); production would add TLS, rate
  limiting, and real identity (the seam is ready).

## Current limitations at end of Phase 6
- Phases 1–6 exist: the full backend plus the **application layer** — a FastAPI REST API
  (Step 27) and a Streamlit reviewer portal (Step 28). No **RAG assistant, dashboards,
  eval/security hardening, or observability lab** yet (Phases 7–8).
- **Single-reviewer, no login** by design (see ADR 0002). Auth/roles and Postgres are
  structured-in via the `security.py` seam and `service.py` data layer, but not built.
- The portal calls the service layer **in-process**; it is not hardened for concurrent
  multi-user access (SQLite write concurrency limits apply).
- Reviewer actions are **workflow-only** and recorded to the audit trail; the app makes
  no claim decisions.

## Current limitations at end of Phase 5
- Phases 1–5 exist: foundation, ingestion, deterministic processing, AI layer, and the
  **quality-control & resilience layer** (duplicate detection, tamper-evident timeline,
  quarantine management, retry/recovery). No **API or UI** yet (Phases 6–8) — everything
  runs via scripts.
- **Duplicate detection** default is fuzzy text similarity; it can miss meaning-level
  duplicates with no shared words unless run with `--semantic` (MiniLM). Threshold is
  tuned conservatively on synthetic data.
- **Timeline sealing detects tampering, it does not prevent it** — appropriate for an
  audit trail on SQLite; a true append-only ledger would be a later hardening step.
- **Recovery** re-completes whole notes; it does not checkpoint mid-note.

## Current limitations at end of Phase 4
- The foundation (P1), ingestion (P2), deterministic processing (P3), and the **AI layer**
  (P4) exist. The AI layer adds a generated summary + handoff note, semantic search, a
  grounding check, and confidence scoring. No **duplicate/quarantine workflow, API, or UI**
  yet (Phases 5–8).
- **Narrative** defaults to a deterministic template (no key). With Gemini it is richer but
  still grounding-checked; ungrounded statements are flagged, and on any LLM error the
  system falls back to the safe template.
- **Semantic search** defaults to a local *lexical* hashing embedder — it matches on shared
  words, not deep meaning. Switch `CLAIMS_EMBED_BACKEND=gemini` for true semantic recall.
- **Confidence** is a transparent rubric tuned on synthetic data; weights need calibration
  against real reviewer decisions.

## Current limitations at end of Phase 3
- The **foundation** (Phase 1), **multi-format ingestion** (Phase 2), and the
  **deterministic processing layer** (Phase 3) exist: fields are extracted, validated,
  classified, checked for missing info and discrepancies, and routed to a queue — all by
  auditable rules. No **generated narrative, confidence scoring, RAG, or UI** yet
  (Phases 4–8). The `short_incident_summary`, `reviewer_handoff_note`, and
  `confidence_level` fields are intentionally still empty.
- **Extraction is conservative**: only labelled locations are read, category is
  keyword-based, and amount mismatch is phrase-based (not arithmetic). It never
  fabricates — gaps are flagged, not filled. See `docs/evaluation_summary.md`.
- **Routing is safety-biased** — most unclear notes go to manual clarification; this is a
  deliberate first-pass choice, tunable later.
- **OCR is imperfect** by nature. Tesseract misreads some characters (e.g. "CI" → "Cl"),
  so text pulled from images/scanned PDFs carries noise. Downstream extraction must be
  tolerant, and normalization only cleans structure, not recognition errors.
- **Duplicate detection is exact**, on normalized-text hash. The same claim arriving as a
  clean PDF and as a noisy scan will *not* be auto-merged — that is semantic duplication,
  handled later in Step 23.
- **Scanned-PDF detection is threshold-based** (text-layer length). PDFs that mix a thin
  text layer with scanned images may need per-page OCR decisions (future refinement).
- Sample attachments are **synthetic fixtures** for testing the pipeline, not a benchmark
  of real-world OCR accuracy.

## Data limitations
- The dataset is **synthetic** (85 records) and intentionally messy/ambiguous. It is
  suitable for prototyping, not for measuring production accuracy.
- Starter labels are imperfect by design and are used only as evaluation hints.

## Operational limitations
- SQLite suits a single-reviewer laptop prototype. Concurrent multi-user write load
  would require a server-grade database (out of scope for this brief).
