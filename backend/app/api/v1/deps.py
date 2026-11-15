"""Shared FastAPI dependencies and OpenAPI response declarations for API v1."""

from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.session import get_read_only_db
from app.schemas.errors import ErrorResponse
from app.services.medications.catalog import MedicationCatalog

ReadOnlySession = Annotated[Session, Depends(get_read_only_db)]


def get_catalog(session: ReadOnlySession) -> MedicationCatalog:
    return MedicationCatalog(session)


CatalogDep = Annotated[MedicationCatalog, Depends(get_catalog)]

# Documented error responses (all use the shared error envelope).
NOT_FOUND_RESPONSE: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "The resource does not exist or is not public."}
}
VALIDATION_ERROR_RESPONSE: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorResponse, "description": "Invalid path or query parameters."}
}
