"""Medication (brand) search and detail endpoints. Read-only."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.v1.deps import NOT_FOUND_RESPONSE, VALIDATION_ERROR_RESPONSE, CatalogDep
from app.schemas.catalog import (
    MedicationDetailResponse,
    MedicationSearchItem,
    MedicationSearchResponse,
)

router = APIRouter(prefix="/medicines", tags=["medicines"])

MAX_LIMIT = 50
MAX_OFFSET = 10_000


@router.get(
    "",
    response_model=MedicationSearchResponse,
    summary="Search medications",
    description=(
        "Partial, case-insensitive search over brand names and active ingredient names. "
        "Turkish characters are folded (e.g. 'ş' matches 's', 'İ' matches 'i'). Each "
        "medication appears at most once. Without `query`, all medications are listed. "
        "Ordering: exact brand match, brand prefix, brand substring, ingredient-only match; "
        "then brand name."
    ),
    responses=VALIDATION_ERROR_RESPONSE,
)
def search_medicines(
    catalog: CatalogDep,
    query: Annotated[
        str | None,
        Query(max_length=100, description="Brand or active ingredient name (or part of it)."),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT, description="Page size.")] = 20,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET, description="Items to skip.")] = 0,
) -> MedicationSearchResponse:
    term = query.strip() if query else None
    page = catalog.search(term or None, limit=limit, offset=offset)
    return MedicationSearchResponse(
        items=[MedicationSearchItem.from_model(medication) for medication in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{medication_id}",
    response_model=MedicationDetailResponse,
    summary="Medication details",
    description="A medication (brand) with all of its product variants.",
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_ERROR_RESPONSE},
)
def get_medicine(medication_id: uuid.UUID, catalog: CatalogDep) -> MedicationDetailResponse:
    medication = catalog.get_medication(medication_id)
    if medication is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Medication not found.")
    return MedicationDetailResponse.from_model(medication)
