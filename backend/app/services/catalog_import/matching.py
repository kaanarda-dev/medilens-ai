"""Conservative matching of staged records against the catalogue.

Product identity is brand + manufacturer + strength + pharmaceutical form + package (and,
when present, GTIN and the source's own product reference). Rules:

- Brand names alone never merge anything. A brand that exists only with a *different*
  manufacturer (or without one) is ambiguous — it may be a manufacturer change or a
  different product — and must be resolved by a person.
- Variant text must match exactly. Texts that differ only in case, spacing or Turkish
  characters are ambiguous instead of silently creating a near-duplicate variant.
- A GTIN already assigned to another product is a conflict. GTINs are never moved.
- A product that already has a different GTIN is ambiguous (no automatic second GTIN).
- A source product reference that was previously published for another product is ambiguous.
- Absent optional values mean "not supplied", never "delete": they produce no diff.
- Duplicates inside one batch (same variant, GTIN or source reference) are conflicts.
- A GTIN without source evidence cannot be published (``invalid``).

The result for each record is a status, the matched catalogue ids, issues and a diff.
"""

import json
import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CatalogImportBatch,
    CatalogImportRecord,
    IdentifierType,
    MedicationProduct,
    RecordMatchStatus,
)
from app.services.catalog_import.parsing import ParsedRecord, RecordInput, ingredients_payload
from app.services.medications.normalization import normalize_name
from app.services.medications.repository import MedicationRepository

CONFLICT, AMBIGUOUS, INVALID, INFO = "conflict", "ambiguous", "invalid", "info"


def issue(kind: str, code: str, message: str) -> dict[str, Any]:
    return {"kind": kind, "code": code, "message": message, "blocking": kind != INFO}


@dataclass
class RecordAnalysis:
    match_status: RecordMatchStatus
    matched_medication_id: uuid.UUID | None = None
    matched_product_id: uuid.UUID | None = None
    issues: list[dict[str, Any]] = field(default_factory=list)
    diff: dict[str, Any] = field(default_factory=dict)

    def fingerprint(self) -> str:
        """Everything a reviewer approved; publication refuses if it has changed since."""
        return json.dumps(
            [
                self.match_status.value,
                str(self.matched_medication_id),
                str(self.matched_product_id),
                sorted(issue["code"] for issue in self.issues if issue["blocking"]),
                self.diff,
            ],
            sort_keys=True,
            default=str,
        )


def _key(value: str | None) -> str:
    return normalize_name(value or "")


def variant_key(record: RecordInput) -> tuple[str, ...]:
    return (
        record.normalized_brand_name,
        _key(record.manufacturer),
        _key(record.strength),
        _key(record.pharmaceutical_form),
        _key(record.package_description),
    )


def _ingredient_set(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda item: normalize_name(item["name"]))


def _ingredient_keys(items: list[dict[str, Any]]) -> set[tuple[Any, ...]]:
    return {
        (normalize_name(item["name"]), item["amount"], item["unit"], item["concentration_basis"])
        for item in items
    }


def _product_ingredients(product: MedicationProduct) -> list[dict[str, Any]]:
    return _ingredient_set(
        [
            {
                "name": link.active_ingredient.name,
                "amount": format(link.amount.normalize(), "f") if link.amount is not None else None,
                "unit": link.unit,
                "concentration_basis": link.concentration_basis,
            }
            for link in product.active_ingredients
        ]
    )


def _status_from(issues: list[dict[str, Any]], fallback: RecordMatchStatus) -> RecordMatchStatus:
    kinds = {item["kind"] for item in issues if item["blocking"]}
    if CONFLICT in kinds:
        return RecordMatchStatus.CONFLICT
    if AMBIGUOUS in kinds:
        return RecordMatchStatus.AMBIGUOUS
    if INVALID in kinds:
        return RecordMatchStatus.INVALID
    return fallback


def record_input_from_row(row: CatalogImportRecord) -> RecordInput:
    """Rebuild the validated input of a staged record (used to re-check before publication)."""
    return RecordInput.model_validate(
        {
            "brand_name": row.brand_name,
            "strength": row.strength,
            "pharmaceutical_form": row.pharmaceutical_form,
            "package_description": row.package_description,
            "manufacturer": row.manufacturer,
            "marketing_status": row.marketing_status,
            "active_ingredients": row.active_ingredients,
            "gtin": row.gtin,
            "gtin_evidence": row.gtin_evidence,
            "source_product_reference": row.source_product_reference,
            "source_document_reference": row.source_document_reference,
        }
    )


class CatalogMatcher:
    def __init__(self, session: Session, source_organization: str) -> None:
        self.session = session
        self.source_organization = source_organization
        self.medications = MedicationRepository(session)

    def analyze(
        self,
        records: list[ParsedRecord],
        *,
        exclude_batch_id: uuid.UUID | None = None,
    ) -> dict[int, RecordAnalysis]:
        variants = Counter(variant_key(item.record) for item in records)
        gtins = Counter(item.record.gtin for item in records if item.record.gtin)
        references = Counter(
            item.record.source_product_reference
            for item in records
            if item.record.source_product_reference
        )
        results: dict[int, RecordAnalysis] = {}
        for item in records:
            batch_issues: list[dict[str, Any]] = []
            record = item.record
            if variants[variant_key(record)] > 1:
                batch_issues.append(
                    issue(
                        CONFLICT,
                        "duplicate_in_batch",
                        "The same product variant appears more than once in this batch.",
                    )
                )
            if record.gtin and gtins[record.gtin] > 1:
                batch_issues.append(
                    issue(
                        CONFLICT,
                        "duplicate_gtin_in_batch",
                        f"GTIN {record.gtin} appears more than once in this batch.",
                    )
                )
            if record.source_product_reference and references[record.source_product_reference] > 1:
                batch_issues.append(
                    issue(
                        CONFLICT,
                        "duplicate_source_reference_in_batch",
                        "The same source product reference appears more than once in this batch.",
                    )
                )
            results[item.row_number] = self._analyze_one(record, batch_issues, exclude_batch_id)
        return results

    def _analyze_one(
        self,
        record: RecordInput,
        issues: list[dict[str, Any]],
        exclude_batch_id: uuid.UUID | None,
    ) -> RecordAnalysis:
        medication_id: uuid.UUID | None = None
        product: MedicationProduct | None = None

        candidates = self.medications.find_medications_by_brand_name(record.brand_name)
        same_maker = [m for m in candidates if _key(m.manufacturer) == _key(record.manufacturer)]
        if candidates and not same_maker:
            issues.append(
                issue(
                    AMBIGUOUS,
                    "manufacturer_mismatch",
                    "The brand exists in the catalogue "
                    "with a different (or no) manufacturer; this may be a manufacturer change "
                    "or a different product and needs manual resolution.",
                )
            )
        elif len(same_maker) > 1:
            issues.append(
                issue(
                    AMBIGUOUS,
                    "multiple_medication_candidates",
                    "Several catalogue medications match this brand and manufacturer.",
                )
            )
        elif same_maker:
            medication_id = same_maker[0].id
            for existing in self.medications.list_products(medication_id):
                same_text = (
                    existing.strength == record.strength
                    and existing.pharmaceutical_form == record.pharmaceutical_form
                    and existing.package_description == record.package_description
                )
                if same_text:
                    product = existing
                    break
                if (
                    _key(existing.strength) == _key(record.strength)
                    and _key(existing.pharmaceutical_form) == _key(record.pharmaceutical_form)
                    and _key(existing.package_description) == _key(record.package_description)
                ):
                    issues.append(
                        issue(
                            AMBIGUOUS,
                            "variant_text_differs",
                            "A catalogue variant differs "
                            f"only in spelling/spacing (product {existing.id}); it is not "
                            "merged automatically.",
                        )
                    )

        diff: dict[str, Any] = {}
        if record.gtin:
            owner = self.medications.get_product_by_gtin(record.gtin)
            if owner is not None and (product is None or owner.id != product.id):
                issues.append(
                    issue(
                        CONFLICT,
                        "gtin_assigned_to_other_product",
                        f"GTIN {record.gtin} is "
                        f"already assigned to another catalogue product ({owner.id}). GTINs "
                        "are never moved automatically.",
                    )
                )
            if product is not None and owner is None:
                existing_gtins = sorted(
                    identifier.identifier_value
                    for identifier in product.identifiers
                    if identifier.identifier_type is IdentifierType.GTIN
                )
                if existing_gtins:
                    issues.append(
                        issue(
                            AMBIGUOUS,
                            "product_has_different_gtin",
                            "The matched product "
                            "already has a different GTIN; a second GTIN is not added "
                            "automatically.",
                        )
                    )
                else:
                    diff["gtin"] = {"current": None, "incoming": record.gtin}
            if not record.gtin_evidence:
                issues.append(
                    issue(
                        INVALID,
                        "gtin_evidence_missing",
                        "A GTIN-to-product assignment requires source evidence (gtin_evidence).",
                    )
                )

        if record.source_product_reference:
            issues.extend(self._reference_issues(record, product, exclude_batch_id))

        if product is not None:
            incoming = _ingredient_set(ingredients_payload(record))
            current = _product_ingredients(product)
            if incoming and _ingredient_keys(incoming) != _ingredient_keys(current):
                diff["active_ingredients"] = {"current": current, "incoming": incoming}
            if record.marketing_status and record.marketing_status is not product.status:
                diff["marketing_status"] = {
                    "current": product.status.value,
                    "incoming": record.marketing_status.value,
                }
            fallback = RecordMatchStatus.CHANGED if diff else RecordMatchStatus.IDENTICAL
        else:
            fallback = (
                RecordMatchStatus.NEW_PRODUCT if medication_id else RecordMatchStatus.NEW_MEDICATION
            )
            if record.marketing_status is None:
                issues.append(
                    issue(
                        INFO,
                        "marketing_status_defaulted",
                        "No marketing status supplied; the new product will be stored as 'active'.",
                    )
                )
            for ingredient in record.active_ingredients:
                if self.medications.get_active_ingredient_by_name(ingredient.name) is None:
                    issues.append(
                        issue(
                            INFO,
                            "new_active_ingredient",
                            "A new active ingredient will be added to the catalogue.",
                        )
                    )
                    break
        if record.manufacturer is None:
            issues.append(
                issue(
                    INFO, "manufacturer_missing", "No manufacturer / authorization holder supplied."
                )
            )

        return RecordAnalysis(
            match_status=_status_from(issues, fallback),
            matched_medication_id=medication_id,
            matched_product_id=product.id if product else None,
            issues=issues,
            diff=diff,
        )

    def _reference_issues(
        self,
        record: RecordInput,
        product: MedicationProduct | None,
        exclude_batch_id: uuid.UUID | None,
    ) -> list[dict[str, Any]]:
        statement = (
            select(CatalogImportRecord.published_product_id)
            .join(CatalogImportRecord.batch)
            .where(
                CatalogImportRecord.source_product_reference == record.source_product_reference,
                CatalogImportRecord.published_product_id.is_not(None),
                CatalogImportBatch.source_organization == self.source_organization,
            )
            .distinct()
        )
        if exclude_batch_id is not None:
            statement = statement.where(CatalogImportRecord.batch_id != exclude_batch_id)
        published = set(self.session.scalars(statement))
        target = product.id if product else None
        if published and published != {target}:
            return [
                issue(
                    AMBIGUOUS,
                    "source_reference_points_elsewhere",
                    "This source product "
                    "reference was previously published for a different catalogue product.",
                )
            ]
        return []
