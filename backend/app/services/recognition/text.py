"""Stage 3 — OCR text normalization and evidence primitives.

Only *usable* OCR words (Tesseract confidence ≥ MIN_WORD_CONFIDENCE) are used as evidence.
Names are folded with the catalogue's own ``normalize_name`` (case, Turkish characters,
diacritics, whitespace) so OCR text and catalogue keys are compared on identical terms.

Matching is exact on whole words — never fuzzy — so that similar medication names
("Kurgulin" / "Kurgulim") are not confused. OCR mistakes therefore lead to *no* match rather
than to a wrong one.

Strengths are compared on a compact key (whitespace removed, decimal comma → dot):
"250 mg + 125 mg" → "250mg+125mg". The key must appear with digit boundaries, so "50 mg"
never matches inside "250 mg" and "500 mg" never inside "1500 mg"; nor may it be one part
of a compound strength ("500 mg" does not match "500 mg/5 ml").
"""

import re
from dataclasses import dataclass

from app.services.medications.normalization import normalize_name

MAX_PHRASE_WORDS = 4
MAX_PHRASES = 2000
MIN_NAME_LENGTH = 4  # shorter catalogue names are not used as evidence (too ambiguous)
_EDGE_PUNCTUATION = re.compile(r"^[^\w]+|[^\w]+$")
_UNIT = r"(?:mg|g|mcg|µg|μg|ml|iu|ui|%)"
_NUMBER = r"\d+(?:[.,]\d+)?"
_STRENGTH = re.compile(rf"(?<![\w.,]){_NUMBER}\s*{_UNIT}(?:\s*[/+]\s*{_NUMBER}\s*{_UNIT})*(?![\w])")


@dataclass(frozen=True)
class NormalizedText:
    lines: list[str]  # normalized usable OCR lines
    compact_lines: list[str]  # whitespace removed, decimal comma → dot

    @property
    def is_empty(self) -> bool:
        return not any(self.lines)


def strength_key(value: str) -> str:
    return re.sub(r"\s+", "", normalize_name(value).replace(",", "."))


def normalize_lines(lines: list[str]) -> NormalizedText:
    normalized = [normalize_name(line) for line in lines]
    normalized = [line for line in normalized if line]
    return NormalizedText(
        lines=normalized,
        compact_lines=[re.sub(r"\s+", "", line.replace(",", ".")) for line in normalized],
    )


def _words(line: str) -> list[str]:
    words = [_EDGE_PUNCTUATION.sub("", word) for word in line.split()]
    return [word for word in words if word]


def candidate_phrases(text: NormalizedText) -> set[str]:
    """Word n-grams (1-4 words, within a line) used to look up exact catalogue names."""
    phrases: set[str] = set()
    for line in text.lines:
        words = _words(line)
        for start in range(len(words)):
            for size in range(1, MAX_PHRASE_WORDS + 1):
                if start + size > len(words):
                    break
                phrase = " ".join(words[start : start + size])
                if len(phrase) >= MIN_NAME_LENGTH:
                    phrases.add(phrase)
                if len(phrases) >= MAX_PHRASES:
                    return phrases
    return phrases


def contains_name(text: NormalizedText, name: str) -> bool:
    """True if the normalized catalogue name appears as whole words on one OCR line."""
    key = normalize_name(name)
    if len(key) < MIN_NAME_LENGTH:
        return False
    pattern = re.compile(rf"(?<![\w]){re.escape(key)}(?![\w])")
    return any(pattern.search(line) for line in text.lines)


def contains_strength(text: NormalizedText, strength: str) -> bool:
    key = strength_key(strength)
    if not key or not re.search(r"\d", key):
        return False
    # Not part of a longer number, nor one part of a compound strength: "500 mg" must not
    # match inside "500 mg/5 ml" and "125 mg" not inside "250 mg + 125 mg".
    # Compound strengths ("200mg+50mg") tolerate exactly one OCR confusion: the "+" between
    # two complete components read as "*" or dropped. All components must still appear,
    # in order, on one line.
    components = [re.escape(part) for part in key.split("+")]
    body = "[+*]?".join(components)
    pattern = re.compile(rf"(?<![\d./+*]){body}(?![\d]|[/+*]\d)")
    return any(pattern.search(line) for line in text.compact_lines)


def strengths_found(text: NormalizedText) -> list[str]:
    """Strength expressions visible in the text (reported as evidence; never inferred)."""
    found: list[str] = []
    for line in text.lines:
        for match in _STRENGTH.finditer(line):
            value = re.sub(r"\s+", " ", match.group(0)).strip()
            if value not in found:
                found.append(value)
    return found
