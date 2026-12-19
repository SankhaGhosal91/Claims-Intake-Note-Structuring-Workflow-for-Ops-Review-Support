"""OCR engine (Step 8).

Wraps Tesseract (via ``pytesseract``) for images and image-only PDFs. OCR is optional
infrastructure: if Tesseract is not installed, the engine reports that clearly instead
of crashing, and the parser layer degrades gracefully (the file is quarantined with a
readable reason rather than silently losing data).
"""
from __future__ import annotations

import shutil
from functools import lru_cache
from pathlib import Path


class OcrUnavailable(RuntimeError):
    """Raised when OCR is requested but Tesseract is not available."""


@lru_cache
def ocr_available() -> bool:
    """True if both pytesseract and the tesseract binary are present."""
    if shutil.which("tesseract") is None:
        return False
    try:
        import pytesseract  # noqa: F401
    except Exception:
        return False
    return True


def ocr_image(image) -> str:
    """OCR a PIL image or an image file path -> text."""
    if not ocr_available():
        raise OcrUnavailable("Tesseract OCR is not installed on this system.")
    import pytesseract
    from PIL import Image

    if isinstance(image, (str, Path)):
        image = Image.open(image)
    return pytesseract.image_to_string(image).strip()


def ocr_pdf(path: str | Path, *, dpi: int = 200) -> str:
    """OCR every page of an image-only (scanned) PDF -> combined text."""
    if not ocr_available():
        raise OcrUnavailable("Tesseract OCR is not installed on this system.")
    from pdf2image import convert_from_path

    pages = convert_from_path(str(path), dpi=dpi)
    chunks = [ocr_image(pg) for pg in pages]
    return "\n\n".join(c for c in chunks if c).strip()
