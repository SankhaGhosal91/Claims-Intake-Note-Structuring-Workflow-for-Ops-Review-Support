"""Supporting document detection (Step 14).

Scans the note for supporting documents named in the reference taxonomy and decides,
where possible, whether each is actually *available* or only mentioned. The
mentioned-vs-available distinction matters (e.g. "photos sent but not in the upload
folder") and feeds discrepancy detection.
"""
from __future__ import annotations

import re

from claims_intake.processing.models import DocumentMention
from claims_intake.reference.data import DOC_UNAVAILABLE_CUES, DOCUMENT_TYPES

# phrases that indicate a specific document is NOT actually attached/usable
_NOT_ATTACHED = re.compile(
    r"(not attached|no attachments found|not visible|unreadable|to be sent|pending|"
    r"not in .*folder|missing|awaited)", re.I)


def detect_documents(text: str) -> list[DocumentMention]:
    low = text.lower()
    mentions: list[DocumentMention] = []
    seen: set[str] = set()

    global_absent = bool(re.search(r"no attachments found", low))

    for code, label, synonyms, _cats in DOCUMENT_TYPES:
        for surface in [label, *synonyms]:
            idx = low.find(surface.lower())
            if idx == -1 or code in seen:
                continue
            seen.add(code)
            # inspect only the CLAUSE containing the mention (bounded by sentence
            # punctuation) so a cue in a neighbouring clause can't bleed across
            clause_start = max(low.rfind(".", 0, idx), low.rfind("\n", 0, idx),
                               low.rfind(";", 0, idx)) + 1
            ends = [p for p in (low.find(".", idx), low.find("\n", idx),
                                low.find(";", idx)) if p != -1]
            clause_end = min(ends) if ends else len(low)
            window = low[clause_start:clause_end]
            available = True
            if global_absent or _NOT_ATTACHED.search(window) or any(
                    cue in window for cue in DOC_UNAVAILABLE_CUES):
                available = False
            mentions.append(DocumentMention(doc_code=code, surface_text=surface,
                                            available=available))
            break
    return mentions
