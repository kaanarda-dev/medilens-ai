"""Official document versioning rules.

Versions are append-only: publishing a new version never overwrites an existing row.
If the new version is ``current``, the previously current version of the same product and
document type is first marked ``superseded`` (the database also guarantees that at most
one current version exists).
"""

import uuid

from app.models import DocumentStatus, OfficialDocument
from app.schemas.documents import OfficialDocumentCreate
from app.services.medications.repository import OfficialDocumentRepository


def add_document_version(
    repository: OfficialDocumentRepository,
    product_id: uuid.UUID,
    data: OfficialDocumentCreate,
) -> OfficialDocument:
    """Store a new document version, superseding the current one when appropriate."""
    if data.status is DocumentStatus.CURRENT:
        repository.mark_current_as_superseded(product_id, data.document_type)
    return repository.add(product_id, data)
