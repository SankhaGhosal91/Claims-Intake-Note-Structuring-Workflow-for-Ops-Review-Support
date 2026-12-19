"""Phase 2 — multi-format document ingestion (Steps 6-10)."""
from claims_intake.ingestion.filetypes import FileKind, detect_file_type
from claims_intake.ingestion.intake import (
    IngestionResult, ingest_file, ingest_path, start_run, finish_run,
)
from claims_intake.ingestion.normalize import NormalizedText, normalize_document
from claims_intake.ingestion import parsers  # noqa: F401 — registers parsers on import

__all__ = [
    "FileKind", "detect_file_type", "IngestionResult", "ingest_file", "ingest_path",
    "start_run", "finish_run", "NormalizedText", "normalize_document",
]
