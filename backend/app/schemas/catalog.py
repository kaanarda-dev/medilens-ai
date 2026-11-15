"""Response schemas of the public, read-only medication API (``/api/v1``).

Every response is built explicitly from ORM objects by the ``from_model`` constructors, so
no SQLAlchemy object is ever serialized directly and internal fields (normalized search
keys, checksums, retrieval/creation timestamps) are never exposed.

Examples use fictional records only.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models import (
    DocumentSection,
    DocumentStatus,
    DocumentType,
    IdentifierType,
    Medication,
    MedicationProduct,
    OfficialDocument,
    ProductStatus,
)

_EXAMPLE_MEDICATION_ID = "0b8f6f5e-3c1a-4c2e-9d1e-6a1f2b3c4d5e"
_EXAMPLE_PRODUCT_ID = "5d7e9f10-2a3b-4c5d-8e9f-0a1b2c3d4e5f"
_EXAMPLE_DOCUMENT_ID = "9a8b7c6d-5e4f-4a3b-9c2d-1e0f9a8b7c6d"
_EXAMPLE_DOCUMENT = {
    "id": _EXAMPLE_DOCUMENT_ID,
    "document_type": "KUB",
    "title": "Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
    "document_version": "2",
    "publication_date": "2025-03-01",
    "verified_at": "2025-03-05T09:00:00Z",
    "status": "current",
    "source_url": "https://example.invalid/kurgusal/kurgulin-500-kub-v2.pdf",
}


def format_amount(value: Decimal | None) -> str | None:
    """Exact decimal amount as a string without trailing zeros ("250", "0.5")."""
    if value is None:
        return None
    return format(value.normalize(), "f")


# --- Search ---------------------------------------------------------------------------------


class MedicationSearchItem(BaseModel):
    id: uuid.UUID
    brand_name: str
    manufacturer: str | None

    @classmethod
    def from_model(cls, medication: Medication) -> "MedicationSearchItem":
        return cls(
            id=medication.id,
            brand_name=medication.brand_name,
            manufacturer=medication.manufacturer,
        )


class MedicationSearchResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "items": [
                    {
                        "id": _EXAMPLE_MEDICATION_ID,
                        "brand_name": "Kurgulin",
                        "manufacturer": "Kurgusal İlaç Laboratuvarları (fictional)",
                    }
                ],
                "total": 1,
                "limit": 20,
                "offset": 0,
            }
        }
    )

    items: list[MedicationSearchItem]
    total: int = Field(description="Total number of matching medications (all pages).")
    limit: int
    offset: int


# --- Medication detail -------------------------------------------------------------------------


def _ingredient_names(product: MedicationProduct) -> list[str]:
    return sorted(
        (link.active_ingredient.name for link in product.active_ingredients),
        key=str.casefold,
    )


class ProductVariant(BaseModel):
    id: uuid.UUID
    strength: str = Field(description="Official strength text, exactly as stored.")
    pharmaceutical_form: str
    package_description: str | None
    status: ProductStatus
    active_ingredients: list[str] = Field(description="Active ingredient names (sorted).")

    @classmethod
    def from_model(cls, product: MedicationProduct) -> "ProductVariant":
        return cls(
            id=product.id,
            strength=product.strength,
            pharmaceutical_form=product.pharmaceutical_form,
            package_description=product.package_description,
            status=product.status,
            active_ingredients=_ingredient_names(product),
        )


class MedicationDetailResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": _EXAMPLE_MEDICATION_ID,
                "brand_name": "Kurgulin",
                "manufacturer": "Kurgusal İlaç Laboratuvarları (fictional)",
                "products": [
                    {
                        "id": _EXAMPLE_PRODUCT_ID,
                        "strength": "500 mg",
                        "pharmaceutical_form": "film kaplı tablet",
                        "package_description": "20 film kaplı tablet",
                        "status": "active",
                        "active_ingredients": ["Fiktivol"],
                    }
                ],
            }
        }
    )

    id: uuid.UUID
    brand_name: str
    manufacturer: str | None
    products: list[ProductVariant]

    @classmethod
    def from_model(cls, medication: Medication) -> "MedicationDetailResponse":
        return cls(
            id=medication.id,
            brand_name=medication.brand_name,
            manufacturer=medication.manufacturer,
            products=[ProductVariant.from_model(product) for product in medication.products],
        )


# --- Documents ----------------------------------------------------------------------------------


class DocumentMetadata(BaseModel):
    id: uuid.UUID
    document_type: DocumentType
    title: str
    document_version: str | None
    publication_date: date | None
    verified_at: datetime | None
    status: DocumentStatus = Field(
        description="'current' or 'superseded'; other statuses are never returned."
    )
    source_url: str = Field(description="Always present for public documents (DB constraint).")

    @classmethod
    def from_model(cls, document: OfficialDocument) -> "DocumentMetadata":
        assert document.source_url is not None  # guaranteed for public documents
        return cls(
            id=document.id,
            document_type=document.document_type,
            title=document.title,
            document_version=document.document_version,
            publication_date=document.publication_date,
            verified_at=document.verified_at,
            status=document.status,
            source_url=document.source_url,
        )


class ProductDocumentsResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "product_id": _EXAMPLE_PRODUCT_ID,
                "items": [_EXAMPLE_DOCUMENT],
            }
        }
    )

    product_id: uuid.UUID
    items: list[DocumentMetadata]


class DocumentSectionItem(BaseModel):
    section_key: str
    heading: str
    content: str
    page_number: int | None
    section_order: int

    @classmethod
    def from_model(cls, section: DocumentSection) -> "DocumentSectionItem":
        return cls(
            section_key=section.section_key,
            heading=section.heading,
            content=section.content,
            page_number=section.page_number,
            section_order=section.section_order,
        )


class DocumentSectionsResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "document_id": _EXAMPLE_DOCUMENT_ID,
                "document_type": "KUB",
                "title": "Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
                "status": "current",
                "items": [
                    {
                        "section_key": "1",
                        "heading": "KÜB v2 — Bölüm 1 (kurgusal)",
                        "content": "KURGUSAL TEST İÇERİĞİDİR.",
                        "page_number": 1,
                        "section_order": 0,
                    }
                ],
            }
        }
    )

    document_id: uuid.UUID
    document_type: DocumentType
    title: str
    status: DocumentStatus
    items: list[DocumentSectionItem]

    @classmethod
    def from_model(
        cls, document: OfficialDocument, sections: list[DocumentSection]
    ) -> "DocumentSectionsResponse":
        return cls(
            document_id=document.id,
            document_type=document.document_type,
            title=document.title,
            status=document.status,
            items=[DocumentSectionItem.from_model(section) for section in sections],
        )


# --- Product detail -----------------------------------------------------------------------------


class ProductIngredient(BaseModel):
    id: uuid.UUID
    name: str
    amount: str | None = Field(
        description="Exact decimal amount as a string (e.g. '250', '0.5'), if recorded."
    )
    unit: str | None
    concentration_basis: str | None = Field(
        description="What the amount refers to, e.g. '1 film kaplı tablet' or '5 ml'."
    )


class ProductIdentifierItem(BaseModel):
    identifier_type: IdentifierType
    identifier_value: str = Field(description="GTINs are returned as 14 digits (GTIN-14).")


class ProductDetailResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": _EXAMPLE_PRODUCT_ID,
                "medication_id": _EXAMPLE_MEDICATION_ID,
                "brand_name": "Kurgulin",
                "manufacturer": "Kurgusal İlaç Laboratuvarları (fictional)",
                "strength": "500 mg",
                "pharmaceutical_form": "film kaplı tablet",
                "package_description": "20 film kaplı tablet",
                "status": "active",
                "active_ingredients": [
                    {
                        "id": "1c2d3e4f-5a6b-4c7d-8e9f-0a1b2c3d4e5f",
                        "name": "Fiktivol",
                        "amount": "500",
                        "unit": "mg",
                        "concentration_basis": "1 film kaplı tablet",
                    }
                ],
                "identifiers": [{"identifier_type": "gtin", "identifier_value": "02000000000008"}],
                "documents": [_EXAMPLE_DOCUMENT],
            }
        }
    )

    id: uuid.UUID
    medication_id: uuid.UUID
    brand_name: str
    manufacturer: str | None
    strength: str = Field(description="Official strength text, exactly as stored.")
    pharmaceutical_form: str
    package_description: str | None
    status: ProductStatus
    active_ingredients: list[ProductIngredient]
    identifiers: list[ProductIdentifierItem]
    documents: list[DocumentMetadata] = Field(
        description="Publicly visible official document versions (current first)."
    )

    @classmethod
    def from_model(
        cls, product: MedicationProduct, documents: list[OfficialDocument]
    ) -> "ProductDetailResponse":
        links = sorted(
            product.active_ingredients, key=lambda link: link.active_ingredient.name.casefold()
        )
        return cls(
            id=product.id,
            medication_id=product.medication_id,
            brand_name=product.medication.brand_name,
            manufacturer=product.medication.manufacturer,
            strength=product.strength,
            pharmaceutical_form=product.pharmaceutical_form,
            package_description=product.package_description,
            status=product.status,
            active_ingredients=[
                ProductIngredient(
                    id=link.active_ingredient.id,
                    name=link.active_ingredient.name,
                    amount=format_amount(link.amount),
                    unit=link.unit,
                    concentration_basis=link.concentration_basis,
                )
                for link in links
            ],
            identifiers=[
                ProductIdentifierItem(
                    identifier_type=identifier.identifier_type,
                    identifier_value=identifier.identifier_value,
                )
                for identifier in product.identifiers
            ],
            documents=[DocumentMetadata.from_model(document) for document in documents],
        )
