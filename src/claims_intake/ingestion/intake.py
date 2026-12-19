"""Intake orchestrator (Step 6 end-to-end, Step 10 idempotency).

Flow per file:  detect type -> parse -> normalize -> hash -> idempotency check -> store.
Anything that can't be handled (unknown type, empty content, parser/OCR failure) is
quarantined with a readable reason rather than crashing the batch or losing the file.

Idempotency operates at two levels:
  * file level   — sha256 of the raw bytes (recorded on every ingested_files row);
  * content level— sha256 of the *normalized* text (the raw_notes dedup key). If the
    same content was seen before, no new note is created; the attempt is logged as a
    duplicate and linked to the note it matched.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from claims_intake.common.logging import get_logger
from claims_intake.common.text import content_hash
from claims_intake.db import get_connection
from claims_intake.ingestion.filetypes import FileKind, detect_file_type
from claims_intake.ingestion.normalize import normalize_document
from claims_intake.ingestion.ocr import OcrUnavailable
from claims_intake.ingestion.parsers import base as parser_base

log = get_logger(__name__)


@dataclass
class IngestionResult:
    source_path: str
    kind: str
    status: str                      # ingested | duplicate | quarantined
    claim_note_id: str | None = None
    ocr_used: bool = False
    detail: str = ""


def _file_hash(path: Path) -> tuple[str, int]:
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data)


def start_run(pipeline_version: str = "phase2", db_path=None) -> str:
    run_id = str(uuid.uuid4())
    with get_connection(db_path) as conn:
        conn.execute("INSERT INTO processing_runs(run_id, pipeline_version) VALUES (?,?)",
                     (run_id, pipeline_version))
    return run_id


def finish_run(run_id: str, status: str = "ok", db_path=None) -> None:
    with get_connection(db_path) as conn:
        conn.execute("UPDATE processing_runs SET finished_at=datetime('now'), status=? "
                     "WHERE run_id=?", (status, run_id))


def _audit(conn, run_id, note_id, stage, level, message, payload=None):
    conn.execute(
        "INSERT INTO audit_log(run_id, claim_note_id, stage, level, message, payload) "
        "VALUES (?,?,?,?,?,?)",
        (run_id, note_id, stage, level, message, json.dumps(payload) if payload else None),
    )


def _quarantine(conn, run_id, note_id, source_path, kind, fhash, size, reason, detail):
    conn.execute(
        "INSERT INTO quarantine(claim_note_id, run_id, reason_code, detail) VALUES (?,?,?,?)",
        (note_id, run_id, reason, detail),
    )
    conn.execute(
        "INSERT INTO ingested_files(run_id, source_path, file_kind, file_hash, byte_size,"
        " status, claim_note_id, detail) VALUES (?,?,?,?,?,?,?,?)",
        (run_id, source_path, kind, fhash, size, "quarantined", note_id, f"{reason}: {detail}"),
    )
    _audit(conn, run_id, note_id, "ingestion", "warn", f"quarantined: {reason}", {"detail": detail})


def ingest_file(path: str | Path, *, run_id: str | None = None, db_path=None) -> list[IngestionResult]:
    """Ingest a single file. Returns one result per record produced (usually one)."""
    path = Path(path)
    if not path.exists():
        return [IngestionResult(str(path), FileKind.UNKNOWN, "quarantined",
                                detail="file not found")]

    fhash, size = _file_hash(path)
    kind = detect_file_type(path)
    results: list[IngestionResult] = []

    with get_connection(db_path) as conn:
        # unknown or empty file -> quarantine
        if kind == FileKind.UNKNOWN:
            _quarantine(conn, run_id, None, str(path), kind, fhash, size,
                        "unsupported_type", "could not identify a supported file type")
            return [IngestionResult(str(path), kind, "quarantined", detail="unsupported type")]
        if size == 0:
            _quarantine(conn, run_id, None, str(path), kind, fhash, size,
                        "empty_file", "file is zero bytes")
            return [IngestionResult(str(path), kind, "quarantined", detail="empty file")]

        parser = parser_base.get_parser(kind)
        if parser is None:
            _quarantine(conn, run_id, None, str(path), kind, fhash, size,
                        "no_parser", f"no parser registered for {kind}")
            return [IngestionResult(str(path), kind, "quarantined", detail="no parser")]

        # parse (isolate failures per file)
        try:
            docs = parser(path)
        except OcrUnavailable as e:
            _quarantine(conn, run_id, None, str(path), kind, fhash, size, "ocr_unavailable", str(e))
            return [IngestionResult(str(path), kind, "quarantined", detail="OCR unavailable")]
        except Exception as e:  # noqa: BLE001 — any parser error is a quarantine, not a crash
            _quarantine(conn, run_id, None, str(path), kind, fhash, size, "parse_error", repr(e))
            return [IngestionResult(str(path), kind, "quarantined", detail=f"parse error: {e}")]

        for doc in docs:
            raw_text = (doc.text or "").strip()
            if not raw_text:
                _quarantine(conn, run_id, doc.external_id, str(path), kind, fhash, size,
                            "empty_content", "no text could be extracted")
                results.append(IngestionResult(str(path), kind, "quarantined",
                                               claim_note_id=doc.external_id,
                                               detail="empty content"))
                continue

            norm = normalize_document(doc.text)
            chash = content_hash(norm.normalized)

            existing = conn.execute(
                "SELECT claim_note_id FROM raw_notes WHERE content_hash=?", (chash,)
            ).fetchone()
            if existing:
                dup_of = existing["claim_note_id"]
                conn.execute(
                    "INSERT INTO ingested_files(run_id, source_path, file_kind, file_hash,"
                    " byte_size, ocr_used, char_count, status, claim_note_id, detail)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (run_id, str(path), kind, fhash, size, int(doc.ocr_used),
                     len(raw_text), "duplicate", dup_of, f"duplicate of {dup_of}"),
                )
                _audit(conn, run_id, dup_of, "ingestion", "info", "duplicate content skipped",
                       {"content_hash": chash})
                results.append(IngestionResult(str(path), kind, "duplicate",
                                               claim_note_id=dup_of, ocr_used=doc.ocr_used,
                                               detail=f"duplicate of {dup_of}"))
                continue

            # choose an id: reuse the file's own id if free, else derive from content hash
            note_id = doc.external_id
            if not note_id or conn.execute(
                "SELECT 1 FROM raw_notes WHERE claim_note_id=?", (note_id,)
            ).fetchone():
                note_id = f"ING-{chash[:10]}"

            conn.execute(
                "INSERT INTO raw_notes(claim_note_id, source_channel, received_date,"
                " intake_note_text, content_hash, source_file, source_format,"
                " normalized_text, ocr_used) VALUES (?,?,?,?,?,?,?,?,?)",
                (note_id, None, None, doc.text, chash, str(path), kind,
                 norm.normalized, int(doc.ocr_used)),
            )
            conn.execute("INSERT INTO note_timeline(claim_note_id, event_type, detail) "
                         "VALUES (?, 'ingested', ?)", (note_id, f"{kind} from {path.name}"))
            conn.execute(
                "INSERT INTO ingested_files(run_id, source_path, file_kind, file_hash,"
                " byte_size, ocr_used, char_count, status, claim_note_id, detail)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (run_id, str(path), kind, fhash, size, int(doc.ocr_used),
                 len(raw_text), "ingested", note_id,
                 "; ".join(norm.changes) if norm.changes else None),
            )
            _audit(conn, run_id, note_id, "ingestion", "info", "note ingested",
                   {"kind": kind, "ocr_used": doc.ocr_used, "normalization": norm.changes})
            results.append(IngestionResult(str(path), kind, "ingested", claim_note_id=note_id,
                                           ocr_used=doc.ocr_used))
    return results


def ingest_path(path: str | Path, *, run_id: str | None = None, db_path=None,
                recursive: bool = True) -> list[IngestionResult]:
    """Ingest a single file or every file in a directory."""
    path = Path(path)
    if path.is_file():
        return ingest_file(path, run_id=run_id, db_path=db_path)
    pattern = "**/*" if recursive else "*"
    results: list[IngestionResult] = []
    for f in sorted(path.glob(pattern)):
        if f.is_file():
            results.extend(ingest_file(f, run_id=run_id, db_path=db_path))
    return results
