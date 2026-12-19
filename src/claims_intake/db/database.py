"""SQLite connection + initialization helpers.

Uses the Python standard library only (``sqlite3``) — no ORM, no server — so the
platform runs on any laptop with zero setup.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from claims_intake.common.logging import get_logger
from claims_intake.config import get_settings

log = get_logger(__name__)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = "1"


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row          # dict-like row access
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context-managed connection that commits on success, rolls back on error."""
    path = db_path or get_settings().db_path_abs
    conn = _connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None, *, reset: bool = False) -> Path:
    """Create the database and all tables from ``schema.sql``.

    Parameters
    ----------
    db_path : optional override for the DB location.
    reset   : if True, delete any existing DB file first (clean rebuild).
    """
    path = db_path or get_settings().db_path_abs
    if reset and path.exists():
        log.warning("Resetting existing database at %s", path)
        path.unlink()

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection(path) as conn:
        conn.executescript(schema_sql)
        conn.execute(
            "INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('schema_version', ?)",
            (SCHEMA_VERSION,),
        )
    # apply additive migrations (imported lazily to avoid a circular import)
    from claims_intake.db.migrations import migrate
    migrate(path)
    log.info("Initialized database at %s (schema v%s + migrations)", path, SCHEMA_VERSION)
    return path


def table_counts(db_path: Path | None = None) -> dict[str, int]:
    """Return row counts for every user table — handy for smoke tests."""
    with get_connection(db_path) as conn:
        tables = [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {t: conn.execute(f"SELECT COUNT(*) AS c FROM {t}").fetchone()["c"] for t in tables}
