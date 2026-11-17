"""Stage 6/7 - passage selection, evidence sufficiency and conflict detection.

Sufficiency is decided by explicit, inspectable rules - never by a score threshold alone:

- the question must contain at least one content term;
- a passage qualifies only if it shares content terms with the question **and** either
  (a) it belongs to the regulatory section for a detected topic, or
  (b) it covers at least two of the question's content terms and at least half of them;
- otherwise the evidence is *insufficient* and no answer is produced.

At most ``MAX_EXCERPTS`` qualifying passages are selected (distinct sections first, each
with at least half of the best score).

Conflict check (conservative): when selected passages from different documents state
quantities with the same unit (e.g. "25 °C" vs "30 °C") and the value sets do not overlap,
the evidence is marked *conflicting*; both excerpts are shown with a warning and the
optional LLM is not used.
"""

import re
from dataclasses import dataclass, field
from typing import Literal

from app.services.assistant.questions import Query
from app.services.assistant.retrieval import ScoredPassage
from app.services.medications.normalization import normalize_name

MAX_EXCERPTS = 3
EvidenceStatus = Literal["sufficient", "insufficient", "conflicting"]
_QUANTITY = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(mg|mcg|g|ml|°c|c|saat|gun|hafta|kez|defa|tablet|kapsul|damla|%)\b"
)


@dataclass
class EvidenceAssessment:
    status: EvidenceStatus
    selected: list[ScoredPassage] = field(default_factory=list)
    reason: str | None = None  # why evidence is insufficient / conflicting


def qualifies(item: ScoredPassage, query: Query) -> bool:
    matched = len(item.matched_stems)
    if matched == 0:
        return False
    coverage = matched / len(query.stems)
    return item.topic_match or (matched >= 2 and coverage >= 0.5)


def quantities(text: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for number, unit in _QUANTITY.findall(normalize_name(text)):
        found.setdefault("°c" if unit == "c" else unit, set()).add(number.replace(",", "."))
    return found


def _conflicting(selected: list[ScoredPassage]) -> bool:
    by_document: dict[object, dict[str, set[str]]] = {}
    for item in selected:
        values = by_document.setdefault(item.passage.document.document_id, {})
        for unit, numbers in quantities(item.passage.text).items():
            values.setdefault(unit, set()).update(numbers)
    documents = list(by_document.values())
    for index, first in enumerate(documents):
        for second in documents[index + 1 :]:
            for unit in first.keys() & second.keys():
                if first[unit].isdisjoint(second[unit]):
                    return True
    return False


def assess(query: Query, ranked: list[ScoredPassage]) -> EvidenceAssessment:
    if not query.stems:
        return EvidenceAssessment("insufficient", reason="no_content_terms")
    if not ranked:
        return EvidenceAssessment("insufficient", reason="no_matching_passage")
    qualifying = [item for item in ranked if qualifies(item, query)]
    if not qualifying:
        return EvidenceAssessment("insufficient", reason="weak_match")

    best = qualifying[0].score
    selected: list[ScoredPassage] = []
    sections: set[object] = set()
    for item in qualifying:  # distinct sections first
        if item.score < best / 2 or len(selected) == MAX_EXCERPTS:
            break
        if item.passage.section_id not in sections:
            selected.append(item)
            sections.add(item.passage.section_id)
    if _conflicting(selected):
        return EvidenceAssessment("conflicting", selected, reason="quantities_differ")
    return EvidenceAssessment("sufficient", selected)
