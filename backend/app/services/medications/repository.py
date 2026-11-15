"""Database access for the medication catalogue and official documents.

Repositories only read and write rows. They ``flush()`` so that database errors (e.g.
``IntegrityError`` for a duplicate GTIN) surface immediately and generated values are
available, but they never ``commit()``: the caller owns the transaction boundary.
Business rules (such as how document versions replace each other) live in services.
"""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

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
)
from app.schemas.documents import OfficialDocumentCreate
from app.schemas.medications import (
    ActiveIngredientCreate,
    MedicationCreate,
    MedicationProductCreate,
    ProductIdentifierCreate,
)
from app.services.medications.identifiers import normalize_gtin
from app.services.medications.normalization import normalize_name

# Eager-load everything MedicationProductRead needs, avoiding N+1 lazy loads.
_PRODUCT_DETAILS = (
    selectinload(MedicationProduct.active_ingredients).selectinload(
        ProductActiveIngredient.active_ingredient
    ),
    selectinload(MedicationProduct.identifiers),
)


class MedicationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- Active ingredients ---------------------------------------------------------------

    def create_active_ingredient(self, data: ActiveIngredientCreate) -> ActiveIngredient:
        ingredient = ActiveIngredient(name=data.name, normalized_name=normalize_name(data.name))
        self.session.add(ingredient)
        self.session.flush()
        return ingredient

    def get_active_ingredient(self, ingredient_id: uuid.UUID) -> ActiveIngredient | None:
        return self.session.get(ActiveIngredient, ingredient_id)

    def get_active_ingredient_by_name(self, name: str) -> ActiveIngredient | None:
        statement = select(ActiveIngredient).where(
            ActiveIngredient.normalized_name == normalize_name(name)
        )
        return self.session.scalars(statement).one_or_none()

    # --- Medications ----------------------------------------------------------------------

    def create_medication(self, data: MedicationCreate) -> Medication:
        medication = Medication(
            brand_name=data.brand_name,
            normalized_brand_name=normalize_name(data.brand_name),
            manufacturer=data.manufacturer,
        )
        self.session.add(medication)
        self.session.flush()
        return medication

    def get_medication(self, medication_id: uuid.UUID) -> Medication | None:
        return self.session.get(Medication, medication_id)

    def find_medications_by_brand_name(self, brand_name: str) -> list[Medication]:
        """Exact match on the normalized brand name (case/Turkish-character insensitive)."""
        statement = (
            select(Medication)
            .where(Medication.normalized_brand_name == normalize_name(brand_name))
            .order_by(Medication.manufacturer.nulls_last())
        )
        return list(self.session.scalars(statement))

    # --- Products -------------------------------------------------------------------------

    def create_product(
        self, medication_id: uuid.UUID, data: MedicationProductCreate
    ) -> MedicationProduct:
        product = MedicationProduct(
            medication_id=medication_id,
            strength=data.strength,
            pharmaceutical_form=data.pharmaceutical_form,
            package_description=data.package_description,
            status=data.status,
            active_ingredients=[
                ProductActiveIngredient(
                    active_ingredient_id=item.active_ingredient_id,
                    amount=item.amount,
                    unit=item.unit,
                    concentration_basis=item.concentration_basis,
                )
                for item in data.active_ingredients
            ],
            identifiers=[
                ProductIdentifier(
                    identifier_type=item.identifier_type, identifier_value=item.identifier_value
                )
                for item in data.identifiers
            ],
        )
        self.session.add(product)
        self.session.flush()
        return product

    def get_product(self, product_id: uuid.UUID) -> MedicationProduct | None:
        statement = (
            select(MedicationProduct)
            .where(MedicationProduct.id == product_id)
            .options(*_PRODUCT_DETAILS)
        )
        return self.session.scalars(statement).one_or_none()

    def list_products(self, medication_id: uuid.UUID) -> list[MedicationProduct]:
        """All variants of a medication, ordered by form and strength."""
        statement = (
            select(MedicationProduct)
            .where(MedicationProduct.medication_id == medication_id)
            .options(*_PRODUCT_DETAILS)
            .order_by(
                MedicationProduct.pharmaceutical_form,
                MedicationProduct.strength,
                MedicationProduct.package_description.nulls_first(),
            )
        )
        return list(self.session.scalars(statement))

    def add_identifier(
        self, product_id: uuid.UUID, data: ProductIdentifierCreate
    ) -> ProductIdentifier:
        identifier = ProductIdentifier(
            product_id=product_id,
            identifier_type=data.identifier_type,
            identifier_value=data.identifier_value,
        )
        self.session.add(identifier)
        self.session.flush()
        return identifier

    def get_product_by_gtin(self, gtin: str) -> MedicationProduct | None:
        """Look up a product by GTIN-8/12/13/14. Raises InvalidGTINError for bad input."""
        statement = (
            select(MedicationProduct)
            .join(MedicationProduct.identifiers)
            .where(
                ProductIdentifier.identifier_type == IdentifierType.GTIN,
                ProductIdentifier.identifier_value == normalize_gtin(gtin),
            )
            .options(*_PRODUCT_DETAILS)
        )
        return self.session.scalars(statement).one_or_none()


class OfficialDocumentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, product_id: uuid.UUID, data: OfficialDocumentCreate) -> OfficialDocument:
        """Insert one document version together with its sections."""
        document = OfficialDocument(
            product_id=product_id,
            document_type=data.document_type,
            title=data.title,
            source_url=data.source_url,
            document_version=data.document_version,
            publication_date=data.publication_date,
            retrieved_at=data.retrieved_at,
            verified_at=data.verified_at,
            checksum=data.checksum,
            status=data.status,
            sections=[
                DocumentSection(
                    section_key=section.section_key,
                    heading=section.heading,
                    content=section.content,
                    page_number=section.page_number,
                    section_order=section.section_order,
                )
                for section in data.sections
            ],
        )
        self.session.add(document)
        self.session.flush()
        return document

    def get(
        self, document_id: uuid.UUID, *, with_sections: bool = False
    ) -> OfficialDocument | None:
        statement = select(OfficialDocument).where(OfficialDocument.id == document_id)
        if with_sections:
            statement = statement.options(selectinload(OfficialDocument.sections))
        return self.session.scalars(statement).one_or_none()

    def list_versions(
        self, product_id: uuid.UUID, document_type: DocumentType | None = None
    ) -> list[OfficialDocument]:
        """All stored versions (metadata only), newest publication first."""
        statement = select(OfficialDocument).where(OfficialDocument.product_id == product_id)
        if document_type is not None:
            statement = statement.where(OfficialDocument.document_type == document_type)
        statement = statement.order_by(
            OfficialDocument.document_type,
            OfficialDocument.publication_date.desc().nulls_last(),
            OfficialDocument.created_at.desc(),
        )
        return list(self.session.scalars(statement))

    def get_current(
        self, product_id: uuid.UUID, document_type: DocumentType
    ) -> OfficialDocument | None:
        statement = select(OfficialDocument).where(
            OfficialDocument.product_id == product_id,
            OfficialDocument.document_type == document_type,
            OfficialDocument.status == DocumentStatus.CURRENT,
        )
        return self.session.scalars(statement).one_or_none()

    def list_sections(self, document_id: uuid.UUID) -> list[DocumentSection]:
        statement = (
            select(DocumentSection)
            .where(DocumentSection.document_id == document_id)
            .order_by(DocumentSection.section_order)
        )
        return list(self.session.scalars(statement))

    def mark_current_as_superseded(self, product_id: uuid.UUID, document_type: DocumentType) -> int:
        """Set the current version (if any) to superseded. Returns the number of rows changed."""
        statement = (
            update(OfficialDocument)
            .where(
                OfficialDocument.product_id == product_id,
                OfficialDocument.document_type == document_type,
                OfficialDocument.status == DocumentStatus.CURRENT,
            )
            .values(status=DocumentStatus.SUPERSEDED, updated_at=func.now())
        )
        result = self.session.execute(statement)
        return result.rowcount
