"""PostgreSQL integration tests for the repository layer and document versioning."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import DocumentStatus, DocumentType, ProductStatus
from app.schemas.documents import OfficialDocumentCreate, OfficialDocumentDetailRead
from app.schemas.medications import (
    MedicationCreate,
    MedicationProductCreate,
    MedicationProductRead,
    ProductIdentifierCreate,
)
from app.services.medications.documents import add_document_version
from app.services.medications.identifiers import InvalidGTINError
from app.services.medications.repository import MedicationRepository, OfficialDocumentRepository
from tests.fixtures.fictional_catalog import (
    FICTIONAL_GTIN_13,
    FictionalCatalog,
    seed_fictional_catalog,
)


@pytest.fixture
def catalog(db_session: Session) -> FictionalCatalog:
    return seed_fictional_catalog(db_session)


@pytest.fixture
def medications(db_session: Session) -> MedicationRepository:
    return MedicationRepository(db_session)


@pytest.fixture
def documents(db_session: Session) -> OfficialDocumentRepository:
    return OfficialDocumentRepository(db_session)


# --- Medications and ingredients -------------------------------------------------------------


def test_create_and_get_medication(medications: MedicationRepository, db_session: Session) -> None:
    created = medications.create_medication(MedicationCreate(brand_name="  Örnekmed  "))
    db_session.expire_all()

    loaded = medications.get_medication(created.id)

    assert loaded is not None
    assert loaded.brand_name == "Örnekmed"
    assert loaded.normalized_brand_name == "ornekmed"
    assert loaded.manufacturer is None


def test_find_medications_by_brand_name_is_case_and_turkish_insensitive(
    medications: MedicationRepository, catalog: FictionalCatalog
) -> None:
    for query in ("Kurgulin", "KURGULİN", "kurgulin "):
        found = medications.find_medications_by_brand_name(query)
        assert [medication.id for medication in found] == [catalog.kurgulin.id]
    assert medications.find_medications_by_brand_name("Bilinmeyen") == []


def test_get_active_ingredient_by_name(
    medications: MedicationRepository, catalog: FictionalCatalog
) -> None:
    found = medications.get_active_ingredient_by_name("ÖRNEKAMİD")
    assert found is not None
    assert found.id == catalog.ornekamid.id
    assert medications.get_active_ingredient(catalog.demozin.id) is catalog.demozin


# --- Product variants ------------------------------------------------------------------------


def test_list_products_returns_all_variants_ordered(
    medications: MedicationRepository, catalog: FictionalCatalog, db_session: Session
) -> None:
    db_session.expire_all()
    products = medications.list_products(catalog.kurgulin.id)
    assert [(product.pharmaceutical_form, product.strength) for product in products] == [
        ("film kaplı tablet", "250 mg"),
        ("film kaplı tablet", "500 mg"),
        ("şurup", "125 mg/5 ml"),
    ]
    assert products[2].status is ProductStatus.DISCONTINUED


def test_get_product_serializes_with_multiple_ingredients(
    medications: MedicationRepository, catalog: FictionalCatalog, db_session: Session
) -> None:
    db_session.expire_all()
    product = medications.get_product(catalog.demokombin_tablet.id)
    assert product is not None

    data = MedicationProductRead.model_validate(product)

    assert data.strength == "200 mg + 50 mg"
    assert sorted(item.active_ingredient.name for item in data.active_ingredients) == [
        "Demozin",
        "Örnekamid",
    ]


# --- GTIN lookup -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "gtin", [FICTIONAL_GTIN_13, "0" + FICTIONAL_GTIN_13, f" {FICTIONAL_GTIN_13} "]
)
def test_get_product_by_gtin_accepts_gtin13_and_gtin14(
    gtin: str, medications: MedicationRepository, catalog: FictionalCatalog
) -> None:
    product = medications.get_product_by_gtin(gtin)
    assert product is not None
    assert product.id == catalog.kurgulin_500_tablet.id
    assert product.medication.brand_name == "Kurgulin"


def test_get_product_by_unknown_gtin_returns_none(
    medications: MedicationRepository, catalog: FictionalCatalog
) -> None:
    assert medications.get_product_by_gtin("2000000000022") is None


def test_get_product_by_invalid_gtin_raises(medications: MedicationRepository) -> None:
    with pytest.raises(InvalidGTINError):
        medications.get_product_by_gtin("2000000000009")


def test_add_identifier_rejects_duplicate_gtin(
    medications: MedicationRepository, catalog: FictionalCatalog, db_session: Session
) -> None:
    with pytest.raises(IntegrityError), db_session.begin_nested():
        medications.add_identifier(
            catalog.kurgulin_250_tablet.id,
            ProductIdentifierCreate(identifier_value=FICTIONAL_GTIN_13),
        )


def test_create_product_with_identifier_is_found_by_gtin(
    medications: MedicationRepository, db_session: Session
) -> None:
    medication = medications.create_medication(MedicationCreate(brand_name="Örnekmed"))
    product = medications.create_product(
        medication.id,
        MedicationProductCreate(
            strength="5 mg",
            pharmaceutical_form="tablet",
            status=ProductStatus.ACTIVE,
            identifiers=[ProductIdentifierCreate(identifier_value="2000000000039")],
        ),
    )
    found = medications.get_product_by_gtin("02000000000039")
    assert found is not None
    assert found.id == product.id


# --- Official documents ------------------------------------------------------------------------


def test_document_versions_are_preserved_not_overwritten(
    documents: OfficialDocumentRepository, catalog: FictionalCatalog, db_session: Session
) -> None:
    db_session.expire_all()
    versions = documents.list_versions(catalog.kurgulin_500_tablet.id, DocumentType.KUB)

    assert [(doc.document_version, doc.status) for doc in versions] == [
        ("2", DocumentStatus.CURRENT),
        ("1", DocumentStatus.SUPERSEDED),
    ]
    old = versions[1]
    # The superseded version keeps its own metadata and content.
    assert old.source_url.endswith("kurgulin-500-kub-v1.pdf")
    assert old.publication_date == date(2024, 1, 10)
    assert len(documents.list_sections(old.id)) == 2


def test_publication_and_verification_dates_are_stored_separately(
    documents: OfficialDocumentRepository, catalog: FictionalCatalog, db_session: Session
) -> None:
    db_session.expire_all()
    document = documents.get(catalog.kub_v2.id)
    assert document is not None
    assert document.publication_date == date(2025, 3, 1)
    assert document.retrieved_at == datetime(2025, 3, 4, 9, 0, tzinfo=UTC)
    assert document.verified_at == datetime(2025, 3, 5, 9, 0, tzinfo=UTC)


def test_get_current_document(
    documents: OfficialDocumentRepository, catalog: FictionalCatalog
) -> None:
    current = documents.get_current(catalog.kurgulin_500_tablet.id, DocumentType.KUB)
    assert current is not None
    assert current.id == catalog.kub_v2.id
    # A draft is never reported as current.
    assert documents.get_current(catalog.kurgulin_500_tablet.id, DocumentType.KT) is None


def test_adding_new_current_version_supersedes_previous(
    documents: OfficialDocumentRepository, catalog: FictionalCatalog, db_session: Session
) -> None:
    product_id = catalog.kurgulin_500_tablet.id
    v3 = add_document_version(
        documents,
        product_id,
        OfficialDocumentCreate(
            document_type=DocumentType.KUB,
            title="Kurgulin KÜB v3 (kurgusal)",
            source_url="https://example.invalid/kurgusal/kurgulin-500-kub-v3.pdf",
            document_version="3",
            verified_at=datetime(2026, 1, 1, tzinfo=UTC),
            status=DocumentStatus.CURRENT,
        ),
    )
    db_session.expire_all()

    statuses = {
        doc.document_version: doc.status
        for doc in documents.list_versions(product_id, DocumentType.KUB)
    }
    assert statuses == {
        "1": DocumentStatus.SUPERSEDED,
        "2": DocumentStatus.SUPERSEDED,
        "3": DocumentStatus.CURRENT,
    }
    current = documents.get_current(product_id, DocumentType.KUB)
    assert current is not None
    assert current.id == v3.id


def test_adding_draft_version_keeps_current_version(
    documents: OfficialDocumentRepository, catalog: FictionalCatalog
) -> None:
    product_id = catalog.kurgulin_500_tablet.id
    add_document_version(
        documents,
        product_id,
        OfficialDocumentCreate(
            document_type=DocumentType.KUB,
            title="Kurgulin KÜB taslak (kurgusal)",
            source_url="https://example.invalid/kurgusal/kurgulin-500-kub-draft.pdf",
        ),
    )
    current = documents.get_current(product_id, DocumentType.KUB)
    assert current is not None
    assert current.id == catalog.kub_v2.id


def test_sections_are_returned_in_section_order(
    documents: OfficialDocumentRepository, catalog: FictionalCatalog, db_session: Session
) -> None:
    db_session.expire_all()
    # v2 sections were inserted in reverse order on purpose.
    sections = documents.list_sections(catalog.kub_v2.id)
    assert [section.section_order for section in sections] == [0, 1, 2]
    assert [section.section_key for section in sections] == ["1", "2", "3"]

    document = documents.get(catalog.kub_v2.id, with_sections=True)
    assert document is not None
    assert [section.section_order for section in document.sections] == [0, 1, 2]


def test_document_detail_read_from_repository(
    documents: OfficialDocumentRepository, catalog: FictionalCatalog, db_session: Session
) -> None:
    db_session.expire_all()
    document = documents.get(catalog.kub_v2.id, with_sections=True)
    data = OfficialDocumentDetailRead.model_validate(document)
    assert data.document_type is DocumentType.KUB
    assert data.status is DocumentStatus.CURRENT
    assert len(data.sections) == 3
    assert data.sections[0].page_number == 1
