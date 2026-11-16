"""ORM models.

Every model module is imported here so that ``Base.metadata`` is complete for Alembic
autogeneration and for mapper configuration.
"""

from app.db.base import Base
from app.models.catalog_import import CatalogAuditEvent, CatalogImportBatch, CatalogImportRecord
from app.models.document import DocumentAuditEvent, DocumentSection, OfficialDocument
from app.models.enums import (
    AuditAction,
    AuthorizationStatus,
    CatalogAuditAction,
    DocumentStatus,
    DocumentType,
    IdentifierType,
    ImportBatchStatus,
    ProductStatus,
    RecordMatchStatus,
    RecordPublishResult,
    RecordReviewStatus,
    SourceType,
)
from app.models.medication import (
    ActiveIngredient,
    Medication,
    MedicationProduct,
    ProductActiveIngredient,
    ProductIdentifier,
)

__all__ = [
    "ActiveIngredient",
    "AuditAction",
    "AuthorizationStatus",
    "Base",
    "CatalogAuditAction",
    "CatalogAuditEvent",
    "CatalogImportBatch",
    "CatalogImportRecord",
    "DocumentAuditEvent",
    "DocumentSection",
    "DocumentStatus",
    "DocumentType",
    "IdentifierType",
    "ImportBatchStatus",
    "Medication",
    "MedicationProduct",
    "OfficialDocument",
    "ProductActiveIngredient",
    "ProductIdentifier",
    "ProductStatus",
    "RecordMatchStatus",
    "RecordPublishResult",
    "RecordReviewStatus",
    "SourceType",
]
