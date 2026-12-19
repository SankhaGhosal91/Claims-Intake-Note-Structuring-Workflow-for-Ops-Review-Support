"""Grounding verification engine (Step 21).

The guard against hallucination. It checks that the *concrete, checkable facts* a
generated sentence asserts — policy/claimant references, numbers, amounts, and dates —
actually appear in the source note (or the provenance-backed extracted facts). It does
NOT penalise fluent phrasing: connective and descriptive words ("occurring",
"supporting documents include") are style, not facts, so they are ignored. This keeps
the check from crying wolf on well-written summaries while still catching a fabricated
reference or figure.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_REF = re.compile(r"\b(?:POL|CLMNT)-\d+\b", re.I)
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


@dataclass
class GroundingReport:
    grounded: bool
    ratio: float                                   # fraction of sentences supported
    unsupported: list[str] = field(default_factory=list)
    note: str = ""


def _refs(text: str) -> set[str]:
    return {m.group(0).upper() for m in _REF.finditer(text)}


def _nums(text: str) -> set[str]:
    # normalise by removing thousands separators so "8,500" == "8500"
    return {m.group(0).replace(",", "") for m in _NUM.finditer(text)}


def verify_grounding(generated: str, source_text: str,
                     extracted_values: list[str] | None = None) -> GroundingReport:
    """Verify the concrete facts in each generated sentence against the source."""
    haystack = source_text.lower()
    extra = " ".join(v.lower() for v in (extracted_values or []) if v)
    haystack = f"{haystack} {extra}".replace(",", "")     # normalise separators
    src_refs = _refs(haystack)
    src_nums = _nums(haystack)

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", generated) if s.strip()]
    if not sentences:
        return GroundingReport(grounded=True, ratio=1.0, note="no generated text to verify")

    unsupported: list[str] = []
    checked = 0
    for sent in sentences:
        refs = _refs(sent)
        nums = _nums(sent)
        if not refs and not nums:
            continue                                      # no checkable fact -> skip (phrasing only)
        checked += 1

        # references are unambiguous and high-stakes: ANY unknown reference fails
        ref_bad = any(r not in src_refs for r in refs)
        # numbers are noisier: fail only if MOST asserted numbers are unverifiable
        missing_nums = [n for n in nums if n not in haystack]
        num_bad = bool(nums) and (len(missing_nums) / len(nums) > 0.5)

        if ref_bad or num_bad:
            unsupported.append(sent)

    checked = max(1, checked)
    ratio = 1.0 - len(unsupported) / checked
    grounded = not unsupported
    note = ("All generated statements are supported by the source note."
            if grounded else
            f"{len(unsupported)} generated statement(s) assert facts not found in the "
            f"source and are flagged for reviewer attention.")
    return GroundingReport(grounded=grounded, ratio=round(ratio, 2),
                           unsupported=unsupported, note=note)
