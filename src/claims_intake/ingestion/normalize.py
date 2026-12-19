"""Text normalization engine (Step 9).

Two different normalizers exist in this codebase, on purpose:

* ``common.text.normalize_text`` — aggressive (lowercases, collapses) and used only to
  compute an *identity* fingerprint for dedup. Its output is never shown to anyone.
* ``normalize_document`` (here) — gentle and *presentation preserving*. It fixes
  encoding, whitespace, and OCR/email artifacts to produce a clean note a reviewer (and
  the downstream extractors) can read, while keeping case, numbers, and punctuation.

It returns the original text, the cleaned text, and a list of the changes it applied,
so the transformation is transparent (feeds Step 31 explainability).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


@dataclass
class NormalizedText:
    raw: str
    normalized: str
    changes: list[str] = field(default_factory=list)


# common mojibake / smart-punctuation fixes
_REPLACEMENTS = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u00a0": " ", "\ufeff": "",
}
_QUOTE_PREFIX = re.compile(r"^\s*>+\s?", re.MULTILINE)       # email quote markers
_SIG_MARKER = re.compile(r"\n-- ?\n.*$", re.DOTALL)          # email signature block
_DEHYPHEN = re.compile(r"(\w)-\n(\w)")                       # line-break hyphenation
_MULTISPACE = re.compile(r"[ \t]+")
_MULTINEWLINE = re.compile(r"\n{3,}")


def normalize_document(text: str, *, strip_email_quoting: bool = True) -> NormalizedText:
    """Clean extracted text for downstream use; report what changed."""
    raw = text or ""
    changes: list[str] = []
    out = raw

    # 1) unicode normalization (NFKC folds compatibility forms consistently)
    nfkc = unicodedata.normalize("NFKC", out)
    if nfkc != out:
        changes.append("unicode NFKC normalization")
        out = nfkc

    # 2) smart punctuation / mojibake replacement
    replaced = out
    for bad, good in _REPLACEMENTS.items():
        replaced = replaced.replace(bad, good)
    if replaced != out:
        changes.append("replaced smart punctuation / non-breaking spaces")
        out = replaced

    # 3) normalize line endings
    unified = out.replace("\r\n", "\n").replace("\r", "\n")
    if unified != out:
        changes.append("unified line endings")
        out = unified

    # 4) rejoin words split by a line-break hyphen (common in OCR/PDF)
    dehy = _DEHYPHEN.sub(r"\1\2", out)
    if dehy != out:
        changes.append("de-hyphenated line-break splits")
        out = dehy

    # 5) strip email quote markers + signature (kept optional/reversible in intent)
    if strip_email_quoting:
        unq = _QUOTE_PREFIX.sub("", out)
        if unq != out:
            changes.append("removed email quote markers")
            out = unq
        nosig = _SIG_MARKER.sub("", out)
        if nosig != out:
            changes.append("removed email signature block")
            out = nosig

    # 6) collapse runs of spaces/tabs and trim each line
    collapsed = "\n".join(_MULTISPACE.sub(" ", ln).strip() for ln in out.split("\n"))
    if collapsed != out:
        changes.append("collapsed whitespace")
        out = collapsed

    # 7) collapse 3+ blank lines to a single blank line, trim ends
    out = _MULTINEWLINE.sub("\n\n", out).strip()

    return NormalizedText(raw=raw, normalized=out, changes=changes)
