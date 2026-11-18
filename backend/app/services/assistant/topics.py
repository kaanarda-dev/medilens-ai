"""Question topics mapped to the standard numbering of Turkish KT and KÜB documents.

KT (Kullanma Talimatı) sections 1-5 and KÜB (Kısa Ürün Bilgisi) sections 4.x / 6.x follow
fixed regulatory templates. A topic match lets retrieval prefer the section whose purpose
fits the question; it never creates evidence on its own (the passage text still has to
match the question).
"""

from dataclasses import dataclass

from app.models import DocumentType
from app.services.assistant.questions import Query


@dataclass(frozen=True)
class Topic:
    key: str
    label: str
    triggers: tuple[tuple[str, ...], ...]  # any group whose stems all occur in the question
    sections: dict[DocumentType, tuple[str, ...]]


TOPICS: tuple[Topic, ...] = (
    Topic(
        "indications",
        "Kullanım amacı",
        (("icin", "kulla"), ("endik",), ("neden", "kulla"), ("ne", "icin")),
        {DocumentType.KT: ("1",), DocumentType.KUB: ("4.1",)},
    ),
    Topic(
        "usage",
        "Kullanım şekli ve doz",
        (("nasil", "kulla"), ("doz",), ("dozu",), ("pozol",), ("gunde",), ("kac", "kez")),
        {DocumentType.KT: ("3",), DocumentType.KUB: ("4.2",)},
    ),
    Topic(
        "contraindications",
        "Kullanılmaması gereken durumlar",
        (("kontr",), ("kullanilmama",), ("kimle", "kulla"), ("kullanmamal",)),
        {DocumentType.KT: ("2",), DocumentType.KUB: ("4.3",)},
    ),
    Topic(
        "warnings",
        "Uyarılar ve önlemler",
        (("dikka",), ("uyari",), ("onlem",), ("kulla", "once")),
        {DocumentType.KT: ("2",), DocumentType.KUB: ("4.4",)},
    ),
    Topic(
        "interactions",
        "Diğer ilaçlarla etkileşim",
        # "etkiles" (etkileşim / etkileşir), not "etkil", which would also match "etkileri".
        (("etkiles",), ("diger", "ilac"), ("birli", "kulla"), ("beraber",)),
        {DocumentType.KT: ("2",), DocumentType.KUB: ("4.5",)},
    ),
    Topic(
        "pregnancy",
        "Gebelik ve emzirme",
        (("hamil",), ("gebel",), ("emzir",), ("bebek",)),
        {DocumentType.KT: ("2",), DocumentType.KUB: ("4.6",)},
    ),
    Topic(
        "driving",
        "Araç ve makine kullanımı",
        (("arac",), ("makin",), ("surus",)),
        {DocumentType.KT: ("2",), DocumentType.KUB: ("4.7",)},
    ),
    Topic(
        "side_effects",
        "Olası yan etkiler",
        (("yan", "etki"), ("istenmeyen",), ("advers",)),
        {DocumentType.KT: ("4",), DocumentType.KUB: ("4.8",)},
    ),
    Topic(
        "overdose",
        "Doz aşımı",
        (("doz", "asimi"), ("fazla", "kulla"), ("fazla", "aldi"), ("asiri", "doz")),
        {DocumentType.KT: ("3",), DocumentType.KUB: ("4.9",)},
    ),
    Topic(
        "storage",
        "Saklama koşulları",
        (("sakla",), ("muhaf",), ("sicak",), ("buzdo",)),
        {DocumentType.KT: ("5",), DocumentType.KUB: ("6.4",)},
    ),
)


def _present(group: tuple[str, ...], query: Query) -> bool:
    return all(any(token.startswith(part) for token in query.tokens) for part in group)


def detect_topics(query: Query) -> list[Topic]:
    """Topics whose trigger stems occur in the question (word-prefix match), in order."""
    return [topic for topic in TOPICS if any(_present(group, query) for group in topic.triggers)]


def section_matches(topics: list[Topic], document_type: DocumentType, section_key: str) -> bool:
    for topic in topics:
        for key in topic.sections.get(document_type, ()):
            if section_key == key or section_key.startswith(f"{key}."):
                return True
    return False
