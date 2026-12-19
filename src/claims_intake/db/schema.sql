-- ============================================================================
-- Insurance Claims Intake Intelligence Platform — SQLite schema (v1)
-- Step 3 of the roadmap. Designed ONCE to carry all 31 steps so it stays stable.
--
-- Populated in Phase 1 : schema_meta, reference_*, raw_notes, starter_labels
-- Created but filled later: everything else (the owning step is noted per table).
--
-- Conventions
--   * claim_note_id (e.g. CI-2026-0001) is the natural business key.
--   * Every fact table carries provenance where a value is *derived* by the system.
--   * "Extracted facts" and "generated text" are never mixed in one column.
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ── schema versioning ──────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS schema_meta (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL
);

-- ===========================================================================
-- REFERENCE DATA (Step 4)  — canonical, system-owned taxonomies
-- ===========================================================================

CREATE TABLE IF NOT EXISTS reference_categories (
    category_code   TEXT PRIMARY KEY,       -- e.g. MOTOR_ACCIDENT
    category_label  TEXT NOT NULL,          -- e.g. "Motor Accident"
    description     TEXT,
    keywords        TEXT                    -- JSON array of match keywords (Step 13)
);

CREATE TABLE IF NOT EXISTS reference_queues (
    queue_label             TEXT PRIMARY KEY,   -- e.g. "Motor Claims Intake"
    reviewer_use            TEXT,
    typical_missing_details TEXT,               -- JSON array
    is_manual_clarification INTEGER NOT NULL DEFAULT 0
);

-- category -> queue routing (Step 17). Many categories may map to one queue.
CREATE TABLE IF NOT EXISTS reference_category_queue (
    category_code   TEXT NOT NULL REFERENCES reference_categories(category_code),
    queue_label     TEXT NOT NULL REFERENCES reference_queues(queue_label),
    PRIMARY KEY (category_code, queue_label)
);

-- supporting-document taxonomy (Step 14)
CREATE TABLE IF NOT EXISTS reference_document_types (
    doc_code        TEXT PRIMARY KEY,       -- e.g. DAMAGE_PHOTOS
    doc_label       TEXT NOT NULL,          -- e.g. "damage photos"
    synonyms        TEXT,                   -- JSON array of surface forms
    relevant_categories TEXT                -- JSON array of category_code
);

-- urgency cue phrases (Step 18)
CREATE TABLE IF NOT EXISTS reference_urgency_cues (
    cue_phrase      TEXT PRIMARY KEY,       -- e.g. "urgent", "call back requested"
    urgency_level   TEXT NOT NULL           -- Low | Normal | Urgent
);

-- ===========================================================================
-- RAW INTAKE (Steps 6-10)  — immutable, deduplicated source of truth
-- ===========================================================================

CREATE TABLE IF NOT EXISTS raw_notes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT UNIQUE NOT NULL,           -- business key
    source_channel  TEXT,                           -- Email / Call Center / ...
    received_date   TEXT,                           -- ISO yyyy-mm-dd
    intake_note_text TEXT NOT NULL,                 -- raw unstructured payload
    content_hash    TEXT NOT NULL,                  -- sha256 of normalized text (Step 10)
    source_file     TEXT,                           -- provenance: origin file/path
    ingested_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_raw_notes_hash ON raw_notes(content_hash);

-- ===========================================================================
-- STARTER LABELS (Step 5)  — dataset hints, EVALUATION ONLY, never trusted as truth
-- Kept in a separate table so they can never leak into system-generated output.
-- ===========================================================================

CREATE TABLE IF NOT EXISTS starter_labels (
    claim_note_id            TEXT PRIMARY KEY REFERENCES raw_notes(claim_note_id),
    starter_claim_category   TEXT,
    starter_urgency          TEXT,
    current_review_stage     TEXT,
    supporting_docs_mentioned TEXT,
    missing_detail_hint      TEXT,
    recommended_queue        TEXT,
    starter_confidence       TEXT,
    expected_manual_review   TEXT,
    notes_for_evaluation     TEXT
);

-- ===========================================================================
-- PROCESSING RUNS (Steps 26 / 31)  — every batch/run is versioned & auditable
-- ===========================================================================

CREATE TABLE IF NOT EXISTS processing_runs (
    run_id          TEXT PRIMARY KEY,               -- uuid
    started_at      TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at     TEXT,
    status          TEXT NOT NULL DEFAULT 'running', -- running | ok | failed
    pipeline_version TEXT,
    notes           TEXT
);

-- ===========================================================================
-- STRUCTURED OUTPUT (Steps 11-22)  — the reviewer-ready record
-- One row per (note, run). Extracted facts stored as JSON; generated text in
-- dedicated *generated* columns so the two never mix.
-- ===========================================================================

CREATE TABLE IF NOT EXISTS processed_notes (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id           TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    run_id                  TEXT REFERENCES processing_runs(run_id),

    -- deterministic (Steps 11-18)
    detected_claim_category TEXT,                   -- Step 13
    extracted_key_fields    TEXT,                   -- JSON, Step 11 (each value|missing|invalid)
    supporting_document_mentions TEXT,              -- JSON array, Step 14
    missing_information_flags TEXT,                 -- JSON array, Step 15
    urgency_indicator       TEXT,                   -- Step 18
    recommended_reviewer_queue TEXT,                -- Step 17

    -- generated + gated (Steps 19-22) — clearly labelled as generated
    short_incident_summary  TEXT,                   -- Step 19 (generated)
    reviewer_handoff_note   TEXT,                   -- Step 19 (generated)
    source_grounding_note   TEXT,                   -- Step 21 (what's fact vs generated)
    confidence_level        TEXT,                   -- Step 22 (High|Medium|Low)
    manual_review_required  TEXT,                   -- Step 22 (Yes|No)

    created_at              TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_processed_note_id ON processed_notes(claim_note_id);
CREATE INDEX IF NOT EXISTS idx_processed_run ON processed_notes(run_id);

-- normalized extracted fields with provenance (Step 11) — optional detail table
CREATE TABLE IF NOT EXISTS extracted_fields (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    run_id          TEXT REFERENCES processing_runs(run_id),
    field_name      TEXT NOT NULL,          -- policy_reference | incident_date | ...
    field_value     TEXT,                   -- value | 'missing' | 'invalid'
    status          TEXT NOT NULL,          -- present | missing | invalid
    source_span     TEXT,                   -- provenance: substring that produced it
    extractor       TEXT                    -- provenance: rule/regex name
);
CREATE INDEX IF NOT EXISTS idx_extracted_note ON extracted_fields(claim_note_id);

-- detected supporting documents (Step 14)
CREATE TABLE IF NOT EXISTS document_mentions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    run_id          TEXT REFERENCES processing_runs(run_id),
    doc_code        TEXT,                   -- may be null if unmapped
    surface_text    TEXT NOT NULL,          -- as written in the note
    available       INTEGER,                -- 1 available / 0 mentioned-but-missing / null unknown
    source_span     TEXT
);

-- missing-information flags (Step 15)
CREATE TABLE IF NOT EXISTS missing_flags (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    run_id          TEXT REFERENCES processing_runs(run_id),
    flag            TEXT NOT NULL,          -- e.g. "incident_date missing"
    detected_by     TEXT                    -- rule name (provenance)
);

-- business-rule findings / discrepancies (Step 16)
CREATE TABLE IF NOT EXISTS discrepancies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    run_id          TEXT REFERENCES processing_runs(run_id),
    rule_code       TEXT NOT NULL,          -- e.g. AMOUNT_MISMATCH, INVALID_DATE
    severity        TEXT,                   -- info | warn | block
    detail          TEXT
);

-- ===========================================================================
-- QUALITY CONTROL & WORKFLOW (Steps 23-26)
-- ===========================================================================

-- duplicate relationships (Step 23)
CREATE TABLE IF NOT EXISTS duplicate_links (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    duplicate_of    TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    method          TEXT,                   -- content_hash | fuzzy | semantic
    score           REAL
);

-- immutable timeline / record relationships (Step 24)
CREATE TABLE IF NOT EXISTS note_timeline (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    event_time      TEXT NOT NULL DEFAULT (datetime('now')),
    event_type      TEXT NOT NULL,          -- ingested | processed | quarantined | ...
    detail          TEXT
);

-- quarantine (Step 25)
CREATE TABLE IF NOT EXISTS quarantine (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT REFERENCES raw_notes(claim_note_id),
    run_id          TEXT REFERENCES processing_runs(run_id),
    reason_code     TEXT NOT NULL,
    detail          TEXT,
    resolved        INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ===========================================================================
-- AI RETRIEVAL (Step 20)  — chunks + embeddings for semantic search / RAG
-- ===========================================================================

CREATE TABLE IF NOT EXISTS note_chunks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_note_id   TEXT NOT NULL REFERENCES raw_notes(claim_note_id),
    chunk_index     INTEGER NOT NULL,
    chunk_text      TEXT NOT NULL,
    embedding       BLOB                    -- float32 vector, filled in Step 20
);
CREATE INDEX IF NOT EXISTS idx_chunk_note ON note_chunks(claim_note_id);

-- ===========================================================================
-- OBSERVABILITY (Step 31)  — structured event/audit log for explainability
-- ===========================================================================

CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              TEXT NOT NULL DEFAULT (datetime('now')),
    run_id          TEXT,
    claim_note_id   TEXT,
    stage           TEXT,                   -- ingestion | extraction | narrative | ...
    level           TEXT,                   -- info | warn | error
    message         TEXT,
    payload         TEXT                    -- JSON: inputs/outputs/decisions
);
CREATE INDEX IF NOT EXISTS idx_audit_note ON audit_log(claim_note_id);
CREATE INDEX IF NOT EXISTS idx_audit_run ON audit_log(run_id);
