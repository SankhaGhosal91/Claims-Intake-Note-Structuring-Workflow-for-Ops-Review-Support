"""Concrete parsers, one per format (Step 7), plus PDF/image OCR handling (Step 8)."""
from __future__ import annotations

import json
from email import policy
from email.parser import BytesParser
from pathlib import Path

from claims_intake.common.logging import get_logger
from claims_intake.ingestion.filetypes import FileKind
from claims_intake.ingestion.ocr import OcrUnavailable, ocr_image, ocr_pdf
from claims_intake.ingestion.parsers.base import ParsedDocument, register

log = get_logger(__name__)

# PDFs with fewer than this many extractable characters are treated as scanned -> OCR
_SCANNED_PDF_TEXT_THRESHOLD = 20


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


@register(FileKind.TXT)
def parse_txt(path: Path) -> list[ParsedDocument]:
    return [ParsedDocument(text=_read_text(path), kind=FileKind.TXT,
                           source_path=str(path))]


@register(FileKind.CSV)
def parse_csv(path: Path) -> list[ParsedDocument]:
    """Each row becomes one document. Prefers a text column if present."""
    import pandas as pd

    sep = "\t" if path.suffix.lower() == ".tsv" else ","
    df = pd.read_csv(path, sep=sep, dtype=str).fillna("")
    text_col = next((c for c in ("intake_note_text", "note_text", "text", "body")
                     if c in df.columns), None)
    id_col = next((c for c in ("claim_note_id", "id", "note_id") if c in df.columns), None)
    docs: list[ParsedDocument] = []
    for i, row in df.iterrows():
        if text_col:
            text = row[text_col]
        else:  # no obvious text column: fold the row into "key: value" lines
            text = "\n".join(f"{c}: {row[c]}" for c in df.columns if row[c])
        docs.append(ParsedDocument(text=text, kind=FileKind.CSV, source_path=str(path),
                                   order=int(i), external_id=(row[id_col] if id_col else None),
                                   meta={"row": int(i)}))
    return docs


@register(FileKind.JSONL)
def parse_jsonl(path: Path) -> list[ParsedDocument]:
    docs: list[ParsedDocument] = []
    for i, line in enumerate(_read_text(path).splitlines()):
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        text = (obj.get("intake_note_text") or obj.get("text")
                or "\n".join(f"{k}: {v}" for k, v in obj.items() if v))
        docs.append(ParsedDocument(text=text, kind=FileKind.JSONL, source_path=str(path),
                                   order=i, external_id=obj.get("claim_note_id"),
                                   meta={"line": i}))
    return docs


@register(FileKind.JSON)
def parse_json(path: Path) -> list[ParsedDocument]:
    obj = json.loads(_read_text(path))
    items = obj if isinstance(obj, list) else [obj]
    docs: list[ParsedDocument] = []
    for i, o in enumerate(items):
        if isinstance(o, dict):
            text = (o.get("intake_note_text") or o.get("text")
                    or "\n".join(f"{k}: {v}" for k, v in o.items() if v))
            ext = o.get("claim_note_id")
        else:
            text, ext = str(o), None
        docs.append(ParsedDocument(text=text, kind=FileKind.JSON, source_path=str(path),
                                   order=i, external_id=ext))
    return docs


@register(FileKind.PDF)
def parse_pdf(path: Path) -> list[ParsedDocument]:
    """Extract the text layer; if the PDF is scanned (little/no text), OCR it."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    text = "\n".join((pg.extract_text() or "") for pg in reader.pages).strip()
    ocr_used = False
    if len(text) < _SCANNED_PDF_TEXT_THRESHOLD:
        log.info("PDF %s has no usable text layer -> OCR", path.name)
        text = ocr_pdf(path)              # may raise OcrUnavailable -> handled by intake
        ocr_used = True
    return [ParsedDocument(text=text, kind=FileKind.PDF, source_path=str(path),
                           ocr_used=ocr_used, meta={"pages": len(reader.pages)})]


@register(FileKind.DOCX)
def parse_docx(path: Path) -> list[ParsedDocument]:
    import docx

    d = docx.Document(str(path))
    parts = [p.text for p in d.paragraphs]
    # include table cell text too (bills/statements often use tables)
    for table in d.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    text = "\n".join(p for p in parts if p is not None).strip()
    return [ParsedDocument(text=text, kind=FileKind.DOCX, source_path=str(path))]


@register(FileKind.IMAGE)
def parse_image(path: Path) -> list[ParsedDocument]:
    text = ocr_image(path)               # may raise OcrUnavailable -> handled by intake
    return [ParsedDocument(text=text, kind=FileKind.IMAGE, source_path=str(path),
                           ocr_used=True)]


@register(FileKind.EML)
def parse_eml(path: Path) -> list[ParsedDocument]:
    with open(path, "rb") as fh:
        msg = BytesParser(policy=policy.default).parse(fh)
    subject = msg.get("subject", "")
    body_part = msg.get_body(preferencelist=("plain", "html"))
    body = body_part.get_content() if body_part else (msg.get_content() or "")
    text = (f"Subject: {subject}\n\n{body}").strip()
    return [ParsedDocument(text=text, kind=FileKind.EML, source_path=str(path),
                           meta={"from": msg.get("from", ""), "subject": subject})]
