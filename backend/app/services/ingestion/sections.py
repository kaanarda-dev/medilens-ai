"""Stage D — section extraction.

Original headings and text are preserved verbatim; nothing is paraphrased, renamed or
invented. Every extracted line belongs to exactly one section:

- ``preamble``: text before the first recognised heading (its first line is the heading);
- one section per recognised heading, keyed by its original number ("4", "4.2", "3").

KÜB: numbered headings are accepted only in sequence — top level ``N.`` in upper case and
sub-level ``N.M`` under the current N. Each number must be the previous + 1, or + 2 (one
missing section, which is flagged). Heading-like lines that break the sequence stay body
text and raise a review flag, so a stray numbered line cannot hijack the structure.

KT: the five standard headings are recognised by number *and* template phrase. The table of
contents repeats them ("Bu Kullanma Talimatında:"), so the last occurrence of each heading
is used. Missing or out-of-order headings are flagged.
"""

import re
from dataclasses import dataclass, field

from app.models import DocumentType
from app.services.ingestion.classification import KT_HEADING_PHRASES
from app.services.ingestion.errors import ReviewFlag
from app.services.ingestion.extraction import Line
from app.services.medications.normalization import normalize_name

MAX_HEADING_LENGTH = 200
KT_CANONICAL = {
    1: "what_it_is_and_what_it_is_used_for",
    2: "before_use",
    3: "how_to_use",
    4: "possible_side_effects",
    5: "storage",
}

_KUB_TOP = re.compile(r"^(\d{1,2})\.\s+(\S.*)$")
_KUB_SUB = re.compile(r"^(\d{1,2})\.(\d{1,2})\.?\s+(\S.*)$")
_KT_TOP = re.compile(r"^(\d)\.\s+(\S.*)$")


@dataclass(frozen=True)
class ExtractedSection:
    key: str
    heading: str
    content: str
    page_number: int
    order: int
    canonical: str | None = None


@dataclass
class SectionResult:
    sections: list[ExtractedSection]
    flags: list[ReviewFlag] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _Heading:
    index: int  # position in the line list
    key: str
    canonical: str | None = None


def _mostly_upper(text: str) -> bool:
    letters = [char for char in text if char.isalpha()]
    return bool(letters) and sum(char.isupper() for char in letters) / len(letters) >= 0.7


def _starts_upper(text: str) -> bool:
    return bool(text) and text[0].isalpha() and text[0].isupper()


def _kub_headings(lines: list[Line], result: SectionResult) -> list[_Heading]:
    headings: list[_Heading] = []
    top, minor = 0, 0
    out_of_sequence: list[str] = []
    missing: list[str] = []
    for index, line in enumerate(lines):
        text = line.text.strip()
        if len(text) > MAX_HEADING_LENGTH:
            continue
        if sub := _KUB_SUB.match(text):
            major, number = int(sub.group(1)), int(sub.group(2))
            if not _starts_upper(sub.group(3)):
                continue
            if major == top and number in (minor + 1, minor + 2):
                if number == minor + 2:
                    missing.append(f"{major}.{minor + 1}")
                headings.append(_Heading(index, f"{major}.{number}"))
                minor = number
            elif major == top or major == top + 1:
                out_of_sequence.append(f"'{major}.{number}' (page {line.page})")
            continue
        if top_match := _KUB_TOP.match(text):
            number = int(top_match.group(1))
            if not _mostly_upper(top_match.group(2)):
                continue
            if number in (top + 1, top + 2):
                if number == top + 2:
                    missing.append(str(top + 1))
                headings.append(_Heading(index, str(number)))
                top, minor = number, 0
            else:
                out_of_sequence.append(f"'{number}.' (page {line.page})")

    if out_of_sequence:
        result.flags.append(
            ReviewFlag(
                "heading_sequence_uncertain",
                "Heading-like lines outside the expected numbering were kept as body text: "
                + ", ".join(out_of_sequence[:10]),
            )
        )
    if missing:
        result.flags.append(
            ReviewFlag("missing_sections", f"Section numbers not found in the text: {missing}")
        )
    return headings


def _kt_headings(lines: list[Line], result: SectionResult) -> list[_Heading]:
    occurrences: dict[int, list[int]] = {}
    for index, line in enumerate(lines):
        text = line.text.strip()
        match = _KT_TOP.match(text)
        if not match or len(text) > MAX_HEADING_LENGTH:
            continue
        number = int(match.group(1))
        phrase = KT_HEADING_PHRASES.get(number)
        if phrase and phrase in normalize_name(match.group(2)):
            occurrences.setdefault(number, []).append(index)

    if any(len(positions) > 1 for positions in occurrences.values()):
        result.notes.append(
            "Table of contents detected; the last occurrence of each heading is used."
        )
    if any(len(positions) > 2 for positions in occurrences.values()):
        result.flags.append(
            ReviewFlag("heading_sequence_uncertain", "A KT heading appears more than twice.")
        )

    chosen = sorted(
        ((positions[-1], number) for number, positions in occurrences.items()),
        key=lambda item: item[0],
    )
    headings = [_Heading(index, str(number), KT_CANONICAL[number]) for index, number in chosen]
    numbers_in_text_order = [number for _, number in chosen]
    if numbers_in_text_order != sorted(numbers_in_text_order):
        result.flags.append(
            ReviewFlag("heading_sequence_uncertain", "KT headings are not in the expected order.")
        )
    missing = [KT_CANONICAL[n] for n in KT_CANONICAL if n not in occurrences]
    if missing and headings:
        result.flags.append(
            ReviewFlag("missing_sections", f"Standard KT sections not found: {missing}")
        )
    return headings


def _block(lines: list[Line]) -> str:
    text = "\n".join(line.text for line in lines)
    return text.strip("\n")


def extract_sections(lines: list[Line], document_type: DocumentType) -> SectionResult:
    result = SectionResult(sections=[])
    content_lines = lines
    if not any(line.text.strip() for line in lines):
        result.flags.append(ReviewFlag("no_text", "No text available to split into sections."))
        return result

    finder = _kub_headings if document_type is DocumentType.KUB else _kt_headings
    headings = finder(content_lines, result)

    order = 0
    first_heading = headings[0].index if headings else len(content_lines)
    preamble = content_lines[:first_heading]
    non_empty_preamble = [line for line in preamble if line.text.strip()]
    if non_empty_preamble:
        head_line = non_empty_preamble[0]
        rest = preamble[preamble.index(head_line) + 1 :]
        key = "preamble" if headings else "body"
        result.sections.append(
            ExtractedSection(key, head_line.text.strip(), _block(rest), head_line.page, order)
        )
        order += 1

    for position, heading in enumerate(headings):
        end = headings[position + 1].index if position + 1 < len(headings) else len(content_lines)
        heading_line = content_lines[heading.index]
        result.sections.append(
            ExtractedSection(
                key=heading.key,
                heading=heading_line.text.strip(),
                content=_block(content_lines[heading.index + 1 : end]),
                page_number=heading_line.page,
                order=order,
                canonical=heading.canonical,
            )
        )
        order += 1

    if not headings:
        result.flags.append(
            ReviewFlag(
                "no_sections_detected",
                "No section headings were recognised; the text was stored as a single block.",
            )
        )
    return result
