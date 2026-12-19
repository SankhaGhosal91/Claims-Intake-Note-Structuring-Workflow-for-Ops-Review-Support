"""Lightweight text helpers shared across the pipeline.

A minimal normalizer + content hasher lives here now to support idempotent
ingestion (Step 5/10). The full normalization engine (Step 9) will extend this.
"""
from __future__ import annotations

import hashlib
import re


def normalize_text(text: str) -> str:
    """Conservative normalization for hashing/dedup.

    Collapses whitespace and lowercases. Kept deliberately simple so the Step 9
    engine can replace it without breaking stored hashes (hashes are recomputed
    on re-ingest).
    """
    if text is None:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)   # trim spaces flanking newlines
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip().lower()


def content_hash(text: str) -> str:
    """Deterministic SHA-256 of normalized text (Step 10 idempotency key)."""
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()
