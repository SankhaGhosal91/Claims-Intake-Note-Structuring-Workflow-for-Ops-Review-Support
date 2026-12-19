"""Urgency detection (Step 18).

Deterministic cue-phrase matching against the reference urgency vocabulary. Highest
severity present wins (Urgent > Normal > Low); with no cue at all the note defaults
to Normal. This is an operational tag, not a claim decision.
"""
from __future__ import annotations

from claims_intake.reference.data import URGENCY_CUES

_RANK = {"Urgent": 3, "Normal": 2, "Low": 1}


def detect_urgency(text: str) -> str:
    low = text.lower()
    found = [level for cue, level in URGENCY_CUES.items() if cue in low]
    if not found:
        return "Normal"
    return max(found, key=lambda lvl: _RANK.get(lvl, 0))
