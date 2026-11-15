"""Unit tests for medication and document Pydantic schemas (no database)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models import (
    ActiveIngredient,
    DocumentSection,
    DocumentStatus,
    DocumentType,
    IdentifierType,
    Medication,
    MedicationProduct,
    OfficialDocument,
    ProductActiveIngredient,
    ProductIdentifier,
    ProductStatus,
)
from app.schemas.documents import (
    DocumentSectionCreate,
    OfficialDocumentCreate,
    OfficialDocumentDetailRead,
    OfficialDocumentUpdate,
)
from app.schemas.medications import (
    ActiveIngredientCreate,
    ActiveIngredientRead,
    MedicationCreate,
    MedicationProductCreate,
    MedicationProductRead,
    MedicationRead,
    ProductIdentifierCreate,
    ProductIngredientCreate,
)

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
VALID_DOCUMENT = {
    "document_type": "KUB",
    "title": "Kurgulin KÜB (kurgusal)",
    "source_url": "https://example.invalid/kurgusal/kub.pdf",
}


# --- Input validation ---------------------------------------------------------------------


def test_text_fields_are_trimmed_and_must_not_be_blank() -> None:
    assert MedicationCreate(brand_name="  Kurgulin ").brand_name == "Kurgulin"
    with pytest.raises(ValidationError):
        MedicationCreate(brand_name="   ")
    with pytest.raises(ValidationError):
        ActiveIngredientCreate(name="x" * 256)


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError, match="extra"):
        ActiveIngredientCreate(name="Fiktivol", normalized_name="fiktivol")


def test_gtin_identifier_is_validated_and_normalized() -> None:
    identifier = ProductIdentifierCreate(identifier_value="2000000000008")
    assert identifier.identifier_type is IdentifierType.GTIN
    assert identifier.identifier_value == "02000000000008"
    with pytest.raises(ValidationError, match="check digit"):
        ProductIdentifierCreate(identifier_value="2000000000009")


def test_ingredient_amount_and_unit_must_be_given_together() -> None:
    ingredient_id = uuid.uuid4()
    ProductIngredientCreate(active_ingredient_id=ingredient_id)  # neither is fine
    ProductIngredientCreate(active_ingredient_id=ingredient_id, amount=Decimal("5"), unit="mg")
    with pytest.raises(ValidationError, match="together"):
        ProductIngredientCreate(active_ingredient_id=ingredient_id, amount=Decimal("5"))
    with pytest.raises(ValidationError):
        ProductIngredientCreate(active_ingredient_id=ingredient_id, amount=Decimal("0"), unit="mg")


def test_product_rejects_duplicate_ingredients_and_identifiers() -> None:
    ingredient_id = uuid.uuid4()
    with pytest.raises(ValidationError, match="only be listed once"):
        MedicationProductCreate(
            strength="250 mg",
            pharmaceutical_form="tablet",
            status=ProductStatus.ACTIVE,
            active_ingredients=[
                ProductIngredientCreate(active_ingredient_id=ingredient_id),
                ProductIngredientCreate(active_ingredient_id=ingredient_id),
            ],
        )
    with pytest.raises(ValidationError, match="duplicate product identifiers"):
        MedicationProductCreate(
            strength="250 mg",
            pharmaceutical_form="tablet",
            status=ProductStatus.ACTIVE,
            # Same GTIN written as GTIN-13 and GTIN-14 normalizes to the same value.
            identifiers=[
                ProductIdentifierCreate(identifier_value="2000000000008"),
                ProductIdentifierCreate(identifier_value="02000000000008"),
            ],
        )


def test_product_status_is_constrained() -> None:
    with pytest.raises(ValidationError):
        MedicationProductCreate(strength="1 mg", pharmaceutical_form="tablet", status="sold")


def test_document_defaults_to_draft_and_keeps_source_url_verbatim() -> None:
    document = OfficialDocumentCreate(**VALID_DOCUMENT)
    assert document.status is DocumentStatus.DRAFT
    assert document.source_url == "https://example.invalid/kurgusal/kub.pdf"


@pytest.mark.parametrize("url", ["ftp://example.invalid/a.pdf", "not a url", "javascript:x"])
def test_document_source_url_must_be_http(url: str) -> None:
    with pytest.raises(ValidationError):
        OfficialDocumentCreate(**{**VALID_DOCUMENT, "source_url": url})


def test_document_type_is_constrained() -> None:
    with pytest.raises(ValidationError):
        OfficialDocumentCreate(**{**VALID_DOCUMENT, "document_type": "PDF"})


def test_current_document_requires_verification_time() -> None:
    with pytest.raises(ValidationError, match="verified_at"):
        OfficialDocumentCreate(**VALID_DOCUMENT, status=DocumentStatus.CURRENT)
    OfficialDocumentCreate(**VALID_DOCUMENT, status=DocumentStatus.CURRENT, verified_at=NOW)


def test_document_timestamps_must_be_timezone_aware() -> None:
    with pytest.raises(ValidationError):
        OfficialDocumentCreate(**VALID_DOCUMENT, retrieved_at=datetime(2026, 1, 1, 12, 0))


def test_publication_and_verification_dates_are_independent() -> None:
    document = OfficialDocumentCreate(
        **VALID_DOCUMENT,
        publication_date=date(2024, 1, 10),
        verified_at=NOW,
        status=DocumentStatus.CURRENT,
    )
    assert document.publication_date == date(2024, 1, 10)
    assert document.verified_at == NOW


def test_checksum_must_be_sha256_hex_and_is_lowercased() -> None:
    assert OfficialDocumentCreate(**VALID_DOCUMENT, checksum="AB" * 32).checksum == "ab" * 32
    with pytest.raises(ValidationError):
        OfficialDocumentCreate(**VALID_DOCUMENT, checksum="abc")


def test_document_sections_must_have_unique_keys_and_orders() -> None:
    section = {"heading": "Başlık", "content": "Kurgusal içerik"}
    with pytest.raises(ValidationError, match="section_key"):
        OfficialDocumentCreate(
            **VALID_DOCUMENT,
            sections=[
                DocumentSectionCreate(section_key="1", section_order=0, **section),
                DocumentSectionCreate(section_key="1", section_order=1, **section),
            ],
        )
    with pytest.raises(ValidationError, match="section_order"):
        OfficialDocumentCreate(
            **VALID_DOCUMENT,
            sections=[
                DocumentSectionCreate(section_key="1", section_order=0, **section),
                DocumentSectionCreate(section_key="2", section_order=0, **section),
            ],
        )
    with pytest.raises(ValidationError):
        DocumentSectionCreate(section_key="1", section_order=-1, **section)
    with pytest.raises(ValidationError):
        DocumentSectionCreate(section_key="1", section_order=0, page_number=0, **section)


def test_document_update_only_allows_lifecycle_fields() -> None:
    OfficialDocumentUpdate(status=DocumentStatus.WITHDRAWN)
    with pytest.raises(ValidationError, match="extra"):
        OfficialDocumentUpdate(title="Changed title")


# --- Read models from ORM objects (from_attributes) ---------------------------------------


def test_read_models_serialize_orm_objects_without_internal_fields() -> None:
    ingredient = ActiveIngredient(
        id=uuid.uuid4(), name="Fiktivol", normalized_name="fiktivol", created_at=NOW, updated_at=NOW
    )
    medication = Medication(
        id=uuid.uuid4(),
        brand_name="Kurgulin",
        normalized_brand_name="kurgulin",
        manufacturer=None,
        created_at=NOW,
        updated_at=NOW,
    )

    ingredient_data = ActiveIngredientRead.model_validate(ingredient).model_dump()
    medication_data = MedicationRead.model_validate(medication).model_dump()

    assert ingredient_data["name"] == "Fiktivol"
    assert "normalized_name" not in ingredient_data
    assert "normalized_brand_name" not in medication_data


def test_product_read_includes_ingredients_and_identifiers() -> None:
    ingredient = ActiveIngredient(
        id=uuid.uuid4(), name="Demozin", normalized_name="demozin", created_at=NOW, updated_at=NOW
    )
    product = MedicationProduct(
        id=uuid.uuid4(),
        medication_id=uuid.uuid4(),
        strength="200 mg + 50 mg",
        pharmaceutical_form="tablet",
        package_description=None,
        status=ProductStatus.ACTIVE,
        created_at=NOW,
        updated_at=NOW,
        active_ingredients=[
            ProductActiveIngredient(
                active_ingredient=ingredient,
                amount=Decimal("200"),
                unit="mg",
                concentration_basis="1 tablet",
            )
        ],
        identifiers=[
            ProductIdentifier(
                id=uuid.uuid4(),
                identifier_type=IdentifierType.GTIN,
                identifier_value="02000000000008",
                created_at=NOW,
            )
        ],
    )

    data = MedicationProductRead.model_validate(product)

    assert data.strength == "200 mg + 50 mg"
    assert data.active_ingredients[0].active_ingredient.name == "Demozin"
    assert data.active_ingredients[0].amount == Decimal("200")
    assert data.identifiers[0].identifier_value == "02000000000008"


def test_document_detail_read_includes_sections() -> None:
    document = OfficialDocument(
        id=uuid.uuid4(),
        product_id=uuid.uuid4(),
        document_type=DocumentType.KT,
        title="KT (kurgusal)",
        source_url="https://example.invalid/kt.pdf",
        document_version=None,
        publication_date=None,
        retrieved_at=None,
        verified_at=None,
        checksum=None,
        status=DocumentStatus.DRAFT,
        created_at=NOW,
        updated_at=NOW,
        sections=[
            DocumentSection(
                id=uuid.uuid4(),
                section_key="1",
                heading="Bölüm 1",
                content="Kurgusal içerik",
                page_number=None,
                section_order=0,
            )
        ],
    )
    data = OfficialDocumentDetailRead.model_validate(document)
    assert data.sections[0].heading == "Bölüm 1"
    assert data.document_type is DocumentType.KT
