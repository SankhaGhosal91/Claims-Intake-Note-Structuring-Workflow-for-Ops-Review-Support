"""Claim category classification (Step 13).

Deterministic keyword scoring against the reference category taxonomy. This is a
*routing hint*, never a claim decision: it counts how many category keywords appear
in the note, picks the best-scoring category, and reports whether it is confident
(so uncertain notes can be sent to manual clarification).
"""
from __future__ import annotations

import re

from claims_intake.processing.models import CategoryResult
from claims_intake.reference.data import CATEGORIES


def classify(text: str) -> CategoryResult:
    low = text.lower()
    scores: list[tuple[str, str, int, list[str]]] = []
    for code, label, _desc, keywords in CATEGORIES:
        matched = [kw for kw in keywords if re.search(r"\b" + re.escape(kw.lower()) + r"\b", low)]
        if matched:
            scores.append((code, label, len(matched), matched))

    if not scores:
        return CategoryResult(category_code=None, category_label=None, score=0,
                              matched_keywords=[], confident=False)

    scores.sort(key=lambda s: s[2], reverse=True)
    top = scores[0]
    runner = scores[1][2] if len(scores) > 1 else 0
    # confident when there is a clear leader (strictly beats the runner-up)
    confident = top[2] > runner
    return CategoryResult(category_code=top[0], category_label=top[1], score=top[2],
                          matched_keywords=top[3], confident=confident)
