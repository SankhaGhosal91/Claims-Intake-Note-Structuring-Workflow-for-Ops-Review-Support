"""Retry & Recovery Framework (Step 26).

Two concerns:

* Retry — a small, reusable helper that retries a flaky callable with exponential
  backoff (the same discipline the Groq/Gemini backends use, generalised so any step
  can reuse it).
* Recovery — the pipeline is resumable. If a run crashed or a note slipped through,
  ``recover`` finds the gaps (raw notes never processed, processed notes never
  enriched) and completes them idempotently, so the system self-heals on re-run
  instead of needing a full rebuild.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, TypeVar

from claims_intake.common.logging import get_logger
from claims_intake.db import get_connection

log = get_logger(__name__)

T = TypeVar("T")


def with_retry(fn: Callable[[], T], *, retries: int = 4, base_delay: float = 1.0,
               retry_on: tuple[type[Exception], ...] = (Exception,),
               max_delay: float = 30.0) -> T:
    """Call ``fn`` with exponential backoff on failure. Re-raises after ``retries``."""
    last: Exception | None = None
    for attempt in range(retries):
        try:
            return fn()
        except retry_on as e:  # noqa: BLE001
            last = e
            if attempt == retries - 1:
                break
            wait = min(base_delay * (2 ** attempt), max_delay)
            log.warning("attempt %d/%d failed (%s); retrying in %.1fs",
                        attempt + 1, retries, e, wait)
            time.sleep(wait)
    raise RuntimeError(f"failed after {retries} attempts: {last}")


@dataclass
class RecoveryReport:
    unprocessed_found: int = 0
    processed_now: int = 0
    unenriched_found: int = 0
    enriched_now: int = 0
    failures: list[str] = field(default_factory=list)


def find_unprocessed(db_path=None) -> list[str]:
    """raw_notes that have no processed_notes row yet."""
    with get_connection(db_path) as conn:
        return [r["claim_note_id"] for r in conn.execute(
            "SELECT r.claim_note_id FROM raw_notes r "
            "LEFT JOIN processed_notes p ON p.claim_note_id = r.claim_note_id "
            "WHERE p.claim_note_id IS NULL ORDER BY r.claim_note_id")]


def find_unenriched(db_path=None) -> list[str]:
    """processed_notes that were never enriched (no confidence level set)."""
    with get_connection(db_path) as conn:
        return [r["claim_note_id"] for r in conn.execute(
            "SELECT claim_note_id FROM processed_notes "
            "WHERE confidence_level IS NULL OR confidence_level='' ORDER BY claim_note_id")]


def recover(*, process: bool = True, enrich: bool = True, db_path=None,
            backend=None) -> RecoveryReport:
    """Complete any unprocessed / unenriched notes idempotently. Self-healing."""
    from claims_intake.processing import process_note
    rep = RecoveryReport()

    if process:
        todo = find_unprocessed(db_path)
        rep.unprocessed_found = len(todo)
        for nid in todo:
            try:
                with_retry(lambda nid=nid: process_note(nid, db_path=db_path), retries=3)
                rep.processed_now += 1
            except Exception as e:  # noqa: BLE001
                rep.failures.append(f"process {nid}: {e}")

    if enrich:
        from claims_intake.ai import enrich_note, get_backend
        backend = backend or get_backend()
        todo = find_unenriched(db_path)
        rep.unenriched_found = len(todo)
        for nid in todo:
            try:
                with_retry(lambda nid=nid: enrich_note(nid, backend=backend, db_path=db_path),
                           retries=3)
                rep.enriched_now += 1
            except Exception as e:  # noqa: BLE001
                rep.failures.append(f"enrich {nid}: {e}")

    log.info("Recovery: processed %d/%d, enriched %d/%d, %d failure(s)",
             rep.processed_now, rep.unprocessed_found, rep.enriched_now,
             rep.unenriched_found, len(rep.failures))
    return rep
