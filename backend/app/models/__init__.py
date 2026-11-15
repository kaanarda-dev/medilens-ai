"""ORM models.

Every model module is imported here so that ``Base.metadata`` is complete for Alembic
autogeneration and for mapper configuration.
"""

from app.db.base import Base
from app.models.document import DocumentAuditEvent, DocumentSection, OfficialDocument
from app.models.enums import (
    AuditAction,
    DocumentStatus,
    DocumentType,
    IdentifierType,
    ProductStatus,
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
    "Base",
    "DocumentAuditEvent",
    "DocumentSection",
    "DocumentStatus",
    "DocumentType",
    "IdentifierType",
    "Medication",
    "MedicationProduct",
    "OfficialDocument",
    "ProductActiveIngredient",
    "ProductIdentifier",
    "ProductStatus",
]
