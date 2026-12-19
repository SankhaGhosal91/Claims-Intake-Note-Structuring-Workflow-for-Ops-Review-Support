"""File-type detection (Step 6 — part of the multi-format intake engine).

Detection combines the filename extension with the file's *magic bytes* (the first
few bytes that identify real binary formats). Magic bytes win over the extension, so
a text file renamed to ``.pdf`` is correctly identified as text — not trusted as a PDF.
"""
from __future__ import annotations

from pathlib import Path


class FileKind:
    TXT = "txt"
    CSV = "csv"
    JSONL = "jsonl"
    JSON = "json"
    PDF = "pdf"
    DOCX = "docx"
    IMAGE = "image"
    EML = "eml"
    UNKNOWN = "unknown"


# magic-byte signatures -> kind
_SIGNATURES: list[tuple[bytes, str]] = [
    (b"%PDF", FileKind.PDF),
    (b"\x89PNG\r\n\x1a\n", FileKind.IMAGE),
    (b"\xff\xd8\xff", FileKind.IMAGE),          # JPEG
    (b"GIF87a", FileKind.IMAGE),
    (b"GIF89a", FileKind.IMAGE),
]

_TEXT_EXT = {
    ".txt": FileKind.TXT, ".csv": FileKind.CSV, ".tsv": FileKind.CSV,
    ".jsonl": FileKind.JSONL, ".ndjson": FileKind.JSONL, ".json": FileKind.JSON,
    ".eml": FileKind.EML, ".md": FileKind.TXT,
}
_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"}


def _looks_like_docx(head: bytes, path: Path) -> bool:
    # docx is a ZIP (PK..) whose extension we trust for the office-xml distinction
    return head[:2] == b"PK" and path.suffix.lower() in {".docx", ".dotx"}


def detect_file_type(path: str | Path) -> str:
    """Return a :class:`FileKind` value for the file at ``path``."""
    path = Path(path)
    try:
        with open(path, "rb") as fh:
            head = fh.read(16)
    except OSError:
        return FileKind.UNKNOWN

    # 1) trust real binary magic bytes first
    for sig, kind in _SIGNATURES:
        if head.startswith(sig):
            return kind
    if _looks_like_docx(head, path):
        return FileKind.DOCX

    # 2) fall back to extension for text-family formats
    ext = path.suffix.lower()
    if ext in _TEXT_EXT:
        return _TEXT_EXT[ext]
    if ext in _IMAGE_EXT:
        # extension says image but magic didn't match a known image -> treat as unknown
        return FileKind.UNKNOWN

    # 3) last resort: is it decodable as text?
    try:
        head.decode("utf-8")
        return FileKind.TXT
    except UnicodeDecodeError:
        return FileKind.UNKNOWN
