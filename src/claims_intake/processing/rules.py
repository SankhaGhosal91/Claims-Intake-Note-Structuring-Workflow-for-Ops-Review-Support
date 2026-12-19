"""Business rule & discrepancy detection (Step 16).

Surfaces contradictions and quality problems a reviewer must see: an explicit
category mismatch, amount/document totals that don't reconcile, documents that are
mentioned but unavailable, and (passed through) invalid dates. These do not decide
the claim — they raise flags and push borderline notes to manual clarification.
"""
from __future__ import annotations

import re

from claims_intake.processing.models import (
    CategoryResult, Discrepancy, DocumentMention, ExtractedField,
)
from claims_intake.reference.data import CATEGORIES

_CAT_LABEL_BY_WORD = {lbl.lower(): code for code, lbl, _d, _k in CATEGORIES}

# note explicitly signals the pre-selected category may be wrong / needs re-check
_CATEGORY_DOUBT = re.compile(
    r"(category selected by user may be inaccurate|system category not trusted|"
    r"please reclassify|re-?check manually|may be inaccurate|reclassify)", re.I)
# an explicit "user selected <category>" phrase
_USER_SELECTED = re.compile(r"user selected (\w+)", re.I)

_AMOUNT_MISMATCH = re.compile(
    r"(do(?:es)? not match|don'?t match|totals? (?:do not|don'?t) match|"
    r"total.*mismatch|mismatch.*total|amounts? differ)", re.I)


def detect_discrepancies(text: str, fields: list[ExtractedField],
                         category: CategoryResult,
                         mentions: list[DocumentMention]) -> list[Discrepancy]:
    out: list[Discrepancy] = []
    low = text.lower()

    # NOTE: INVALID_DATE is emitted by the validation engine (Step 12); it is not
    # duplicated here so the discrepancy set stays clean.

    # category mismatch: explicit doubt phrasing, or a stated user selection that
    # conflicts with the keyword-detected category
    if _CATEGORY_DOUBT.search(text):
        out.append(Discrepancy(rule_code="CATEGORY_MISMATCH", severity="warn",
                               detail="note signals the pre-selected category may be wrong"))
    else:
        um = _USER_SELECTED.search(text)
        if um and category.category_code:
            stated = _CAT_LABEL_BY_WORD.get(um.group(1).lower())
            # crude: also treat a bare word like 'travel'/'device' as a hint
            hint = next((c for c, l, _d, _k in CATEGORIES
                         if um.group(1).lower() in l.lower()), stated)
            if hint and hint != category.category_code:
                out.append(Discrepancy(
                    rule_code="CATEGORY_MISMATCH", severity="warn",
                    detail=f"user selected '{um.group(1)}' but content looks like "
                           f"{category.category_label}"))

    # amount / document total mismatch
    if _AMOUNT_MISMATCH.search(low):
        out.append(Discrepancy(rule_code="AMOUNT_MISMATCH", severity="warn",
                               detail="note states amounts/totals do not reconcile"))

    # document mentioned but not actually available
    for m in mentions:
        if m.available is False:
            out.append(Discrepancy(
                rule_code="DOC_UNAVAILABLE", severity="info",
                detail=f"'{m.surface_text}' mentioned but not available"))

    return out
