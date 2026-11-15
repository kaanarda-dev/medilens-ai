"""Stage B — text extraction (no OCR).

Text is extracted page by page with pypdf and kept verbatim apart from:
- Unicode NFC normalization (so Turkish letters are single code points),
- removal of trailing whitespace and NUL characters,
- collapsing runs of blank lines into one blank line (paragraph boundary),
- removal of a bare page-number line ("3", "- 3 -", "3/12", "Sayfa 3 / 12") when it is the
  first or last line of a page (header / footer artefact).

Pages with too little text (typically scanned images), garbled output or extraction errors
produce review flags; the document then requires manual review before verification.
"""

import io
import logging
import re
import unicodedata
from dataclasses import dataclass, field

import pypdf
from pypdf import PdfReader

from app.services.ingestion.errors import ReviewFlag
from app.services.ingestion.validation import ValidatedPdf

logger = logging.getLogger(__name__)

EXTRACTOR = f"pypdf {pypdf.__version__}"
MIN_CHARS_PER_PAGE = 40
MIN_TOTAL_CHARS = 200
MAX_CHARS_PER_PAGE = 100_000
MAX_GARBLED_RATIO = 0.01

_PAGE_NUMBER_LINE = re.compile(
    r"^\s*(?:(?:sayfa|page)\s*)?-?\s*\d{1,4}\s*(?:(?:/|of)\s*\d{1,4})?\s*-?\s*$", re.IGNORECASE
)


@dataclass(frozen=True)
class Line:
    text: str
    page: int  # 1-based


@dataclass
class ExtractionResult:
    lines: list[Line]
    page_count: int
    character_count: int
    extractor: str = EXTRACTOR
    flags: list[ReviewFlag] = field(default_factory=list)


def _clean_page(raw: str) -> list[str]:
    text = unicodedata.normalize("NFC", raw.replace("\x00", ""))
    lines = [line.rstrip() for line in text.splitlines()]
    # Drop header / footer page numbers (first or last non-empty line only).
    non_empty = [index for index, line in enumerate(lines) if line.strip()]
    for index in {non_empty[0], non_empty[-1]} if non_empty else set():
        if _PAGE_NUMBER_LINE.fullmatch(lines[index]):
            lines[index] = ""
    collapsed: list[str] = []
    for line in lines:
        if not line.strip():
            if collapsed and collapsed[-1] != "":
                collapsed.append("")
            continue
        collapsed.append(line)
    while collapsed and collapsed[-1] == "":
        collapsed.pop()
    return collapsed


def extract_text(pdf: ValidatedPdf) -> ExtractionResult:
    reader = PdfReader(io.BytesIO(pdf.data), strict=False)
    lines: list[Line] = []
    flags: list[ReviewFlag] = []
    low_text_pages: list[int] = []
    failed_pages: list[int] = []
    garbled = 0
    total = 0

    for number, page in enumerate(reader.pages, start=1):
        try:
            raw = page.extract_text() or ""
        except Exception as exc:  # malformed content streams
            logger.info(
                "Page text extraction failed", extra={"page": number, "error": type(exc).__name__}
            )
            failed_pages.append(number)
            raw = ""
        if len(raw) > MAX_CHARS_PER_PAGE:
            flags.append(
                ReviewFlag("page_text_truncated", f"Page {number} text exceeded the limit.")
            )
            raw = raw[:MAX_CHARS_PER_PAGE]
        page_lines = _clean_page(raw)
        visible = sum(len(line.replace(" ", "")) for line in page_lines)
        if visible < MIN_CHARS_PER_PAGE:
            low_text_pages.append(number)
        total += visible
        garbled += raw.count("�") + raw.count("(cid:")
        lines.extend(Line(text=line, page=number) for line in page_lines)

    if failed_pages:
        flags.append(
            ReviewFlag("page_extraction_failed", f"Text extraction failed on pages {failed_pages}.")
        )
    if low_text_pages:
        flags.append(
            ReviewFlag(
                "low_text_pages",
                f"Little or no extractable text on pages {low_text_pages} "
                "(possibly scanned images; OCR is not supported).",
            )
        )
    if total < MIN_TOTAL_CHARS:
        flags.append(
            ReviewFlag("insufficient_text", f"Only {total} characters of text were extracted.")
        )
    if total and garbled / max(total, 1) > MAX_GARBLED_RATIO:
        flags.append(
            ReviewFlag("garbled_text", "Extracted text contains unmapped glyphs (font encoding).")
        )

    return ExtractionResult(
        lines=lines, page_count=len(reader.pages), character_count=total, flags=flags
    )
