"""Stage 4a - retrieval units cut from official document sections.

A passage is a *slice* of a ``DocumentSection.content`` string identified by character
offsets: the official text is never rewritten, and every passage keeps its document, version,
section and page attribution. A passage never crosses a paragraph boundary; paragraphs
longer than ``MAX_PASSAGE_CHARS`` are split at sentence / line boundaries (and, for a single
over-long sentence, at a space).
"""

import re
import uuid
from dataclasses import dataclass
from datetime import date

from app.models import DocumentType

MAX_PASSAGE_CHARS = 700
_PARAGRAPH = re.compile(r"\n\s*\n")
_SENTENCE = re.compile(r"\n|(?<=[.!?])\s+")


@dataclass(frozen=True)
class DocumentRef:
    document_id: uuid.UUID
    document_type: DocumentType
    title: str
    version: str | None
    publication_date: date | None


@dataclass(frozen=True)
class Passage:
    document: DocumentRef
    section_id: uuid.UUID
    section_key: str
    heading: str
    page_number: int | None
    section_order: int
    passage_index: int
    char_start: int
    char_end: int
    text: str  # == section content[char_start:char_end]

    @property
    def key(self) -> str:
        return f"{self.section_id}:{self.passage_index}"


def _pieces(content: str, start: int, end: int, pattern: re.Pattern[str]) -> list[tuple[int, int]]:
    """Whitespace-trimmed (start, end) pieces of content[start:end] split by ``pattern``."""
    bounds: list[tuple[int, int]] = []
    position = start
    for match in pattern.finditer(content, start, end):
        bounds.append((position, match.start()))
        position = match.end()
    bounds.append((position, end))
    trimmed = []
    for piece_start, piece_end in bounds:
        segment = content[piece_start:piece_end]
        stripped = segment.strip()
        if stripped:
            offset = piece_start + (len(segment) - len(segment.lstrip()))
            trimmed.append((offset, offset + len(stripped)))
    return trimmed


def _windows(content: str, start: int, end: int, max_chars: int) -> list[tuple[int, int]]:
    if end - start <= max_chars:
        return [(start, end)]
    windows: list[tuple[int, int]] = []
    for piece_start, piece_end in _pieces(content, start, end, _SENTENCE):
        while piece_end - piece_start > max_chars:  # one over-long sentence: split at a space
            cut = content.rfind(" ", piece_start, piece_start + max_chars)
            cut = cut if cut > piece_start else piece_start + max_chars
            windows.append((piece_start, cut))
            piece_start = cut + 1 if content[cut : cut + 1] == " " else cut
        if windows and piece_end - windows[-1][0] <= max_chars:
            windows[-1] = (windows[-1][0], piece_end)
        else:
            windows.append((piece_start, piece_end))
    return windows


def split_section(
    document: DocumentRef,
    *,
    section_id: uuid.UUID,
    section_key: str,
    heading: str,
    content: str,
    page_number: int | None,
    section_order: int,
    max_chars: int = MAX_PASSAGE_CHARS,
) -> list[Passage]:
    windows: list[tuple[int, int]] = []
    for paragraph_start, paragraph_end in _pieces(content, 0, len(content), _PARAGRAPH):
        windows.extend(_windows(content, paragraph_start, paragraph_end, max_chars))
    return [
        Passage(
            document=document,
            section_id=section_id,
            section_key=section_key,
            heading=heading,
            page_number=page_number,
            section_order=section_order,
            passage_index=index,
            char_start=start,
            char_end=end,
            text=content[start:end],
        )
        for index, (start, end) in enumerate(windows)
    ]
