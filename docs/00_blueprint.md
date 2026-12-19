# Blueprint — Insurance Claims Intake Intelligence Platform

> **Step 1 of the 31-step roadmap.** This document is the architectural anchor for the
> whole build. Every later step slots into the module map and data contracts defined here.

---

## 1. Problem & purpose

Claims operations receives intake notes in inconsistent formats (call-center summaries,
copied emails, WhatsApp forwards, web-form dumps, branch uploads). Today a human reviewer
reads every note before deciding whether it is ready for review, needs more information, or
needs a closer look. That first-pass structuring work is repetitive and slow.

This platform performs the **first-pass structuring only**. It converts an unstructured
intake note into a consistent, reviewer-ready structured record: extracted fields, missing
information flags, operational tags, a recommended queue, a confidence level, a manual-review
flag, and a concise handoff note.

## 2. Hard scope guardrails (non-negotiable)

The system **must not**:

- make claim decisions, assess liability, approve payouts, or reject claims;
- interpret detailed policy terms;
- invent details that are not present in the note (missing ⇒ flagged as missing, never guessed);
- present generated text as if it were an extracted fact.

These guardrails are enforced structurally, not just by convention:

- **Extracted facts** and **generated summaries** live in separate fields and separate code
  paths. Extraction is deterministic (regex/rules). Narrative is AI/template and is always
  labelled and grounded.
- A **grounding verification** step (Step 21) checks that every generated sentence is
  supported by the source note before it is shown to a reviewer.
- **Starter labels** from the dataset are treated as *hints for evaluation only*, never as
  ground truth the system trusts blindly. They are stored in a separate table.

## 3. Design principles

1. **Deterministic-first.** Anything that can be done with rules (IDs, dates, amounts,
   document mentions, category keywords, queue routing) is done deterministically and is
   fully auditable. The LLM is used only for the concise human-readable narrative and for
   ambiguity phrasing — and even then, output is grounded and can fall back to templates.
2. **Runs on a laptop, no mandatory cloud.** SQLite for storage; local/template summarisation
   works with **no API key**. Optional OpenAI / Ollama / local small-model backends are
   pluggable behind one interface.
3. **Idempotent & reproducible.** Content-hashing means re-ingesting the same note does not
   create duplicates. Every processing run is versioned and logged.
4. **Everything is explainable.** Each output field carries provenance (which rule / which
   source span produced it). This feeds the Step 31 observability lab.
5. **Fail safe, not silent.** Low confidence, contradictions, or parse failures route to
   manual review / quarantine rather than producing a confident-but-wrong result.

## 4. High-level data flow

```
raw note (txt / csv / jsonl / attachment)
      │
      ▼
[6] intake  →  [7] parse  →  [8] OCR  →  [9] normalize  →  [10] hash/idempotency
      │                                                              │
      ▼                                                              ▼
                        raw_notes  (immutable, deduped)
      │
      ▼
[11] deterministic extraction ─┐
[12] validation                │
[13] category classification   │  ── all deterministic, provenance-tagged
[14] supporting-doc detection  │
[15] missing-info detection    │
[16] business-rule/discrepancy │
[17] queue routing             │
[18] urgency detection        ─┘
      │
      ▼
[19] narrative generation (AI/template)
[20] retrieval (chunks + embeddings)  ──┐  optional AI layer,
[21] grounding verification            │  always grounded & fallible-safe
[22] confidence + manual-review gate  ──┘
      │
      ▼
[23] duplicate detection
[24] timeline / immutable relationships
[25] quarantine (on failure)     ── quality-control & workflow
[26] retry / recovery
      │
      ▼
       processed_notes  (the reviewer-ready structured output)
      │
      ├──▶ [27] FastAPI backend + batch APIs
      ├──▶ [28] Streamlit reviewer portal
      ├──▶ [29] semantic search / RAG assistant / dashboards
      ├──▶ [30] evaluation suite / security / deployment
      └──▶ [31] observability & explainability lab
```

## 5. Module map (how the 31 steps become code)

| Phase | Steps | Package location | Status |
|-------|-------|------------------|--------|
| 1 Foundation | 1–5 | `docs/`, `config`, `db/`, `reference/`, `scripts/` | **built** |
| 2 Ingestion | 6–10 | `claims_intake/ingestion/` | **built** |
| 3 Deterministic | 11–18 | `claims_intake/processing/` | **built** |
| 4 AI layer | 19–22 | `claims_intake/ai/` | **built** |
| 5 QC & workflow | 23–26 | `claims_intake/qc/` | **built** |
| 6 App layer | 27–28 | `claims_intake/api/`, `claims_intake/portal/` | **built** |
| 7 Enterprise | 29–30 | `claims_intake/ai/rag.py`, `claims_intake/eval/` | **built** |
| 8 Transparency | 31 | `claims_intake/observability/` | planned |

## 6. Output contract (the target schema)

The reviewer-ready record (see `schema/expected_output_schema.json` in the dataset pack and
`src/claims_intake/common/schema.py` once built) always separates:

- `extracted_key_fields` — deterministic facts, each `value | "missing" | "invalid"`;
- `short_incident_summary` / `reviewer_handoff_note` — generated, grounded text;
- `source_grounding_note` — an explicit statement of what came from the note vs. what was
  generated.

## 7. Technology choices

| Concern | Choice | Why |
|---------|--------|-----|
| Language | Python 3.11+ | ubiquitous, laptop-friendly |
| Storage | SQLite (stdlib `sqlite3`) | zero-config, single file, no server |
| Validation | Pydantic v2 | typed output contracts, schema validation |
| Config | pydantic-settings + `.env` | 12-factor style, no secrets in code |
| Deterministic extraction | regex + rules | auditable, cheap, no model needed |
| Summaries | template first; OpenAI/Ollama optional | cost-conscious, offline-capable |
| Embeddings (Step 20) | local sentence-transformers, optional | no external calls required |
| API | FastAPI | async, typed, batch endpoints |
| Reviewer UI | Streamlit | fast to build, ops-friendly |

## 8. Non-goals for the first-pass system

Underwriting, fraud scoring, payout calculation, policy-terms interpretation, and any
customer-facing automation are explicitly out of scope. The deliverable supports a human
reviewer; it does not replace one.
