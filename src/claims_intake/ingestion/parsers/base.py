"""Parser framework (Step 7).

Every parser takes a file path and returns a list of :class:`ParsedDocument` — a list
(not a single doc) so that multi-record files (CSV/JSONL) and single-document files
(PDF/DOCX/image/email/txt) share one uniform contract. Parsers are registered by
:class:`~claims_intake.ingestion.filetypes.FileKind` so the intake engine can look up
the right one without a big if/elif chain (open for extension).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from claims_intake.ingestion.filetypes import FileKind


@dataclass
class ParsedDocument:
    """The uniform output of any parser."""
    text: str                          # raw extracted text (pre-normalization)
    kind: str                          # originating FileKind
    source_path: str | None = None
    ocr_used: bool = False
    order: int = 0                     # index within a multi-record file
    external_id: str | None = None     # e.g. a claim_note_id the file already carries
    meta: dict = field(default_factory=dict)


# a parser is any callable: (Path) -> list[ParsedDocument]
Parser = Callable[[Path], list["ParsedDocument"]]

_REGISTRY: dict[str, Parser] = {}


def register(*kinds: str) -> Callable[[Parser], Parser]:
    """Decorator to register a parser for one or more FileKinds."""
    def deco(fn: Parser) -> Parser:
        for k in kinds:
            _REGISTRY[k] = fn
        return fn
    return deco


def get_parser(kind: str) -> Parser | None:
    return _REGISTRY.get(kind)


def supported_kinds() -> list[str]:
    return sorted(_REGISTRY)
