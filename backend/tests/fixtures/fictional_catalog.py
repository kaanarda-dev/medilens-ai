"""EXPLICITLY FICTIONAL medication records — for automated tests only.

Every brand, manufacturer, ingredient, document and text below is invented. None of it
describes a real medicine, a real regulatory approval or a real official document:

- Names are made up ("Kurgulin", "Demokombin", "Fiktivol", ...).
- GTINs use the GS1 restricted-circulation prefix "20", which is never assigned to
  products in open trade, so they cannot collide with a real medication barcode.
- Source URLs use the reserved ``.invalid`` top-level domain (RFC 2606).
- Section contents carry no medical claims.

This module lives under ``tests/`` and is never imported by the application, so these
records are never inserted into a production database.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import (
    ActiveIngredient,
    DocumentStatus,
    DocumentType,
    Medication,
    MedicationProduct,
    OfficialDocument,
    ProductStatus,
)
from app.schemas.documents import DocumentSectionCreate, OfficialDocumentCreate
from app.schemas.medications import (
    ActiveIngredientCreate,
    MedicationCreate,
    MedicationProductCreate,
    ProductIdentifierCreate,
    ProductIngredientCreate,
)
from app.services.medications.documents import add_document_version
from app.services.medications.repository import MedicationRepository, OfficialDocumentRepository

FICTIONAL_MANUFACTURER = "Kurgusal İlaç Laboratuvarları (fictional)"
FICTIONAL_GTIN_13 = "2000000000008"  # restricted-circulation prefix, valid check digit
FICTIONAL_GTIN_13_SECOND = "2000000000015"
FICTIONAL_TEXT = "KURGUSAL TEST İÇERİĞİDİR. Gerçek bir ilaca veya belgeye ait değildir."


@dataclass
class FictionalCatalog:
    fiktivol: ActiveIngredient
    demozin: ActiveIngredient
    ornekamid: ActiveIngredient
    kurgulin: Medication
    kurgulin_250_tablet: MedicationProduct
    kurgulin_500_tablet: MedicationProduct
    kurgulin_syrup: MedicationProduct
    demokombin: Medication
    demokombin_tablet: MedicationProduct
    kub_v1: OfficialDocument
    kub_v2: OfficialDocument
    kt_draft: OfficialDocument


def _sections(prefix: str, count: int) -> list[DocumentSectionCreate]:
    return [
        DocumentSectionCreate(
            section_key=f"{index + 1}",
            heading=f"{prefix} — Bölüm {index + 1} (kurgusal)",
            content=FICTIONAL_TEXT,
            page_number=index + 1,
            section_order=index,
        )
        for index in range(count)
    ]


def seed_fictional_catalog(session: Session) -> FictionalCatalog:
    """Insert the fictional catalogue using the repository layer. Does not commit."""
    medications = MedicationRepository(session)
    documents = OfficialDocumentRepository(session)

    fiktivol = medications.create_active_ingredient(ActiveIngredientCreate(name="Fiktivol"))
    demozin = medications.create_active_ingredient(ActiveIngredientCreate(name="Demozin"))
    ornekamid = medications.create_active_ingredient(ActiveIngredientCreate(name="Örnekamid"))

    # One brand with several variants (different strengths and forms).
    kurgulin = medications.create_medication(
        MedicationCreate(brand_name="Kurgulin", manufacturer=FICTIONAL_MANUFACTURER)
    )
    kurgulin_250 = medications.create_product(
        kurgulin.id,
        MedicationProductCreate(
            strength="250 mg",
            pharmaceutical_form="film kaplı tablet",
            package_description="20 film kaplı tablet",
            status=ProductStatus.ACTIVE,
            active_ingredients=[
                ProductIngredientCreate(
                    active_ingredient_id=fiktivol.id,
                    amount=Decimal("250"),
                    unit="mg",
                    concentration_basis="1 film kaplı tablet",
                )
            ],
        ),
    )
    kurgulin_500 = medications.create_product(
        kurgulin.id,
        MedicationProductCreate(
            strength="500 mg",
            pharmaceutical_form="film kaplı tablet",
            package_description="20 film kaplı tablet",
            status=ProductStatus.ACTIVE,
            active_ingredients=[
                ProductIngredientCreate(
                    active_ingredient_id=fiktivol.id,
                    amount=Decimal("500"),
                    unit="mg",
                    concentration_basis="1 film kaplı tablet",
                )
            ],
            identifiers=[ProductIdentifierCreate(identifier_value=FICTIONAL_GTIN_13)],
        ),
    )
    kurgulin_syrup = medications.create_product(
        kurgulin.id,
        MedicationProductCreate(
            strength="125 mg/5 ml",
            pharmaceutical_form="şurup",
            package_description="100 ml şişe",
            status=ProductStatus.DISCONTINUED,
            active_ingredients=[
                ProductIngredientCreate(
                    active_ingredient_id=fiktivol.id,
                    amount=Decimal("125"),
                    unit="mg",
                    concentration_basis="5 ml",
                )
            ],
        ),
    )

    # A combination product: the official strength text is preserved verbatim while the
    # structured amounts are stored per ingredient.
    demokombin = medications.create_medication(MedicationCreate(brand_name="Demokombin"))
    demokombin_tablet = medications.create_product(
        demokombin.id,
        MedicationProductCreate(
            strength="200 mg + 50 mg",
            pharmaceutical_form="tablet",
            status=ProductStatus.ACTIVE,
            active_ingredients=[
                ProductIngredientCreate(
                    active_ingredient_id=demozin.id,
                    amount=Decimal("200"),
                    unit="mg",
                    concentration_basis="1 tablet",
                ),
                ProductIngredientCreate(
                    active_ingredient_id=ornekamid.id,
                    amount=Decimal("50"),
                    unit="mg",
                    concentration_basis="1 tablet",
                ),
            ],
        ),
    )

    # Several document versions for one product: v1 becomes superseded when v2 is added.
    kub_v1 = add_document_version(
        documents,
        kurgulin_500.id,
        OfficialDocumentCreate(
            document_type=DocumentType.KUB,
            title="Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
            source_url="https://example.invalid/kurgusal/kurgulin-500-kub-v1.pdf",
            document_version="1",
            publication_date=date(2024, 1, 10),
            retrieved_at=datetime(2024, 2, 1, 9, 0, tzinfo=UTC),
            verified_at=datetime(2024, 2, 2, 9, 0, tzinfo=UTC),
            checksum="a" * 64,
            status=DocumentStatus.CURRENT,
            sections=_sections("KÜB v1", 2),
        ),
    )
    kub_v2 = add_document_version(
        documents,
        kurgulin_500.id,
        OfficialDocumentCreate(
            document_type=DocumentType.KUB,
            title="Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
            source_url="https://example.invalid/kurgusal/kurgulin-500-kub-v2.pdf",
            document_version="2",
            publication_date=date(2025, 3, 1),
            retrieved_at=datetime(2025, 3, 4, 9, 0, tzinfo=UTC),
            verified_at=datetime(2025, 3, 5, 9, 0, tzinfo=UTC),
            checksum="b" * 64,
            status=DocumentStatus.CURRENT,
            # Deliberately given out of order to verify ordering by section_order.
            sections=list(reversed(_sections("KÜB v2", 3))),
        ),
    )
    kt_draft = add_document_version(
        documents,
        kurgulin_500.id,
        OfficialDocumentCreate(
            document_type=DocumentType.KT,
            title="Kurgulin 500 mg Film Kaplı Tablet KT (kurgusal)",
            source_url="https://example.invalid/kurgusal/kurgulin-500-kt-v1.pdf",
            document_version="1",
            status=DocumentStatus.DRAFT,
            sections=_sections("KT", 1),
        ),
    )

    return FictionalCatalog(
        fiktivol=fiktivol,
        demozin=demozin,
        ornekamid=ornekamid,
        kurgulin=kurgulin,
        kurgulin_250_tablet=kurgulin_250,
        kurgulin_500_tablet=kurgulin_500,
        kurgulin_syrup=kurgulin_syrup,
        demokombin=demokombin,
        demokombin_tablet=demokombin_tablet,
        kub_v1=kub_v1,
        kub_v2=kub_v2,
        kt_draft=kt_draft,
    )


@dataclass
class ApiCases:
    """Additional fictional records used by the public API tests."""

    sifalin: Medication  # Turkish letters in the brand; ingredient contains "kurgu"
    kurgu_percent: Medication  # literal "%" in the brand (LIKE escaping)
    ciftli: Medication  # two ingredients sharing the substring "ortak" (no duplicates)
    ciftli_tablet: MedicationProduct
    ciftli_syrup: MedicationProduct
    public_kub_250: OfficialDocument  # verified current → public
    unverified_superseded_kub_250: OfficialDocument  # superseded without verified_at → hidden
    withdrawn_kt_250: OfficialDocument  # withdrawn (verified) → hidden


def seed_api_cases(session: Session, catalog: FictionalCatalog) -> ApiCases:
    """Insert extra fictional search and visibility cases. Does not commit."""
    medications = MedicationRepository(session)
    documents = OfficialDocumentRepository(session)

    kurgulamin = medications.create_active_ingredient(ActiveIngredientCreate(name="Kurgulamin"))
    ortakazol = medications.create_active_ingredient(ActiveIngredientCreate(name="Ortakazol"))
    ortakamin = medications.create_active_ingredient(ActiveIngredientCreate(name="Ortakamin"))

    sifalin = medications.create_medication(MedicationCreate(brand_name="Şifalin"))
    medications.create_product(
        sifalin.id,
        MedicationProductCreate(
            strength="%2",
            pharmaceutical_form="krem",
            status=ProductStatus.ACTIVE,
            active_ingredients=[ProductIngredientCreate(active_ingredient_id=kurgulamin.id)],
        ),
    )
    kurgu_percent = medications.create_medication(MedicationCreate(brand_name="Kurgu%Test"))

    ciftli = medications.create_medication(MedicationCreate(brand_name="Çiftli"))
    both = [
        ProductIngredientCreate(active_ingredient_id=ortakazol.id),
        ProductIngredientCreate(active_ingredient_id=ortakamin.id),
    ]
    ciftli_tablet = medications.create_product(
        ciftli.id,
        MedicationProductCreate(
            strength="10 mg + 5 mg",
            pharmaceutical_form="tablet",
            status=ProductStatus.ACTIVE,
            active_ingredients=both,
        ),
    )
    ciftli_syrup = medications.create_product(
        ciftli.id,
        MedicationProductCreate(
            strength="10 mg/5 ml + 5 mg/5 ml",
            pharmaceutical_form="şurup",
            status=ProductStatus.ACTIVE,
            active_ingredients=both,
        ),
    )

    product_id = catalog.kurgulin_250_tablet.id
    public_kub = add_document_version(
        documents,
        product_id,
        OfficialDocumentCreate(
            document_type=DocumentType.KUB,
            title="Kurgulin 250 mg KÜB (kurgusal)",
            source_url="https://example.invalid/kurgusal/kurgulin-250-kub-v1.pdf",
            document_version="1",
            publication_date=date(2025, 6, 1),
            verified_at=datetime(2025, 6, 2, 9, 0, tzinfo=UTC),
            status=DocumentStatus.CURRENT,
            sections=_sections("Kurgulin 250 KÜB", 1),
        ),
    )
    # Inserted directly (bypassing the versioning service) to model inconsistent data:
    # a superseded version that was never verified must not become public.
    unverified = documents.add(
        product_id,
        OfficialDocumentCreate(
            document_type=DocumentType.KUB,
            title="Kurgulin 250 mg KÜB eski taslak (kurgusal)",
            source_url="https://example.invalid/kurgusal/kurgulin-250-kub-v0.pdf",
            document_version="0",
            publication_date=date(2024, 6, 1),
            status=DocumentStatus.SUPERSEDED,
            sections=_sections("Doğrulanmamış", 1),
        ),
    )
    withdrawn = documents.add(
        product_id,
        OfficialDocumentCreate(
            document_type=DocumentType.KT,
            title="Kurgulin 250 mg KT geri çekilmiş (kurgusal)",
            source_url="https://example.invalid/kurgusal/kurgulin-250-kt-v1.pdf",
            document_version="1",
            verified_at=datetime(2025, 1, 1, 9, 0, tzinfo=UTC),
            status=DocumentStatus.WITHDRAWN,
            sections=_sections("Geri çekilmiş", 1),
        ),
    )

    return ApiCases(
        sifalin=sifalin,
        kurgu_percent=kurgu_percent,
        ciftli=ciftli,
        ciftli_tablet=ciftli_tablet,
        ciftli_syrup=ciftli_syrup,
        public_kub_250=public_kub,
        unverified_superseded_kub_250=unverified,
        withdrawn_kt_250=withdrawn,
    )
