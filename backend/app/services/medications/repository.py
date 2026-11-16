"""Database access for the medication catalogue and official documents.

Repositories only read and write rows. They ``flush()`` so that database errors (e.g.
``IntegrityError`` for a duplicate GTIN) surface immediately and generated values are
available, but they never ``commit()``: the caller owns the transaction boundary.
Business rules (such as how document versions replace each other) live in services.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import case, exists, func, or_, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import (
    ActiveIngredient,
    AuditAction,
    DocumentAuditEvent,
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

# Eager-load everything a product detail view needs, avoiding N+1 lazy loads:
# the brand (many-to-one join), ingredient links + ingredients and identifiers (IN queries).
_PRODUCT_DETAILS = (
    joinedload(MedicationProduct.medication),
    selectinload(MedicationProduct.active_ingredients).selectinload(
        ProductActiveIngredient.active_ingredient
    ),
    selectinload(MedicationProduct.identifiers),
)

# Deterministic variant ordering used everywhere products are listed.
_PRODUCT_ORDER = (
    MedicationProduct.pharmaceutical_form,
    MedicationProduct.strength,
    MedicationProduct.package_description.nulls_first(),
    MedicationProduct.id,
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

    def get_medication_with_products(self, medication_id: uuid.UUID) -> Medication | None:
        """A medication with its variants and their ingredients, in a fixed number of queries."""
        statement = (
            select(Medication)
            .where(Medication.id == medication_id)
            .options(
                selectinload(Medication.products)
                .selectinload(MedicationProduct.active_ingredients)
                .selectinload(ProductActiveIngredient.active_ingredient)
            )
        )
        return self.session.scalars(statement).one_or_none()

    def search_medications(
        self, term: str | None, *, limit: int, offset: int
    ) -> tuple[list[Medication], int]:
        """Partial, normalized search over brand names and active ingredient names.

        Returns one page of medications and the total number of matches. A medication is
        returned at most once even if several of its ingredients match (EXISTS, not JOIN).
        Ordering is deterministic: exact brand match, brand prefix, brand substring,
        ingredient-only match; then brand name, manufacturer and id as tie-breakers.
        User input is only ever bound as a parameter; LIKE wildcards in it are escaped.
        """
        statement = select(Medication)
        ordering = []
        key = normalize_name(term) if term else ""
        if key:
            brand_contains = Medication.normalized_brand_name.contains(key, autoescape=True)
            ingredient_contains = (
                exists()
                .where(
                    MedicationProduct.medication_id == Medication.id,
                    ProductActiveIngredient.product_id == MedicationProduct.id,
                    ActiveIngredient.id == ProductActiveIngredient.active_ingredient_id,
                    ActiveIngredient.normalized_name.contains(key, autoescape=True),
                )
                .correlate(Medication)
            )
            statement = statement.where(or_(brand_contains, ingredient_contains))
            ordering.append(
                case(
                    (Medication.normalized_brand_name == key, 0),
                    (Medication.normalized_brand_name.startswith(key, autoescape=True), 1),
                    (brand_contains, 2),
                    else_=3,
                )
            )

        counted = statement.with_only_columns(Medication.id).subquery()
        total = self.session.scalar(select(func.count()).select_from(counted))
        page = statement.order_by(
            *ordering,
            Medication.normalized_brand_name,
            Medication.manufacturer.nulls_last(),
            Medication.id,
        )
        items = list(self.session.scalars(page.limit(limit).offset(offset)))
        return items, total or 0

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

    def product_exists(self, product_id: uuid.UUID) -> bool:
        statement = select(exists().where(MedicationProduct.id == product_id))
        return bool(self.session.scalar(statement))

    def list_products(self, medication_id: uuid.UUID) -> list[MedicationProduct]:
        """All variants of a medication, ordered by form and strength."""
        statement = (
            select(MedicationProduct)
            .where(MedicationProduct.medication_id == medication_id)
            .options(*_PRODUCT_DETAILS)
            .order_by(*_PRODUCT_ORDER)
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

    def find_products_by_names(
        self, normalized_names: Collection[str], *, limit: int
    ) -> list[MedicationProduct]:
        """Products whose brand, or one of whose active ingredients, has exactly one of the
        given *normalized* names (used by photo recognition; exact matches only).

        Returns at most ``limit`` products in deterministic order. Names are bound as
        parameters.
        """
        if not normalized_names:
            return []
        names = list(normalized_names)
        brand_match = MedicationProduct.medication_id.in_(
            select(Medication.id).where(Medication.normalized_brand_name.in_(names))
        )
        ingredient_match = MedicationProduct.id.in_(
            select(ProductActiveIngredient.product_id)
            .join(ActiveIngredient)
            .where(ActiveIngredient.normalized_name.in_(names))
        )
        statement = (
            select(MedicationProduct)
            .join(MedicationProduct.medication)
            .where(or_(brand_match, ingredient_match))
            .options(*_PRODUCT_DETAILS)
            .order_by(Medication.normalized_brand_name, *_PRODUCT_ORDER)
            .limit(limit)
        )
        return list(self.session.scalars(statement).unique())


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
        self,
        document_id: uuid.UUID,
        *,
        with_sections: bool = False,
        for_update: bool = False,
    ) -> OfficialDocument | None:
        statement = select(OfficialDocument).where(OfficialDocument.id == document_id)
        if with_sections:
            statement = statement.options(selectinload(OfficialDocument.sections))
        if for_update:
            # Row lock: serializes concurrent review / publication of the same document.
            statement = statement.with_for_update(of=OfficialDocument)
        return self.session.scalars(statement).one_or_none()

    def find_by_checksum(self, checksum: str) -> list[OfficialDocument]:
        statement = (
            select(OfficialDocument)
            .where(OfficialDocument.checksum == checksum)
            .order_by(OfficialDocument.created_at, OfficialDocument.id)
        )
        return list(self.session.scalars(statement))

    def list_documents(
        self,
        *,
        product_id: uuid.UUID | None = None,
        status: DocumentStatus | None = None,
        limit: int = 50,
    ) -> list[OfficialDocument]:
        """All documents (any status), newest first. For administrative use only."""
        statement = select(OfficialDocument)
        if product_id is not None:
            statement = statement.where(OfficialDocument.product_id == product_id)
        if status is not None:
            statement = statement.where(OfficialDocument.status == status)
        statement = statement.order_by(
            OfficialDocument.created_at.desc(), OfficialDocument.id
        ).limit(limit)
        return list(self.session.scalars(statement))

    def add_audit_event(
        self,
        document_id: uuid.UUID,
        action: AuditAction,
        actor: str,
        details: dict | None = None,
    ) -> DocumentAuditEvent:
        event = DocumentAuditEvent(
            document_id=document_id, action=action, actor=actor, details=details or {}
        )
        self.session.add(event)
        self.session.flush()
        return event

    def list_audit_events(self, document_id: uuid.UUID) -> list[DocumentAuditEvent]:
        statement = (
            select(DocumentAuditEvent)
            .where(DocumentAuditEvent.document_id == document_id)
            .order_by(DocumentAuditEvent.id)
        )
        return list(self.session.scalars(statement))

    def list_versions(
        self,
        product_id: uuid.UUID,
        document_type: DocumentType | None = None,
        *,
        statuses: Collection[DocumentStatus] | None = None,
        verified_only: bool = False,
    ) -> list[OfficialDocument]:
        """Stored versions (metadata only), optionally filtered by status / verification.

        Per document type: the current version first, then newest publication first, with
        creation time and id as deterministic tie-breakers.
        """
        statement = select(OfficialDocument).where(OfficialDocument.product_id == product_id)
        if document_type is not None:
            statement = statement.where(OfficialDocument.document_type == document_type)
        if statuses is not None:
            statement = statement.where(OfficialDocument.status.in_(list(statuses)))
        if verified_only:
            statement = statement.where(OfficialDocument.verified_at.is_not(None))
        statement = statement.order_by(
            OfficialDocument.document_type,
            case((OfficialDocument.status == DocumentStatus.CURRENT, 0), else_=1),
            OfficialDocument.publication_date.desc().nulls_last(),
            OfficialDocument.created_at.desc(),
            OfficialDocument.id,
        )
        return list(self.session.scalars(statement))

    def get_current(
        self, product_id: uuid.UUID, document_type: DocumentType, *, for_update: bool = False
    ) -> OfficialDocument | None:
        statement = select(OfficialDocument).where(
            OfficialDocument.product_id == product_id,
            OfficialDocument.document_type == document_type,
            OfficialDocument.status == DocumentStatus.CURRENT,
        )
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalars(statement).one_or_none()

    def list_sections(self, document_id: uuid.UUID) -> list[DocumentSection]:
        statement = (
            select(DocumentSection)
            .where(DocumentSection.document_id == document_id)
            .order_by(DocumentSection.section_order, DocumentSection.id)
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
