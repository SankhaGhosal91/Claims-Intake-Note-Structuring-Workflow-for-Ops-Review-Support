"""Deterministic processing pipeline (orchestrates Steps 11-18).

For each raw note: extract -> validate -> classify -> detect documents ->
detect missing -> detect discrepancies -> detect urgency -> route. The assembled
result is validated by the Pydantic ``ProcessedNote`` contract and written to
``processed_notes`` plus the provenance child tables. Narrative and confidence are
left empty on purpose — they belong to the AI layer (Steps 19-22).
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from claims_intake.common.logging import get_logger
from claims_intake.common.text import normalize_text  # noqa: F401  (kept for parity)
from claims_intake.db import get_connection
from claims_intake.ingestion.normalize import normalize_document
from claims_intake.processing import (
    classification, documents, extraction, missing, routing, rules, urgency, validation,
)
from claims_intake.processing.models import ProcessedNote

log = get_logger(__name__)


def _note_text(row) -> str:
    """Prefer the stored normalized text; else normalize the raw text on the fly."""
    if row["normalized_text"]:
        return row["normalized_text"]
    return normalize_document(row["intake_note_text"]).normalized


def process_note(claim_note_id: str, *, run_id: str | None = None, db_path=None) -> ProcessedNote:
    """Run the full deterministic pipeline for one note and persist the result."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT claim_note_id, source_channel, received_date, intake_note_text,"
            " normalized_text FROM raw_notes WHERE claim_note_id=?", (claim_note_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"note not found: {claim_note_id}")
        text = _note_text(row)

        # --- Steps 11-18 (pure functions, no side effects) ---
        fields = extraction.extract_fields(text, source_channel=row["source_channel"],
                                           received_date=row["received_date"])
        disc = validation.validate_fields(fields)
        category = classification.classify(text)
        mentions = documents.detect_documents(text)
        missing_flags = missing.detect_missing(fields, mentions, category.category_code)
        disc += rules.detect_discrepancies(text, fields, category, mentions)
        # de-duplicate discrepancies by (rule_code, detail)
        seen, disc_unique = set(), []
        for d in disc:
            key = (d.rule_code, d.detail)
            if key not in seen:
                seen.add(key)
                disc_unique.append(d)
        urg = urgency.detect_urgency(text)
        queue, manual, reason = routing.route(category, disc_unique, missing_flags)

        result = ProcessedNote(
            claim_note_id=claim_note_id,
            detected_claim_category=category.category_label,
            extracted_key_fields={f.name: f.display_value() for f in fields},
            supporting_document_mentions=mentions,
            missing_information_flags=missing_flags,
            discrepancies=disc_unique,
            urgency_indicator=urg,
            recommended_reviewer_queue=queue,
            manual_review_required="Yes" if manual else "No",
        )

        _persist(conn, result, fields, run_id, reason)
    return result


def _persist(conn, result: ProcessedNote, fields, run_id, reason) -> None:
    note_id = result.claim_note_id
    # replace any prior deterministic output for this note (keep latest)
    for tbl in ("extracted_fields", "document_mentions", "missing_flags",
                "discrepancies", "processed_notes"):
        conn.execute(f"DELETE FROM {tbl} WHERE claim_note_id=?", (note_id,))

    conn.execute(
        "INSERT INTO processed_notes(claim_note_id, run_id, detected_claim_category,"
        " extracted_key_fields, supporting_document_mentions, missing_information_flags,"
        " urgency_indicator, recommended_reviewer_queue, manual_review_required)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (note_id, run_id, result.detected_claim_category,
         json.dumps(result.extracted_key_fields),
         json.dumps([m.model_dump() for m in result.supporting_document_mentions]),
         json.dumps(result.missing_information_flags),
         result.urgency_indicator, result.recommended_reviewer_queue,
         result.manual_review_required),
    )
    conn.executemany(
        "INSERT INTO extracted_fields(claim_note_id, run_id, field_name, field_value,"
        " status, source_span, extractor) VALUES (?,?,?,?,?,?,?)",
        [(note_id, run_id, f.name, f.value, f.status, f.source_span, f.extractor)
         for f in fields],
    )
    conn.executemany(
        "INSERT INTO document_mentions(claim_note_id, run_id, doc_code, surface_text, available)"
        " VALUES (?,?,?,?,?)",
        [(note_id, run_id, m.doc_code, m.surface_text,
          None if m.available is None else int(m.available))
         for m in result.supporting_document_mentions],
    )
    conn.executemany(
        "INSERT INTO missing_flags(claim_note_id, run_id, flag, detected_by) VALUES (?,?,?,?)",
        [(note_id, run_id, flag, "step15") for flag in result.missing_information_flags],
    )
    conn.executemany(
        "INSERT INTO discrepancies(claim_note_id, run_id, rule_code, severity, detail)"
        " VALUES (?,?,?,?,?)",
        [(note_id, run_id, d.rule_code, d.severity, d.detail) for d in result.discrepancies],
    )
    conn.execute("INSERT INTO note_timeline(claim_note_id, event_type, detail) "
                 "VALUES (?, 'processed', ?)", (note_id, f"queue={result.recommended_reviewer_queue}"))
    conn.execute(
        "INSERT INTO audit_log(run_id, claim_note_id, stage, level, message, payload) "
        "VALUES (?,?,?,?,?,?)",
        (run_id, note_id, "processing", "info", "deterministic processing complete",
         json.dumps({"category": result.detected_claim_category,
                     "queue": result.recommended_reviewer_queue,
                     "manual_review": result.manual_review_required,
                     "route_reason": reason,
                     "discrepancies": [d.rule_code for d in result.discrepancies]})),
    )


def process_all(*, run_id: str | None = None, db_path=None, limit: int | None = None) -> list[ProcessedNote]:
    """Process every raw note. Creates a processing run for traceability."""
    own_run = run_id is None
    if own_run:
        run_id = str(uuid.uuid4())
        with get_connection(db_path) as conn:
            conn.execute("INSERT INTO processing_runs(run_id, pipeline_version) VALUES (?,?)",
                         (run_id, "phase3-deterministic"))

    with get_connection(db_path) as conn:
        ids = [r["claim_note_id"] for r in conn.execute(
            "SELECT claim_note_id FROM raw_notes ORDER BY claim_note_id"
            + (f" LIMIT {int(limit)}" if limit else ""))]

    results = [process_note(nid, run_id=run_id, db_path=db_path) for nid in ids]

    if own_run:
        with get_connection(db_path) as conn:
            conn.execute("UPDATE processing_runs SET finished_at=datetime('now'), status='ok' "
                         "WHERE run_id=?", (run_id,))
    log.info("Processed %d notes (run %s)", len(results), run_id[:8] if run_id else "-")
    return results


def export_processed(out_dir: Path, db_path=None) -> dict[str, Path]:
    """Write all processed notes to JSON and CSV for reviewers (Step deliverable)."""
    import csv

    out_dir.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path) as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT claim_note_id, detected_claim_category, extracted_key_fields,"
            " supporting_document_mentions, missing_information_flags, urgency_indicator,"
            " recommended_reviewer_queue, confidence_level, manual_review_required,"
            " short_incident_summary, reviewer_handoff_note, source_grounding_note"
            " FROM processed_notes ORDER BY claim_note_id")]

    json_path = out_dir / "processed_notes.json"
    json_path.write_text(json.dumps(rows, indent=2), encoding="utf-8")

    csv_path = out_dir / "processed_notes.csv"
    if rows:
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    return {"json": json_path, "csv": csv_path}
