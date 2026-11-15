"""Read-only catalogue use cases behind the public medication API.

Combines repository queries with the public document visibility policy. Functions return
ORM objects (or ``None`` when something does not exist / is not public); HTTP concerns
such as status codes and response schemas belong to the API layer.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import (
    DocumentSection,
    DocumentType,
    Medication,
    MedicationProduct,
    OfficialDocument,
)
from app.services.medications.repository import MedicationRepository, OfficialDocumentRepository
from app.services.medications.visibility import PUBLIC_DOCUMENT_STATUSES, is_publicly_visible


@dataclass(frozen=True)
class SearchPage:
    items: list[Medication]
    total: int


@dataclass(frozen=True)
class ProductWithDocuments:
    product: MedicationProduct
    documents: list[OfficialDocument]


@dataclass(frozen=True)
class PublicDocumentSections:
    document: OfficialDocument
    sections: list[DocumentSection]


class MedicationCatalog:
    def __init__(self, session: Session) -> None:
        self._medications = MedicationRepository(session)
        self._documents = OfficialDocumentRepository(session)

    def search(self, query: str | None, *, limit: int, offset: int) -> SearchPage:
        items, total = self._medications.search_medications(query, limit=limit, offset=offset)
        return SearchPage(items=items, total=total)

    def get_medication(self, medication_id: uuid.UUID) -> Medication | None:
        return self._medications.get_medication_with_products(medication_id)

    def get_product(self, product_id: uuid.UUID) -> ProductWithDocuments | None:
        product = self._medications.get_product(product_id)
        return self._with_public_documents(product) if product else None

    def get_product_by_gtin(self, gtin: str) -> ProductWithDocuments | None:
        """``gtin`` must already be validated; see ``identifiers.normalize_gtin``."""
        product = self._medications.get_product_by_gtin(gtin)
        return self._with_public_documents(product) if product else None

    def list_public_documents(
        self, product_id: uuid.UUID, document_type: DocumentType | None = None
    ) -> list[OfficialDocument] | None:
        """Public document versions of a product, or None if the product does not exist."""
        if not self._medications.product_exists(product_id):
            return None
        return self._public_versions(product_id, document_type)

    def get_public_document_sections(self, document_id: uuid.UUID) -> PublicDocumentSections | None:
        """Sections of a public document; None if the document is missing or not public."""
        document = self._documents.get(document_id)
        if document is None or not is_publicly_visible(document):
            return None
        return PublicDocumentSections(
            document=document, sections=self._documents.list_sections(document_id)
        )

    def _with_public_documents(self, product: MedicationProduct) -> ProductWithDocuments:
        return ProductWithDocuments(product=product, documents=self._public_versions(product.id))

    def _public_versions(
        self, product_id: uuid.UUID, document_type: DocumentType | None = None
    ) -> list[OfficialDocument]:
        return self._documents.list_versions(
            product_id, document_type, statuses=PUBLIC_DOCUMENT_STATUSES, verified_only=True
        )
