"""Stage 1 - question validation and Turkish-aware query normalization.

Text is folded with the catalogue's own ``normalize_name`` (case, Turkish letters, diacritics)
and split into alphanumeric tokens. Turkish is agglutinative ("etki", "etkiler", "etkileri"),
so terms are compared on a fixed-length prefix stem (first 5 characters). Prefix truncation
is a simple, deterministic stemmer that is known to work well for Turkish retrieval; it is
used here instead of PostgreSQL's ``turkish`` snowball configuration (see
docs/medication-rag.md for the comparison).
"""

import re
from dataclasses import dataclass

from app.services.medications.normalization import normalize_name

MIN_QUESTION_LENGTH = 3
MAX_QUESTION_LENGTH = 500
STEM_LENGTH = 5
_TOKEN = re.compile(r"[0-9a-z]+")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

# Function words and question words that carry no topical meaning (already folded).
STOPWORDS = frozenset(
    [
        "acaba",
        "ama",
        "ancak",
        "bana",
        "bazi",
        "ben",
        "benim",
        "beni",
        "bir",
        "biraz",
        "birlikte",
        "bu",
        "bunu",
        "bunun",
        "da",
        "daha",
        "de",
        "degil",
        "diye",
        "en",
        "gibi",
        "hangi",
        "hangisi",
        "hem",
        "hep",
        "her",
        "hic",
        "icin",
        "ile",
        "ise",
        "iste",
        "kadar",
        "kendi",
        "ki",
        "kim",
        "kimler",
        "mi",
        "mu",
        "misin",
        "miyim",
        "midir",
        "mudur",
        "musun",
        "ne",
        "neden",
        "nedir",
        "nelerdir",
        "neler",
        "nasil",
        "niye",
        "o",
        "olan",
        "olarak",
        "olur",
        "ona",
        "onu",
        "onun",
        "sen",
        "siz",
        "soyle",
        "su",
        "sunu",
        "tum",
        "ve",
        "veya",
        "ya",
        "yani",
        "zaman",
        "ilac",
        "ilaci",
        "ilacin",
        "ilaclar",
        "urun",
        "bilgi",
        "hakkinda",
        "var",
        "yok",
        "mi",
    ]
)


class InvalidQuestionError(ValueError):
    pass


@dataclass(frozen=True)
class Query:
    text: str  # cleaned original question
    folded: str  # normalize_name(text)
    tokens: list[str]  # all folded tokens
    stems: list[str]  # content-word stems (stopwords removed, de-duplicated, ordered)


def stem(token: str) -> str:
    return token[:STEM_LENGTH]


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(normalize_name(text))


def content_stems(tokens: list[str]) -> list[str]:
    seen: list[str] = []
    for token in tokens:
        if token in STOPWORDS or (len(token) < 3 and not token.isdigit()):
            continue
        value = stem(token)
        if value not in seen:
            seen.append(value)
    return seen


def parse_question(raw: str) -> Query:
    text = (raw or "").strip()
    if _CONTROL.search(text):
        raise InvalidQuestionError("The question contains control characters.")
    text = re.sub(r"\s+", " ", text)
    if len(text) < MIN_QUESTION_LENGTH:
        raise InvalidQuestionError("The question is too short.")
    if len(text) > MAX_QUESTION_LENGTH:
        raise InvalidQuestionError("The question is too long.")
    tokens = tokenize(text)
    return Query(text=text, folded=normalize_name(text), tokens=tokens, stems=content_stems(tokens))
