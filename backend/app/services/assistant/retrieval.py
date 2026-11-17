"""Stage 5 - passage retrieval and ranking.

``Retriever`` is the extension point (a future embedding or hybrid retriever implements the
same method). The implemented ``LexicalRetriever`` scores the selected product's passages
with Okapi BM25 over Turkish prefix stems (see ``questions``), counts heading terms twice
and adds a fixed bonus when the section is the regulatory section for a detected topic.

Retrieval is always scoped to one product's eligible passages, which are loaded by
``documents.build_corpus`` with an eligibility-filtered PostgreSQL query - other products
and hidden documents are never part of the candidate set. A high score is a relevance
signal only, never proof that a passage answers the question correctly.
"""

import math
from collections import Counter
from dataclasses import dataclass
from typing import Protocol

from app.services.assistant.passages import Passage
from app.services.assistant.questions import STOPWORDS, Query, stem, tokenize
from app.services.assistant.topics import Topic, section_matches

K1 = 1.2
B = 0.75
HEADING_WEIGHT = 2
TOPIC_BONUS = 1.5


@dataclass(frozen=True)
class ScoredPassage:
    passage: Passage
    score: float
    matched_stems: frozenset[str]
    topic_match: bool


class Retriever(Protocol):
    def retrieve(
        self, query: Query, topics: list[Topic], passages: list[Passage], *, limit: int
    ) -> list[ScoredPassage]: ...


def passage_terms(text: str) -> list[str]:
    return [stem(token) for token in tokenize(text) if token not in STOPWORDS]


class LexicalRetriever:
    name = "lexical-bm25"

    def retrieve(
        self, query: Query, topics: list[Topic], passages: list[Passage], *, limit: int
    ) -> list[ScoredPassage]:
        if not passages or not query.stems:
            return []
        documents = [
            Counter(passage_terms(p.text) + passage_terms(p.heading) * HEADING_WEIGHT)
            for p in passages
        ]
        lengths = [sum(counts.values()) for counts in documents]
        average = (sum(lengths) / len(lengths)) or 1.0
        count = len(passages)
        frequency = Counter(term for counts in documents for term in counts)

        scored: list[ScoredPassage] = []
        for passage, counts, length in zip(passages, documents, lengths, strict=True):
            matched = frozenset(term for term in query.stems if counts.get(term))
            if not matched:
                continue
            score = 0.0
            for term in matched:
                tf = counts[term]
                idf = math.log(1 + (count - frequency[term] + 0.5) / (frequency[term] + 0.5))
                score += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * length / average))
            topic_match = section_matches(
                topics, passage.document.document_type, passage.section_key
            )
            if topic_match:
                score += TOPIC_BONUS
            scored.append(ScoredPassage(passage, round(score, 6), matched, topic_match))

        scored.sort(
            key=lambda item: (
                -item.score,
                item.passage.document.document_type.value,
                item.passage.section_order,
                item.passage.passage_index,
            )
        )
        return scored[:limit]
