# Insurance Claims Intake Intelligence Platform

A first-pass document-intelligence workflow that turns unstructured insurance claim
**intake notes** into consistent, reviewer-ready structured records — extracting key
fields, flagging missing information, tagging operational metadata, recommending a
reviewer queue, and generating a concise, *grounded* handoff note.

> **Scope guardrail:** this tool supports human reviewers. It does **not** approve,
> reject, price, or assess liability on claims, and it never invents missing details.

This repository is being built against a frozen **31-step roadmap**. It is delivered
phase by phase; each phase is independently runnable.

---

## Current status

| Phase | Steps | State |
|-------|-------|-------|
| **1 — Foundation** | 1–5 | ✅ complete & runnable |
| **2 — Document Ingestion** | 6–10 | ✅ **complete & runnable** |
| **3 — Deterministic Processing** | 11–18 | ✅ complete & runnable |
| **4 — AI Layer** | 19–22 | ✅ complete & runnable |
| **5 — Quality Control & Workflow** | 23–26 | ✅ complete & runnable |
| **6 — Application Layer** | 27–28 | ✅ complete & runnable |
| **7 — Enterprise Features** | 29–30 | ✅ **complete & runnable** |
| 8 — AI Transparency | 31 | ⏳ next |

What Phase 1 delivered: the project scaffold, a full SQLite schema, canonical reference
taxonomies, and the 85-record synthetic dataset loaded with idempotent ingestion.

What Phase 2 adds: a multi-format intake engine (txt, csv, jsonl, pdf, docx, images,
email) with magic-byte type detection, a pluggable parser framework, an OCR engine for
images and scanned PDFs, a text-normalization engine, and two-level (file + content)
idempotency — plus a sample-attachment generator so parsing and OCR are tested against
real files.

---

## Quick start

```bash
# 1. (optional) create a virtual environment
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate

# 2. install dependencies (Phase 1 set)
pip install -r requirements.txt
#   or install the package itself:  pip install -e .

# 3. build everything: init DB + reference data + dataset  (one command)
python scripts/setup_all.py

# 4. run the tests
python -m pytest -q
```

Prefer to run the steps individually?

```bash
python scripts/init_db.py --reset     # Step 3: create the database
python scripts/load_reference.py      # Step 4: load categories/queues/doc types
python scripts/load_dataset.py        # Step 5: load the 85 synthetic notes
```

### Phase 2 — multi-format ingestion

```bash
# generate synthetic PDF/DOCX/image/email fixtures (needs system tesseract + poppler)
python scripts/make_sample_attachments.py

# ingest a folder (or a single file) of any supported format
python scripts/ingest.py data/raw/sample_attachments
```

Supported formats: `.txt .csv .jsonl .json .pdf .docx .png .jpg .eml`. Scanned PDFs and
images are OCR'd automatically. Re-running is safe — duplicate content is detected and
skipped, and unreadable/empty files are quarantined with a reason, never dropped
silently. OCR needs the system packages `tesseract-ocr` and `poppler-utils`.

### Phase 3 — deterministic processing

```bash
# extract fields, classify, detect docs/missing/discrepancies, route to a queue
python scripts/process.py            # process all 85 notes
python scripts/process.py --limit 5  # quick check on the first 5
```

Outputs are written to `data/outputs/processed_notes.json` and `.csv`. Everything here
is deterministic (regex/rules), fully auditable via the `extracted_fields`,
`document_mentions`, `missing_flags`, and `discrepancies` tables — no AI involved yet.

### Phase 4 — AI layer (narrative, retrieval, grounding, confidence)

Runs **offline by default** (template backend, no key). To use Gemini, set
`CLAIMS_AI_BACKEND=gemini` and `CLAIMS_GEMINI_API_KEY` in `.env` (and
`pip install google-genai`).

```bash
python scripts/enrich.py                       # add summary, handoff, grounding, confidence
python scripts/search.py "water seepage kitchen"   # semantic search (builds index if empty)
```

**Embeddings** default to a free offline *lexical* matcher. For real *semantic* search,
set `CLAIMS_EMBED_BACKEND=minilm` (needs `pip install sentence-transformers`; downloads
the ~90 MB all-MiniLM-L6-v2 model once, then runs offline). After switching embedders,
rebuild the index: `python scripts/search.py --build`.

### Phase 5 — quality control & resilience

```bash
python scripts/qc.py duplicates            # find near-duplicate notes (fuzzy; --semantic for MiniLM)
python scripts/qc.py seal                  # seal every note's timeline (tamper-evidence)
python scripts/qc.py verify                # verify no sealed timeline was altered
python scripts/qc.py timeline CI-2026-0002 # show a note's history + related notes
python scripts/qc.py quarantine            # list open quarantine items
python scripts/qc.py recover               # process/enrich any gaps (self-healing, idempotent)
```

### Phase 6 — application layer (API + reviewer portal)

```bash
# the reviewer portal (a real UI over the data — no need to run the API separately)
streamlit run src/claims_intake/portal/app.py

# the REST API (for integrations / batch), with interactive docs at /docs
python scripts/run_api.py            # -> http://127.0.0.1:8000  (Swagger UI at /docs)
```

Single-reviewer mode, no login (see `docs/adr/0002-...`). Auth and Postgres are
structured-in via the `api/security.py` seam and the `api/service.py` data layer, so
they can be added later without a rewrite. Reviewer actions are workflow-only — the app
never approves, rejects, or prices a claim.

Enrichment fills the narrative + confidence columns of `processed_notes` and refreshes
`data/outputs/`. The narrative is generated but **grounded** — every statement is checked
against the source note, and confidence + manual-review are scored from transparent rules.

Configuration is via environment variables or a `.env` file (copy `.env.example`).
Nothing in Phase 1 needs a network connection or an API key.

---

## Project layout

```
claims_intake_platform/
├── README.md
├── pyproject.toml / requirements.txt / .env.example
├── docs/
│   ├── 00_blueprint.md          # Step 1 — architecture that anchors all 31 steps
│   ├── data_dictionary.md       # Step 4 — input/output field contract
│   ├── assumptions_log.md       # running assumptions
│   ├── limitations.md           # scope & current limitations
│   └── adr/                     # architecture decision records
├── scripts/
│   ├── init_db.py               # Step 3
│   ├── load_reference.py        # Step 4
│   ├── load_dataset.py          # Step 5
│   ├── setup_all.py             # runs 3→4→5
│   ├── make_sample_attachments.py  # Phase 2: build PDF/DOCX/image/email fixtures
│   └── ingest.py                # Phase 2: ingest a file or folder
├── src/claims_intake/
│   ├── config.py                # pydantic-settings config
│   ├── common/                  # logging + text/hash helpers
│   ├── db/                      # schema.sql + connection/init + migrations
│   ├── reference/               # canonical taxonomies + dataset loader
│   ├── ingestion/               # Phase 2: intake, parsers, OCR, normalization
│   │   ├── filetypes.py         # Step 6 — magic-byte type detection
│   │   ├── parsers/             # Step 7 — one parser per format + registry
│   │   ├── ocr.py               # Step 8 — Tesseract wrapper
│   │   ├── normalize.py         # Step 9 — text normalization engine
│   │   └── intake.py            # Steps 6+10 — orchestrator + idempotency
│   └── processing/              # Phase 3: deterministic brain (Steps 11-18)
│       ├── extraction.py        # Step 11 — field extraction (+ provenance)
│       ├── validation.py        # Step 12 — field validation
│       ├── classification.py    # Step 13 — category classification
│       ├── documents.py         # Step 14 — supporting-doc detection
│       ├── missing.py           # Step 15 — missing-info detection
│       ├── rules.py             # Step 16 — discrepancy detection
│       ├── routing.py           # Step 17 — reviewer-queue routing
│       ├── urgency.py           # Step 18 — urgency detection
│       ├── models.py            # Pydantic output contract
│       └── pipeline.py          # orchestrator + persistence + export
│   └── ai/                      # Phase 4: AI layer (Steps 19-22)
│       ├── backends.py          # template / gemini / ollama LLM backends
│       ├── narrative.py         # Step 19 — narrative generation agent
│       ├── embeddings.py        # Step 20 — local + gemini embedders
│       ├── retrieval.py         # Step 20 — chunking + semantic search
│       ├── grounding.py         # Step 21 — grounding verification
│       ├── confidence.py        # Step 22 — confidence + manual-review
│       └── pipeline.py          # enrich processed notes
│   └── qc/                      # Phase 5: quality control & workflow (Steps 23-26)
│       ├── duplicates.py        # Step 23 — near-duplicate detection
│       ├── timeline.py          # Step 24 — tamper-evident timeline + relationships
│       ├── quarantine.py        # Step 25 — quarantine management
│       └── recovery.py          # Step 26 — retry & recovery (self-healing)
│   ├── api/                     # Phase 6: FastAPI backend (Step 27)
│   │   ├── app.py               # routes
│   │   ├── service.py           # service layer (the DB seam for Postgres later)
│   │   ├── security.py          # auth seam (single-reviewer today)
│   │   └── schemas.py           # request/response contracts
│   ├── portal/                  # Phase 6: Streamlit reviewer portal (Step 28)
│   │   └── app.py               #   + RAG assistant page & richer dashboards (Step 29)
│   ├── ai/rag.py                # Phase 7: RAG assistant (Step 29)
│   └── eval/                    # Phase 7: evaluation suite (Step 30)
├── Dockerfile / docker-compose.yml   # Phase 7: deployment (Step 30)
├── data/
│   ├── raw/dataset_pack/        # the synthetic dataset pack
│   ├── raw/sample_attachments/  # generated PDF/DOCX/image/email fixtures
│   └── db/claims_intake.db      # created by setup
└── tests/
    ├── test_foundation.py
    └── test_ingestion.py
```

## Design in one paragraph

The pipeline is **deterministic-first**: every fact (references, dates, amounts,
documents, category keywords, routing, urgency) is produced by auditable rule code,
while the LLM is confined to a short, *grounded* narrative that falls back to a
template with no network access. Extracted facts and generated text are stored in
separate columns; starter labels are kept in a separate table and used only for
evaluation. See `docs/00_blueprint.md` for the full architecture.

## Roadmap

The frozen 31-step roadmap and how each step maps to a module lives in
`docs/00_blueprint.md` (section 5). Phase 1 is done; Phase 2 (multi-format intake,
parsing, OCR, normalization, idempotency) is next.
