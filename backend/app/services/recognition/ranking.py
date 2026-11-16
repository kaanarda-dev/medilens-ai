"""Stage 5 — evidence assessment, deterministic ranking and result classification.

There is deliberately **no numeric score or probability**. Each candidate product gets
boolean evidence flags observed in the OCR text and an evidence level:

- ``exact``   — brand name, product strength and pharmaceutical form are all visible;
- ``partial`` — brand plus strength *or* form; or every active ingredient plus strength
                and form (no brand visible);
- ``weak``    — brand only, or active ingredient(s) only (optionally with strength).

Ranking is lexicographic on (level, brand, strength, form, number of matched ingredients,
manufacturer) and then on brand / form / strength / id for a stable order.

Classification:
- ``matched``            exactly one ``exact`` candidate (the app still asks the user to
                         confirm it);
- ``needs_confirmation`` any other non-empty candidate set (several exact candidates, or
                         only partial / weak evidence) — nothing is chosen automatically;
- ``not_recognized``     no candidate.

Absent information is never inferred: a candidate without visible strength never gets
strength evidence, whatever the catalogue contains.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.models import MedicationProduct
from app.services.recognition.text import NormalizedText, contains_name, contains_strength

MatchLevel = Literal["exact", "partial", "weak"]
RecognitionStatus = Literal["matched", "needs_confirmation", "not_recognized"]
LEVEL_ORDER: dict[str, int] = {"exact": 0, "partial": 1, "weak": 2}
MAX_CANDIDATES = 10


@dataclass(frozen=True)
class Evidence:
    brand: bool
    strength: bool
    pharmaceutical_form: bool
    active_ingredients: list[str] = field(default_factory=list)
    all_active_ingredients: bool = False
    manufacturer: bool = False


@dataclass(frozen=True)
class Candidate:
    product: MedicationProduct
    evidence: Evidence
    level: MatchLevel

    def sort_key(self) -> tuple:
        evidence = self.evidence
        return (
            LEVEL_ORDER[self.level],
            not evidence.brand,
            not evidence.strength,
            not evidence.pharmaceutical_form,
            -len(evidence.active_ingredients),
            not evidence.manufacturer,
            self.product.medication.normalized_brand_name,
            self.product.pharmaceutical_form,
            self.product.strength,
            self.product.package_description or "",
            str(self.product.id),
        )


def assess(product: MedicationProduct, text: NormalizedText) -> Candidate | None:
    """Evidence for one catalogue product; ``None`` if neither brand nor ingredient is seen."""
    brand = contains_name(text, product.medication.brand_name)
    ingredient_names = [link.active_ingredient.name for link in product.active_ingredients]
    matched_ingredients = [name for name in ingredient_names if contains_name(text, name)]
    if not brand and not matched_ingredients:
        return None
    strength = contains_strength(text, product.strength)
    form = contains_name(text, product.pharmaceutical_form)
    all_ingredients = bool(ingredient_names) and len(matched_ingredients) == len(ingredient_names)
    manufacturer = bool(product.medication.manufacturer) and contains_name(
        text, product.medication.manufacturer or ""
    )

    if brand and strength and form:
        level: MatchLevel = "exact"
    elif (brand and (strength or form)) or (all_ingredients and strength and form):
        level = "partial"
    else:
        level = "weak"
    return Candidate(
        product=product,
        evidence=Evidence(
            brand=brand,
            strength=strength,
            pharmaceutical_form=form,
            active_ingredients=matched_ingredients,
            all_active_ingredients=all_ingredients,
            manufacturer=manufacturer,
        ),
        level=level,
    )


def rank(candidates: list[Candidate]) -> list[Candidate]:
    return sorted(candidates, key=Candidate.sort_key)


def classify(ranked: list[Candidate]) -> RecognitionStatus:
    if not ranked:
        return "not_recognized"
    exact = [candidate for candidate in ranked if candidate.level == "exact"]
    return "matched" if len(exact) == 1 else "needs_confirmation"
