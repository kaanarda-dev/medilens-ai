"""Constrained value sets shared by ORM models and Pydantic schemas.

Stored as VARCHAR + CHECK constraint (not native PostgreSQL ENUM types) so that adding
a value later is a simple constraint change instead of an ``ALTER TYPE`` migration.
"""

from enum import StrEnum


class ProductStatus(StrEnum):
    """Marketing status of a product variant."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DISCONTINUED = "discontinued"


class IdentifierType(StrEnum):
    """Kind of product identifier. Only GS1 GTIN is supported initially."""

    GTIN = "gtin"


class DocumentType(StrEnum):
    """Official Turkish medication document types."""

    KUB = "KUB"  # Kısa Ürün Bilgisi (Summary of Product Characteristics)
    KT = "KT"  # Kullanma Talimatı (Patient Information Leaflet)


class DocumentStatus(StrEnum):
    """Lifecycle of one official document version.

    - draft:      stored but not yet verified against the official source
    - current:    the verified version in force (at most one per product + document type)
    - superseded: replaced by a newer version; kept for history
    - withdrawn:  no longer valid; kept for history
    """

    DRAFT = "draft"
    CURRENT = "current"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"


class AuditAction(StrEnum):
    """Actions recorded in the append-only document audit log."""

    IMPORTED = "imported"
    METADATA_UPDATED = "metadata_updated"
    PRODUCT_RELINKED = "product_relinked"
    SECTIONS_REPLACED = "sections_replaced"
    VERIFIED = "verified"
    PUBLISHED = "published"
    SUPERSEDED = "superseded"
