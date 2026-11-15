"""Official document section endpoint. Read-only."""

import uuid

from fastapi import APIRouter, HTTPException, status

from app.api.v1.deps import NOT_FOUND_RESPONSE, VALIDATION_ERROR_RESPONSE, CatalogDep
from app.schemas.catalog import DocumentSectionsResponse

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get(
    "/{document_id}/sections",
    response_model=DocumentSectionsResponse,
    summary="Sections of an official document",
    description=(
        "Stored text sections of a publicly visible document version, ordered by "
        "`section_order`. Returns 404 for documents that do not exist **or** are not public "
        "(drafts, withdrawn or unverified), without revealing which is the case. Content is "
        "returned as stored; no summaries are generated."
    ),
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_ERROR_RESPONSE},
)
def list_document_sections(document_id: uuid.UUID, catalog: CatalogDep) -> DocumentSectionsResponse:
    result = catalog.get_public_document_sections(document_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentSectionsResponse.from_model(result.document, result.sections)
