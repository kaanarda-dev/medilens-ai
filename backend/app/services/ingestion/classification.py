"""Stage C — KÜB / KT classification from structural evidence.

Evidence is taken from the document text only (never from the filename or PDF metadata):

- the document title near the start of the first page ("KISA ÜRÜN BİLGİSİ" for KÜB,
  "KULLANMA TALİMATI" for KT), and
- numbered headings of the standard section template of each document type.

A type is detected only when its title and at least two of its template headings are
present and the other type has neither a title nor more than one heading. Anything else is
ambiguous and needs explicit operator confirmation. A confident result that contradicts
the operator is refused.
"""

import re
from dataclasses import dataclass, field

from app.models import DocumentType
from app.services.ingestion.errors import ClassificationError, ReviewFlag
from app.services.ingestion.extraction import Line
from app.services.medications.normalization import normalize_name

TITLE_SEARCH_LINES = 15
KUB_TITLE = "kisa urun bilgisi"
KT_TITLE = "kullanma talimati"

# Normalized (lower-case, Turkish letters folded) template heading phrases.
KUB_HEADING_PHRASES = (
    "beseri tibbi urunun adi",
    "kalitatif ve kantitatif bilesim",
    "farmasotik form",
    "klinik ozellikler",
    "farmakolojik ozellikler",
    "farmasotik ozellikler",
    "ruhsat sahibi",
)
KT_HEADING_PHRASES = {
    1: "nedir ve ne icin kullanilir",
    2: "kullanmadan once dikkat edilmesi gerekenler",
    3: "nasil kullanilir",
    4: "olasi yan etkiler nelerdir",
    5: "saklanmasi",
}
_NUMBERED = re.compile(r"^\s*\d{1,2}(?:\.\d{1,2})?\.?\s+\S")


@dataclass(frozen=True)
class Classification:
    detected: DocumentType | None
    kub_evidence: list[str] = field(default_factory=list)
    kt_evidence: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ResolvedType:
    document_type: DocumentType
    method: str  # "structural", "structural_confirmed_by_operator", "operator_confirmed"
    flags: list[ReviewFlag]


def classify(lines: list[Line]) -> Classification:
    first_page = [normalize_name(line.text) for line in lines if line.page == 1 and line.text]
    head = first_page[:TITLE_SEARCH_LINES]
    numbered = [normalize_name(line.text) for line in lines if _NUMBERED.match(line.text)]

    kub = ["title"] if any(text.startswith(KUB_TITLE) for text in head) else []
    kt = ["title"] if any(text.startswith(KT_TITLE) for text in head) else []
    kub += [phrase for phrase in KUB_HEADING_PHRASES if any(phrase in text for text in numbered)]
    kt += [
        phrase for phrase in KT_HEADING_PHRASES.values() if any(phrase in text for text in numbered)
    ]

    def strong(own: list[str], other: list[str]) -> bool:
        own_headings = len([item for item in own if item != "title"])
        other_headings = len([item for item in other if item != "title"])
        return "title" in own and own_headings >= 2 and "title" not in other and other_headings <= 1

    detected = None
    if strong(kub, kt):
        detected = DocumentType.KUB
    elif strong(kt, kub):
        detected = DocumentType.KT
    return Classification(detected=detected, kub_evidence=kub, kt_evidence=kt)


def resolve_document_type(
    classification: Classification, operator_type: DocumentType | None
) -> ResolvedType:
    detected = classification.detected
    if detected is not None:
        if operator_type is not None and operator_type is not detected:
            raise ClassificationError(
                f"The document structure indicates {detected.value}, but "
                f"{operator_type.value} was given. Check the file.",
                code="classification_conflict",
            )
        method = "structural" if operator_type is None else "structural_confirmed_by_operator"
        return ResolvedType(detected, method, [])

    if operator_type is None:
        raise ClassificationError(
            "The document type could not be determined reliably "
            f"(KÜB evidence: {classification.kub_evidence or 'none'}; "
            f"KT evidence: {classification.kt_evidence or 'none'}). "
            "Confirm it explicitly with --document-type KUB or KT."
        )
    flag = ReviewFlag(
        "classification_operator_confirmed",
        f"Structural evidence was inconclusive; type {operator_type.value} "
        "was set by the operator.",
    )
    return ResolvedType(operator_type, "operator_confirmed", [flag])
