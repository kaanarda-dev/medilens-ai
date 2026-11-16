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


# --- Catalogue data onboarding (Milestone 6) ------------------------------------------------


class SourceType(StrEnum):
    """Kind of source an import batch comes from (see docs/medication-data-onboarding.md)."""

    OFFICIAL_REGISTRY_EXPORT = "official_registry_export"
    OFFICIAL_DOCUMENT = "official_document"
    LICENSED_DATASET = "licensed_dataset"
    AUTHORIZATION_HOLDER = "authorization_holder"
    # Invented records for tests / demonstrations. Never published unless explicitly allowed.
    FICTIONAL_TEST = "fictional_test"


class AuthorizationStatus(StrEnum):
    """Whether reuse of the source data is authorized (stated in the manifest)."""

    AUTHORIZED = "authorized"
    PENDING = "pending"
    NOT_AUTHORIZED = "not_authorized"
    NOT_APPLICABLE = "not_applicable"  # fictional test data only


class ImportBatchStatus(StrEnum):
    """staged → approved → published, or rejected (terminal) from staged/approved."""

    STAGED = "staged"
    APPROVED = "approved"
    PUBLISHED = "published"
    REJECTED = "rejected"


class RecordMatchStatus(StrEnum):
    """Result of comparing a staged record with the catalogue."""

    NEW_MEDICATION = "new_medication"  # brand (+ manufacturer) not in the catalogue
    NEW_PRODUCT = "new_product"  # new variant of an existing medication
    IDENTICAL = "identical"  # nothing would change
    CHANGED = "changed"  # existing product; reviewable diff
    CONFLICT = "conflict"  # blocks publication (e.g. GTIN already assigned elsewhere)
    AMBIGUOUS = "ambiguous"  # cannot be matched safely; must be rejected / resolved
    INVALID = "invalid"  # publication prerequisites missing (e.g. GTIN evidence)


class RecordReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class RecordPublishResult(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    UNCHANGED = "unchanged"


class CatalogAuditAction(StrEnum):
    """Actions recorded in the append-only catalogue import audit log."""

    STAGED = "staged"
    REIMPORT_IGNORED = "reimport_ignored"
    SOURCE_AUTHENTICITY_CONFIRMED = "source_authenticity_confirmed"
    USAGE_AUTHORIZATION_CONFIRMED = "usage_authorization_confirmed"
    RECORD_APPROVED = "record_approved"
    RECORD_REJECTED = "record_rejected"
    BATCH_APPROVED = "batch_approved"
    BATCH_REJECTED = "batch_rejected"
    PUBLISHED = "published"
