"""PostgreSQL integration tests: model creation, relationships and database integrity.

Each test runs in a rolled-back transaction on a disposable, migrated database.
Constraint violations are asserted by constraint *name*, so every test proves which
database rule rejected the data.
"""

import uuid
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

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
from tests.fixtures.fictional_catalog import FictionalCatalog, seed_fictional_catalog

AssertViolates = Callable[[str, Callable[[], object]], None]


@pytest.fixture
def catalog(db_session: Session) -> FictionalCatalog:
    return seed_fictional_catalog(db_session)


def _product(medication: Medication, **overrides: object) -> MedicationProduct:
    values: dict[str, object] = {
        "medication": medication,
        "strength": "10 mg",
        "pharmaceutical_form": "tablet",
        "status": ProductStatus.ACTIVE,
    }
    values.update(overrides)
    return MedicationProduct(**values)


def _document(product: MedicationProduct, **overrides: object) -> OfficialDocument:
    values: dict[str, object] = {
        "product": product,
        "document_type": DocumentType.KUB,
        "title": "KÜB (kurgusal)",
        "source_url": "https://example.invalid/kurgusal/doc.pdf",
        "status": DocumentStatus.DRAFT,
    }
    values.update(overrides)
    return OfficialDocument(**values)


# --- Creation, relationships, timestamps -------------------------------------------------


def test_fictional_catalog_is_created_with_relationships(
    db_session: Session, catalog: FictionalCatalog
) -> None:
    db_session.expire_all()  # reload everything from PostgreSQL
    medication = db_session.get(Medication, catalog.kurgulin.id)
    assert medication is not None
    assert {product.strength for product in medication.products} == {
        "250 mg",
        "500 mg",
        "125 mg/5 ml",
    }
    product = db_session.get(MedicationProduct, catalog.kurgulin_500_tablet.id)
    assert product is not None
    assert product.medication.brand_name == "Kurgulin"
    assert product.identifiers[0].identifier_value == "02000000000008"
    assert {document.document_type for document in product.documents} == {
        DocumentType.KUB,
        DocumentType.KT,
    }


def test_ids_and_timestamps_are_generated_in_utc(
    db_session: Session, catalog: FictionalCatalog
) -> None:
    db_session.expire_all()
    medication = db_session.get(Medication, catalog.kurgulin.id)
    assert medication is not None
    assert isinstance(medication.id, uuid.UUID)
    assert medication.created_at.utcoffset() == timedelta(0)
    assert medication.updated_at.utcoffset() == timedelta(0)


def test_server_defaults_cover_plain_sql_inserts(db_session: Session) -> None:
    row = db_session.execute(
        text(
            "INSERT INTO active_ingredients (name, normalized_name) "
            "VALUES ('Sqlamin', 'sqlamin') RETURNING id, created_at, updated_at"
        )
    ).one()
    assert isinstance(row.id, uuid.UUID)
    assert row.created_at is not None
    assert row.updated_at is not None


def test_updated_at_changes_on_orm_update(db_session: Session, catalog: FictionalCatalog) -> None:
    medication = catalog.kurgulin
    # Move the stored value into the past so the change is observable within one transaction.
    db_session.execute(
        text("UPDATE medications SET updated_at = now() - interval '1 day' WHERE id = :id"),
        {"id": medication.id},
    )
    db_session.expire(medication)
    before = medication.updated_at

    medication.manufacturer = "Değiştirilmiş Kurgusal Üretici"
    db_session.flush()
    db_session.expire(medication)

    assert medication.updated_at > before


def test_multiple_variants_are_distinguished_by_strength_form_and_package(
    db_session: Session, catalog: FictionalCatalog
) -> None:
    medication = catalog.kurgulin
    # Same strength and form but a different package is a distinct variant.
    db_session.add(
        _product(
            medication,
            strength="500 mg",
            pharmaceutical_form="film kaplı tablet",
            package_description="30 film kaplı tablet",
        )
    )
    db_session.flush()
    count = db_session.scalar(
        select(func.count())
        .select_from(MedicationProduct)
        .where(MedicationProduct.medication_id == medication.id)
    )
    assert count == 4


def test_combination_product_keeps_official_strength_and_structured_amounts(
    db_session: Session, catalog: FictionalCatalog
) -> None:
    db_session.expire_all()
    product = db_session.get(MedicationProduct, catalog.demokombin_tablet.id)
    assert product is not None
    assert product.strength == "200 mg + 50 mg"
    amounts = {
        link.active_ingredient.name: (link.amount, link.unit) for link in product.active_ingredients
    }
    assert amounts == {"Demozin": (Decimal("200"), "mg"), "Örnekamid": (Decimal("50"), "mg")}


def test_ingredient_link_without_structured_amount_is_allowed(
    db_session: Session, catalog: FictionalCatalog
) -> None:
    # Complex strengths may not be expressible as one amount + unit; the verbatim
    # strength text on the product remains the source of truth.
    product = _product(catalog.kurgulin, strength="karmaşık kurgusal doz ifadesi")
    product.active_ingredients.append(ProductActiveIngredient(active_ingredient=catalog.demozin))
    db_session.add(product)
    db_session.flush()
    assert product.active_ingredients[0].amount is None


# --- Unique constraints ---------------------------------------------------------------------


def test_duplicate_active_ingredient_name_is_rejected(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "uq_active_ingredients_normalized_name",
        lambda: db_session.add(ActiveIngredient(name="FIKTIVOL", normalized_name="fiktivol")),
    )


def test_duplicate_brand_for_same_manufacturer_is_rejected(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "uq_medications_normalized_brand_name_manufacturer",
        lambda: db_session.add(
            Medication(
                brand_name="KURGULIN",
                normalized_brand_name="kurgulin",
                manufacturer=catalog.kurgulin.manufacturer,
            )
        ),
    )


def test_duplicate_brand_without_manufacturer_is_rejected(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    # NULLS NOT DISTINCT: two rows with the same brand and no manufacturer are duplicates.
    assert_violates(
        "uq_medications_normalized_brand_name_manufacturer",
        lambda: db_session.add(
            Medication(brand_name="Demokombin", normalized_brand_name="demokombin")
        ),
    )


def test_same_brand_for_different_manufacturer_is_allowed(
    catalog: FictionalCatalog, db_session: Session
) -> None:
    db_session.add(
        Medication(
            brand_name="Kurgulin",
            normalized_brand_name="kurgulin",
            manufacturer="Başka Kurgusal Firma",
        )
    )
    db_session.flush()


def test_duplicate_product_variant_is_rejected(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "uq_medication_products_variant",
        lambda: db_session.add(
            _product(
                catalog.kurgulin,
                strength="250 mg",
                pharmaceutical_form="film kaplı tablet",
                package_description="20 film kaplı tablet",
            )
        ),
    )


def test_duplicate_variant_without_package_is_rejected(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "uq_medication_products_variant",
        lambda: db_session.add(
            _product(catalog.demokombin, strength="200 mg + 50 mg", pharmaceutical_form="tablet")
        ),
    )


def test_duplicate_ingredient_on_one_product_is_rejected(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    # Plain SQL: the ORM identity map would already refuse a second object with this key.
    assert_violates(
        "pk_product_active_ingredients",
        lambda: db_session.execute(
            text(
                "INSERT INTO product_active_ingredients (product_id, active_ingredient_id) "
                "VALUES (:product_id, :ingredient_id)"
            ),
            {"product_id": catalog.demokombin_tablet.id, "ingredient_id": catalog.demozin.id},
        ),
    )


def test_duplicate_gtin_is_rejected_even_on_another_product(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "uq_product_identifiers_identifier_type_identifier_value",
        lambda: db_session.add(
            ProductIdentifier(
                product_id=catalog.kurgulin_250_tablet.id,
                identifier_type=IdentifierType.GTIN,
                identifier_value="02000000000008",
            )
        ),
    )


def test_duplicate_document_version_is_rejected(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "uq_official_documents_product_id_document_type_document_version",
        lambda: db_session.add(_document(catalog.kurgulin_500_tablet, document_version="1")),
    )


def test_same_file_cannot_be_stored_twice(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "uq_official_documents_product_id_document_type_checksum",
        lambda: db_session.add(
            _document(catalog.kurgulin_500_tablet, document_version="3", checksum="a" * 64)
        ),
    )


def test_only_one_current_version_per_product_and_type(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "uq_official_documents_one_current",
        lambda: db_session.add(
            _document(
                catalog.kurgulin_500_tablet,
                document_version="3",
                status=DocumentStatus.CURRENT,
                verified_at=catalog.kub_v2.verified_at,
            )
        ),
    )


def test_section_order_and_key_are_unique_per_document(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    document_id = catalog.kub_v2.id
    assert_violates(
        "uq_document_sections_document_id_section_order",
        lambda: db_session.add(
            DocumentSection(
                document_id=document_id, section_key="99", heading="H", content="C", section_order=0
            )
        ),
    )
    assert_violates(
        "uq_document_sections_document_id_section_key",
        lambda: db_session.add(
            DocumentSection(
                document_id=document_id, section_key="1", heading="H", content="C", section_order=99
            )
        ),
    )


# --- Foreign keys and delete rules ------------------------------------------------------------


def test_product_requires_existing_medication(
    db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "fk_medication_products_medication_id_medications",
        lambda: db_session.add(
            MedicationProduct(
                medication_id=uuid.uuid4(),
                strength="1 mg",
                pharmaceutical_form="tablet",
                status=ProductStatus.ACTIVE,
            )
        ),
    )


def test_ingredient_link_requires_existing_ingredient(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "fk_product_active_ingredients_active_ingredient_id",
        lambda: db_session.add(
            ProductActiveIngredient(
                product_id=catalog.kurgulin_250_tablet.id, active_ingredient_id=uuid.uuid4()
            )
        ),
    )


def test_document_requires_existing_product(
    db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "fk_official_documents_product_id_medication_products",
        lambda: db_session.add(
            OfficialDocument(
                product_id=uuid.uuid4(),
                document_type=DocumentType.KT,
                title="T",
                source_url="https://example.invalid/x.pdf",
                status=DocumentStatus.DRAFT,
            )
        ),
    )


def test_deleting_medication_with_products_is_restricted(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "fk_medication_products_medication_id_medications",
        lambda: db_session.delete(catalog.kurgulin),
    )


def test_deleting_product_with_documents_is_restricted(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "fk_official_documents_product_id_medication_products",
        lambda: db_session.delete(catalog.kurgulin_500_tablet),
    )
    # Document history is untouched.
    assert db_session.get(OfficialDocument, catalog.kub_v1.id) is not None


def test_deleting_referenced_ingredient_is_restricted(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    assert_violates(
        "fk_product_active_ingredients_active_ingredient_id",
        lambda: db_session.delete(catalog.demozin),
    )


def test_raw_sql_delete_of_medication_is_also_restricted(
    catalog: FictionalCatalog, db_session: Session, assert_violates: AssertViolates
) -> None:
    # The rule lives in the database, not only in the ORM.
    assert_violates(
        "fk_medication_products_medication_id_medications",
        lambda: db_session.execute(
            text("DELETE FROM medications WHERE id = :id"), {"id": catalog.kurgulin.id}
        ),
    )


def test_deleting_product_without_documents_removes_links_and_identifiers(
    catalog: FictionalCatalog, db_session: Session
) -> None:
    product = catalog.kurgulin_250_tablet
    db_session.add(
        ProductIdentifier(
            product=product, identifier_type=IdentifierType.GTIN, identifier_value="02000000000015"
        )
    )
    db_session.flush()
    product_id = product.id

    db_session.delete(product)
    db_session.flush()

    links = db_session.scalars(
        select(ProductActiveIngredient).where(ProductActiveIngredient.product_id == product_id)
    ).all()
    identifiers = db_session.scalars(
        select(ProductIdentifier).where(ProductIdentifier.product_id == product_id)
    ).all()
    assert links == []
    assert identifiers == []
    assert db_session.get(ActiveIngredient, catalog.fiktivol.id) is not None  # ingredient kept


def test_deleting_document_removes_its_sections(
    catalog: FictionalCatalog, db_session: Session
) -> None:
    document_id = catalog.kt_draft.id
    db_session.delete(catalog.kt_draft)
    db_session.flush()
    remaining = db_session.scalars(
        select(DocumentSection).where(DocumentSection.document_id == document_id)
    ).all()
    assert remaining == []


# --- Check constraints -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("constraint", "sql"),
    [
        (
            "ck_product_identifiers_gtin_format",
            "UPDATE product_identifiers SET identifier_value = '2000000000008'",
        ),
        (
            "ck_product_identifiers_identifier_type",
            "UPDATE product_identifiers SET identifier_type = 'ndc'",
        ),
        ("ck_medication_products_status", "UPDATE medication_products SET status = 'sold'"),
        (
            "ck_medication_products_strength_not_blank",
            "UPDATE medication_products SET strength = ' '",
        ),
        ("ck_medications_brand_name_not_blank", "UPDATE medications SET brand_name = ''"),
        (
            "ck_official_documents_document_type",
            "UPDATE official_documents SET document_type = 'PDF'",
        ),
        ("ck_official_documents_status", "UPDATE official_documents SET status = 'archived'"),
        (
            "ck_official_documents_source_url_http",
            "UPDATE official_documents SET source_url = 'ftp://example.invalid/a.pdf'",
        ),
        ("ck_official_documents_checksum_sha256", "UPDATE official_documents SET checksum = 'XYZ'"),
        (
            "ck_official_documents_current_requires_verification",
            "UPDATE official_documents SET verified_at = NULL WHERE status = 'current'",
        ),
        (
            "ck_product_active_ingredients_amount_positive",
            "UPDATE product_active_ingredients SET amount = 0",
        ),
        (
            "ck_product_active_ingredients_amount_unit_together",
            "UPDATE product_active_ingredients SET unit = NULL",
        ),
        (
            "ck_document_sections_section_order_non_negative",
            "UPDATE document_sections SET section_order = -1",
        ),
        (
            "ck_document_sections_page_number_positive",
            "UPDATE document_sections SET page_number = 0",
        ),
    ],
)
def test_check_constraints_reject_invalid_values(
    catalog: FictionalCatalog,
    db_session: Session,
    assert_violates: AssertViolates,
    constraint: str,
    sql: str,
) -> None:
    assert_violates(constraint, lambda: db_session.execute(text(sql)))
