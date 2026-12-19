"""Deterministic information extraction (Step 11).

Pulls predictable fields out of a note using regex/rules only — no AI, fully
auditable. Each field carries its source span and the extractor name (provenance).
Missing values are reported as 'missing'; impossible dates as 'invalid'. Nothing is
guessed.
"""
from __future__ import annotations

import calendar
import re

from claims_intake.processing.models import ExtractedField

# --- reference/ID patterns ---
_POLICY = re.compile(r"\bPOL-\d{3,}\b", re.I)
_CLAIMANT = re.compile(r"\bCLMNT-\d{3,}\b", re.I)

# --- amount patterns (rupee glyph or 'Rs'), optional k / L / lakh / cr suffix.
#     Does not swallow a trailing sentence period (uses \.\d+ for decimals only). ---
_AMOUNT = re.compile(r"(?:₹|Rs\.?)\s?\d[\d,]*(?:\.\d+)?\s?(?:k|l|lakh|lac|cr|crore)?", re.I)
_AMOUNT_ABSENT = re.compile(r"not (?:yet )?estimated|small amount|amount n/?a|no estimate", re.I)

# --- location: labelled value. The label is matched case-insensitively via (?i:...),
#     but the VALUE must be a Capitalised word (e.g. Mumbai), optionally + an all-caps
#     token (e.g. "Delhi NCR"). The separator is a plain space (not \s) so it cannot
#     run across a newline into the next sentence. ---
_LOCATION = re.compile(r"(?i:location(?: field)?|city|loc)\s*[:\-]?\s*([A-Z][a-z]+(?:[ \t]+[A-Z]{2,4})?)")
_LOC_ABSENT = {"n/a", "na", "not stated", "not shared", "blank", "none", "unknown",
               "not given", "not available"}

# --- date tokens (several real-world formats seen in the pack) ---
_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_name) if m})
_DATE_PATTERNS = [
    re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"),                                  # 2026-04-31
    re.compile(r"\b(\d{1,2})-([A-Za-z]{3,9})-(\d{4})\b"),                        # 18-May-2026
    re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b"),                            # 10/05/26
    re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})(?:\s+(\d{4}))?\b"),               # 19 Mar / 22 May 2026
]
_DATE_LABEL = re.compile(r"(loss date|incident date|date field|reported date|date|happened.*?on)",
                         re.I)


def _valid_calendar_date(y: int, m: int, d: int) -> bool:
    if not (1 <= m <= 12):
        return False
    if y < 1900 or y > 2100:
        return False
    return 1 <= d <= calendar.monthrange(y, m)[1]


def _date_token_validity(match: re.Match) -> bool:
    """Return whether a matched date token is a real calendar date."""
    g = match.groups()
    try:
        if match.re is _DATE_PATTERNS[0]:                    # YYYY-MM-DD
            return _valid_calendar_date(int(g[0]), int(g[1]), int(g[2]))
        if match.re is _DATE_PATTERNS[1]:                    # DD-Mon-YYYY
            mon = _MONTHS.get(g[1].lower())
            return bool(mon) and _valid_calendar_date(int(g[2]), mon, int(g[0]))
        if match.re is _DATE_PATTERNS[2]:                    # DD/MM/YY(YY)
            yr = int(g[2]); yr += 2000 if yr < 100 else 0
            return _valid_calendar_date(yr, int(g[1]), int(g[0]))
        if match.re is _DATE_PATTERNS[3]:                    # DD Mon [YYYY]
            mon = _MONTHS.get(g[1].lower())
            yr = int(g[2]) if g[2] else 2026
            return bool(mon) and _valid_calendar_date(yr, mon, int(g[0]))
    except (ValueError, TypeError):
        return False
    return False


def _find_dates(text: str) -> list[re.Match]:
    matches: list[re.Match] = []
    for pat in _DATE_PATTERNS:
        matches.extend(pat.finditer(text))
    return sorted(matches, key=lambda m: m.start())


def _first(pattern: re.Pattern, text: str) -> re.Match | None:
    return pattern.search(text)


def extract_fields(text: str, *, source_channel: str | None = None,
                   received_date: str | None = None) -> list[ExtractedField]:
    """Extract the key fields from a note's text (+ its metadata)."""
    fields: list[ExtractedField] = []

    def add(name, value, status, span=None, extractor=None):
        fields.append(ExtractedField(name=name, value=value, status=status,
                                     source_span=span, extractor=extractor))

    # policy_reference
    m = _first(_POLICY, text)
    add("policy_reference", m.group(0).upper() if m else None,
        "present" if m else "missing", m.group(0) if m else None, "regex:POL")

    # claimant_reference
    m = _first(_CLAIMANT, text)
    add("claimant_reference", m.group(0).upper() if m else None,
        "present" if m else "missing", m.group(0) if m else None, "regex:CLMNT")

    # incident_date — prefer a token near a date label, else the first date token
    date_matches = _find_dates(text)
    chosen = None
    lbl = _DATE_LABEL.search(text)
    if lbl:
        after = [m for m in date_matches if m.start() >= lbl.start()]
        chosen = after[0] if after else (date_matches[0] if date_matches else None)
    elif date_matches:
        chosen = date_matches[0]
    if chosen:
        valid = _date_token_validity(chosen)
        add("incident_date", chosen.group(0), "present" if valid else "invalid",
            chosen.group(0), "regex:date")
    else:
        add("incident_date", None, "missing", None, "regex:date")

    # location
    loc_val, loc_status, loc_span = None, "missing", None
    lm = _first(_LOCATION, text)
    if lm:
        candidate = lm.group(1).strip().rstrip(".").strip()
        if candidate.lower() not in _LOC_ABSENT and len(candidate) >= 2:
            loc_val, loc_status, loc_span = candidate, "present", lm.group(0)
    add("location", loc_val, loc_status, loc_span, "regex:location")

    # amount_or_estimate
    if _AMOUNT_ABSENT.search(text):
        add("amount_or_estimate", None, "missing", None, "rule:amount_absent")
    else:
        am = _first(_AMOUNT, text)
        add("amount_or_estimate", am.group(0).strip() if am else None,
            "present" if am else "missing", am.group(0) if am else None, "regex:amount")

    # metadata-derived fields
    add("source_channel", source_channel, "present" if source_channel else "missing",
        None, "metadata")
    add("received_date", received_date, "present" if received_date else "missing",
        None, "metadata")

    return fields
