"""Stage E — conservative product matching.

Evidence comes from the extracted text only:
- KÜB: first line of section 1 (product name), section 3 (pharmaceutical form) and
  section 7 (marketing authorisation holder);
- KT: first line after the title (product name) and a "Ruhsat sahibi" line anywhere.

A product passes only if every check is exact (after case / Turkish-letter normalization):
- brand: the product name line starts with the medication's normalized brand name as whole
  words — no similarity or fuzzy matching;
- strength: the stored strength appears as an exact number/unit sequence with boundaries
  ("50 mg" does not match inside "250 mg"; "500 mg" does not match "500 mg/5 ml");
- form: the stored pharmaceutical form *equals* the text following the strength on the
  product name line, or the first line of KÜB section 3 (trailing punctuation ignored) —
  so a "tablet" product never matches a "film kaplı tablet" document;
- manufacturer: compared only when both the product and the document provide one.

An import is linked automatically only when exactly one product passes; otherwise the
operator must name the product explicitly (and a failed check for that product requires a
recorded override reason).
"""

import re
import uuid
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import DocumentType, Medication, MedicationProduct
from app.services.ingestion.sections import ExtractedSection
from app.services.medications.normalization import normalize_name

MAX_BRAND_WORDS = 5
_TOKEN = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+|[^\w\s]")
_DECIMAL_COMMA = re.compile(r"(?<=\d),(?=\d)")


@dataclass(frozen=True)
class ProductEvidence:
    product_name: str | None
    form_text: str | None
    holder_text: str | None


@dataclass(frozen=True)
class ProductCheck:
    product_id: uuid.UUID
    brand: bool
    strength: bool
    form: bool
    manufacturer: bool | None  # None: not comparable (missing on one side)

    @property
    def passed(self) -> bool:
        return self.brand and self.strength and self.form and self.manufacturer is not False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["product_id"] = str(self.product_id)
        data["passed"] = self.passed
        return data


def _normalize(text: str) -> str:
    return _DECIMAL_COMMA.sub(".", normalize_name(text))


def _strip_punctuation(text: str) -> str:
    return text.strip().strip(".,;:").strip()


def _first_line(text: str) -> str | None:
    return next((line.strip() for line in text.splitlines() if line.strip()), None)


def extract_evidence(
    document_type: DocumentType, sections: list[ExtractedSection]
) -> ProductEvidence:
    by_key = {section.key: section for section in sections}
    if document_type is DocumentType.KUB:
        name = _first_line(by_key["1"].content) if "1" in by_key else None
        form = by_key["3"].content if "3" in by_key else None
        holder = by_key["7"].content if "7" in by_key else None
        return ProductEvidence(name, form, holder)

    preamble = by_key.get("preamble") or by_key.get("body")
    name = _first_line(preamble.content) if preamble else None
    # "Ruhsat sahibi" usually appears near the end of a KT; search every section.
    holder = None
    for section in sections:
        lines = [line.strip() for line in section.content.splitlines()]
        for index, line in enumerate(lines):
            if normalize_name(line).startswith("ruhsat sahibi"):
                value = line.split(":", 1)[1].strip() if ":" in line else ""
                holder = value or (lines[index + 1] if index + 1 < len(lines) else None)
                break
        if holder:
            break
    return ProductEvidence(name, None, holder)


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    tokens = _TOKEN.findall(_normalize(phrase))
    body = r"\s*".join(re.escape(token) for token in tokens)
    return re.compile(rf"(?<![\w.]){body}(?![\w/])")


def check_product(product: MedicationProduct, evidence: ProductEvidence) -> ProductCheck:
    name = _normalize(evidence.product_name or "")
    brand_key = product.medication.normalized_brand_name
    brand = bool(name) and re.match(rf"{re.escape(brand_key)}(?!\w)", name) is not None

    strength_match = _phrase_pattern(product.strength).search(name) if name else None
    strength = strength_match is not None

    wanted_form = _strip_punctuation(_normalize(product.pharmaceutical_form))
    form_candidates = []
    if strength_match is not None:
        form_candidates.append(_strip_punctuation(name[strength_match.end() :]))
    if evidence.form_text and (form_line := _first_line(evidence.form_text)):
        form_candidates.append(_strip_punctuation(_normalize(form_line)))
    form = wanted_form in form_candidates

    manufacturer: bool | None = None
    if product.medication.manufacturer and evidence.holder_text:
        ours = _normalize(product.medication.manufacturer)
        theirs = _normalize(evidence.holder_text)
        manufacturer = ours in theirs or theirs in ours

    return ProductCheck(product.id, brand, strength, form, manufacturer)


def find_candidates(session: Session, evidence: ProductEvidence) -> list[ProductCheck]:
    """Checks for every product whose brand is an exact word prefix of the product name."""
    if not evidence.product_name:
        return []
    words = _normalize(evidence.product_name).split()
    prefixes = [" ".join(words[:count]) for count in range(1, min(MAX_BRAND_WORDS, len(words)) + 1)]
    statement = (
        select(MedicationProduct)
        .join(MedicationProduct.medication)
        .where(Medication.normalized_brand_name.in_(prefixes))
        .options(selectinload(MedicationProduct.medication))
        .order_by(MedicationProduct.id)
    )
    return [check_product(product, evidence) for product in session.scalars(statement)]
