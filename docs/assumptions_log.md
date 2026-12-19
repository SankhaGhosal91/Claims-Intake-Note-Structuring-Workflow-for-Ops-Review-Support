# Assumptions Log

Running record of decisions made where the brief or data left room for judgement.
Each entry: what was assumed, why, and how to revisit it.

| # | Phase | Assumption | Rationale | Revisit if… |
|---|-------|-----------|-----------|-------------|
| A1 | 1 | Storage is a single local SQLite file. | Brief requires laptop-only, no heavy cloud. | Moving to multi-user server deployment. |
| A2 | 1 | `claim_note_id` is the stable business key. | Present and unique in the pack. | Real feeds lack a stable ID (then hash-based ID). |
| A3 | 4 | The 8 categories observed in the pack are the full category set. | Only categories present in synthetic data. | New categories appear in production notes. |
| A4 | 4 | `Third-Party Contact` routes to the Manual Clarification Queue. | It has no dedicated queue in `reviewer_queue_mapping.csv` and reads as a fragment needing human context. | Business defines a dedicated third-party queue. |
| A5 | 4 | Category-detection keywords are hints for routing, not decisions. | Keeps the system inside "first-pass structuring only". | Never — this is a hard guardrail. |
| A6 | 5 | Starter labels are evaluation-only and never enter system output. | Brief: starter labels "should not be treated as always perfect". | Never — enforced by table separation. |
| A7 | 5 | Idempotency key = SHA-256 of whitespace-normalized, lowercased note text. | Detects re-ingestion of the same note regardless of trivial formatting. | Step 9/10 refine normalization (hashes recompute on re-ingest). |
| A8 | 1 | Default AI backend is `template` (no network, no key). | Brief prefers low-cost/offline; OpenAI/Ollama are optional. | A hosted model is explicitly required. |
| A9 | 1 | Full DB schema is frozen now (all 31 steps), populated progressively. | Avoids destructive migrations mid-build. | A later step needs a structural change (versioned migration). |
| A10 | 2 | A PDF with < 20 extractable characters is treated as scanned and sent to OCR. | Reliable signal separating text PDFs from image-only PDFs in the fixtures. | Real PDFs mix thin text layers with images (then per-page detection). |
| A11 | 2 | Content-level idempotency uses the hash of the *normalized* text. | Trivial formatting differences shouldn't create duplicate notes. | Need to preserve exact-byte distinctions (then also store file hash, already done). |
| A12 | 2 | OCR noise means the same content via image vs. clean text is *not* auto-merged. | Hash dedup is exact by design; semantic dedup is Step 23's job. | Step 23 adds fuzzy/semantic duplicate detection. |
| A13 | 2 | Word fixtures are generated with `python-docx` (not docx-js). | They are simple synthetic test files; keeps the generator pure-Python and reproducible. | We need to produce richly formatted Word deliverables (then use the docx skill). |
| A14 | 2 | Generated note IDs are `ING-<first 10 hex of content hash>`. | Deterministic, so re-ingesting identical content maps to the same ID. | Collisions at scale (10 hex ≈ 40 bits is ample for a prototype; widen if needed). |
| A15 | 3 | Only *labelled* locations are extracted ("Loc: Pune"); bare city names are left missing. | Never fabricate; a bare token is ambiguous. | Add a gazetteer of known cities for safe unlabelled extraction. |
| A16 | 3 | Category classification is keyword-scoring; ties/zero-score ⇒ uncertain ⇒ manual. | Deterministic and auditable; safe when unsure. | Accuracy needs to exceed what keywords allow (then add the AI classifier). |
| A17 | 3 | Routing is safety-biased: any block/warn discrepancy, uncertain category, or ≥3 missing fields ⇒ Manual Clarification Queue. | A first-pass tool must not wave through unclear claims. | Business wants higher auto-routing throughput (tune thresholds). |
| A18 | 3 | `manual_review_required` set here is *preliminary*; Step 22 refines it with confidence scoring. | Manual flag is naturally deterministic and needed for routing now. | Never — Step 22 layers on top, it doesn't remove this. |
| A19 | 3 | `AMOUNT_MISMATCH` triggers on explicit "do not match" phrasing, not arithmetic. | The pack states mismatches in prose. | Line-item totals need reconciling (add arithmetic check). |
| A20 | 3 | "emergency" is not an urgency cue. | In health claims it describes admission type, not operational urgency. | A real "emergency" escalation vocabulary is defined. |
| A21 | 4 | Default AI backend is `template` (offline, no key); Gemini is opt-in. | Keeps the brief's "runs with no API key" promise; cost-conscious. | A hosted model is mandated (set `CLAIMS_AI_BACKEND=gemini`). |
| A22 | 4 | Generated narrative is always grounding-checked before it's trusted. | Anti-hallucination guard; a first-pass tool must not assert unverified facts. | Never — this is a core safety property. |
| A23 | 4 | Default embeddings use a local hashing embedder (offline, numpy-only). | Runs with no key/network; adequate for prototype semantic search. | Need semantic (not lexical) recall — switch to Gemini or sentence-transformers. |
| A24 | 4 | Confidence is a transparent deductive rubric; routing stays the primary manual-review driver, confidence adds Low-confidence holds. | Explainable, avoids a black box, and keeps manual volume sane. | Tune weights against real reviewer outcomes. |
| A25 | 4 | Grounding treats provenance-backed extracted facts (and the derived category) as valid support, alongside the source text. | Those facts are themselves traceable to the note. | Stricter source-only grounding is required. |
| A26 | 5 | Grounding verifies only *concrete facts* (references, numbers, amounts, dates), not fluent phrasing. | Fixed a false-positive storm where every fluent LLM summary was flagged; style words aren't facts. | Never — verifying phrasing was the bug. |
| A27 | 5 | Duplicate detection default threshold is 0.80 (fuzzy); a shared claimant reference adds +0.15. | Conservative — avoids false dupes on template-similar notes while catching true repeats. | Tune per real duplicate rates; use `--semantic` for meaning-level matching. |
| A28 | 5 | Timeline integrity uses a stored hash-chain *seal*; it detects tampering, it does not prevent edits. | Detection/audit is the achievable and useful property for SQLite. | Prevention needs an append-only store / external ledger. |
| A29 | 5 | Recovery heals gaps (unprocessed/unenriched notes) idempotently on re-run rather than resuming mid-note. | Each step is already idempotent, so re-completing is safe and simple. | Long per-note work needs finer checkpointing. |
| A30 | 7 | RAG answers only from retrieved note excerpts and must cite claim IDs; template backend returns extractive (no-synthesis) answers. | Grounded QA that cannot fabricate; free/offline fallback. | Better recall needs more chunks or reranking. |
| A31 | 7 | Evaluation is directional vs imperfect starter labels, not certified accuracy. | The dataset is synthetic; honesty over inflated metrics. | A human-labelled gold set exists. |
| A32 | 7 | API-key auth + CORS are opt-in (off by default). | Prototype is single-reviewer; hardening is one env var away for deployment. | Any shared/exposed instance — turn them on. |
