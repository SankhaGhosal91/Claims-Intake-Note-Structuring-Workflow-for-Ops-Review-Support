"""Generate synthetic claim-attachment fixtures for Phase 2 testing.

The pack ships only text/CSV. To honestly test parsing, OCR, and normalization we
need real files in other formats. This script builds them deterministically from a
few real note texts, so every fixture is reproducible and inspectable — nothing is a
magic binary.

Produces, under data/raw/sample_attachments/:
  pdf/         text-based PDFs            -> tests PDF text extraction
  docx/        Word documents            -> tests DOCX extraction
  images/      PNG/JPG with baked-in text-> tests OCR
  scanned_pdf/ image-only PDF            -> tests OCR-on-PDF path
  eml/         raw email file            -> tests .eml parsing
  bad/         empty + mislabeled files  -> tests type detection & quarantine

Note: the rupee sign (Rs) is used instead of the currency glyph because the PDF
built-in fonts cannot render it; this also gives the normalizer something to tidy.
Run:  python scripts/make_sample_attachments.py
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import docx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "sample_attachments"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# --- source note texts (rupee glyph replaced with 'Rs ' for font safety) ---
NOTE_0001 = """Source Call Center. claim note has mixed info.
Ref: CLMNT-2679; policy maybe POL-9935.
checked baggage not received at arrival; happened at location n/a on 19 Mar.
Attached/mentioned: no attachments found. Still pending: expense receipts incomplete. Amt: around Rs 22k.
Reviewer comment requested: email follow-up preferred.
System category not trusted; please re-check manually."""

NOTE_0003 = """Web intake form #CI-2026-0003: category selected by user may be inaccurate.
Incident details entered: office printer damaged during internal move.
Location field: Pune; loss date: 2026-05-09; policy holder ref: POL-4432.
Attachments field: no attachments found. Missing/issue observed: repair quote not attached. around Rs 22k.
System category not trusted; please re-check manually."""

NOTE_0012 = """CALL LOG / Email: CLMNT-3546 says parked car found with scratch and dent on left door.
Pol. ref POL-5462. Loss date 20-Apr-2026.
Loc: Delhi NCR. Docs mentnd: repair estimate, vehicle photos, police intimation.
Ops note: garage estimate not attached. no call back needed. Est amt: approx Rs 1.2L."""

HOSPITAL_BILL = """CITYCARE HOSPITAL - FINAL BILL
Claimant Ref: CLMNT-4681
Policy: POL-7788      Admission: 2026-04-02   Discharge: 2026-04-05
------------------------------------------
Room charges              Rs 12,000
Diagnostics               Rs  4,500
Pharmacy                  Rs  3,200
Consultation              Rs  2,000
------------------------------------------
TOTAL                     Rs 21,700
Receipt attached. Payment mode: card."""


def _font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except Exception:
        return ImageFont.load_default()


def text_to_image(text: str, path: Path, *, width=800, pad=30, size=24,
                  bg="white", rotate=0.0) -> None:
    """Render text onto an image (a stand-in for a scanned/photographed page)."""
    font = _font(size)
    lines = text.split("\n")
    line_h = size + 10
    height = pad * 2 + line_h * len(lines)
    img = Image.new("RGB", (width, height), bg)
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((pad, pad + i * line_h), line, fill="black", font=font)
    if rotate:
        img = img.rotate(rotate, expand=True, fillcolor=bg)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def make_text_pdf(text: str, path: Path, *, title="Claim Document") -> None:
    """A normal, text-based PDF (has a real text layer)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    c.setTitle(title)
    c.setFont("Helvetica", 11)
    y = height - 70
    for line in text.split("\n"):
        c.drawString(60, y, line)
        y -= 18
    c.save()


def make_scanned_pdf(text: str, path: Path) -> None:
    """An image-only PDF (NO text layer) — forces the OCR path."""
    tmp_img = path.with_suffix(".tmp.png")
    text_to_image(text, tmp_img, width=1000, size=26, rotate=0.4)
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.open(tmp_img)
    iw, ih = img.size
    c = canvas.Canvas(str(path), pagesize=(iw, ih))
    c.drawImage(str(tmp_img), 0, 0, width=iw, height=ih)
    c.save()
    tmp_img.unlink(missing_ok=True)


def make_docx(text: str, path: Path, *, heading="Claim Intake Statement") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    d = docx.Document()
    d.add_heading(heading, level=1)
    for para in text.split("\n"):
        d.add_paragraph(para)
    d.save(str(path))


def make_eml(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    eml = (
        "From: agent@claims.example.com\n"
        "To: intake@claims.example.com\n"
        "Subject: FWD: Claim registration - CLMNT-4681\n"
        "Date: Fri, 10 Apr 2026 09:14:00 +0530\n"
        "Content-Type: text/plain; charset=utf-8\n"
        "\n"
        "Please register the following claim.\n\n"
        "> tablet display flickering after bag impact.\n"
        "> I have sent incident statement and service center note.\n"
        "> One attachment is unreadable.\n\n"
        "Policy: [not visible in email]  Date: 2026-04-01  City: not stated\n"
        "-- \n"
        "Sent from the service desk\n"
    )
    path.write_text(eml, encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    # Text-based PDFs
    make_text_pdf(NOTE_0001, OUT / "pdf" / "claim_email_CI-2026-0001.pdf",
                  title="Claim CI-2026-0001")
    make_text_pdf(HOSPITAL_BILL, OUT / "pdf" / "hospital_bill_CLMNT-4681.pdf",
                  title="Hospital Bill")

    # Word documents
    make_docx(NOTE_0003, OUT / "docx" / "incident_note_CI-2026-0003.docx",
              heading="Incident Note CI-2026-0003")
    make_docx(NOTE_0012, OUT / "docx" / "motor_note_CI-2026-0012.docx",
              heading="Motor Claim Note CI-2026-0012")

    # Images (OCR targets) — slight rotation/size variety for realism
    text_to_image(NOTE_0001, OUT / "images" / "scanned_note_CI-2026-0001.png",
                  size=26, rotate=0.6)
    text_to_image(NOTE_0012, OUT / "images" / "whatsapp_note_CI-2026-0012.jpg",
                  width=700, size=22)

    # Image-only PDF (OCR-on-PDF path)
    make_scanned_pdf(HOSPITAL_BILL, OUT / "scanned_pdf" / "scanned_bill_CLMNT-4681.pdf")

    # Raw email
    make_eml(OUT / "eml" / "forwarded_claim_CLMNT-4681.eml")

    # Bad / edge files
    (OUT / "bad").mkdir(parents=True, exist_ok=True)
    (OUT / "bad" / "empty_note.txt").write_text("", encoding="utf-8")
    # a text file wearing a .pdf extension (extension lies; magic bytes tell truth)
    (OUT / "bad" / "mislabeled.pdf").write_text(
        "This is plain text, not a real PDF.\nClaimant CLMNT-0000.", encoding="utf-8")

    # Inventory
    files = sorted(p for p in OUT.rglob("*") if p.is_file())
    print(f"Generated {len(files)} sample attachments under {OUT.relative_to(ROOT)}:")
    for p in files:
        size = p.stat().st_size
        print(f"  {p.relative_to(OUT).as_posix():<44} {size:>7} bytes")


if __name__ == "__main__":
    main()
