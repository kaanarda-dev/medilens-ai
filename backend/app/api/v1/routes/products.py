"""Product variant detail, GTIN lookup and document listing endpoints. Read-only."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status
from pydantic import AfterValidator

from app.api.v1.deps import NOT_FOUND_RESPONSE, VALIDATION_ERROR_RESPONSE, CatalogDep
from app.models import DocumentType
from app.schemas.catalog import DocumentMetadata, ProductDetailResponse, ProductDocumentsResponse
from app.services.medications.identifiers import normalize_gtin

router = APIRouter(prefix="/products", tags=["products"])

# Validated and canonicalized to GTIN-14 by the shared identifier module. A malformed value
# raises ValueError, which FastAPI reports through the standard validation error envelope.
GTIN = Annotated[
    str,
    Path(
        max_length=32,
        description="GTIN-8, GTIN-12, GTIN-13 (EAN-13) or GTIN-14; digits only, valid check digit.",
        examples=["02000000000008"],
    ),
    AfterValidator(normalize_gtin),
]


@router.get(
    "/by-gtin/{gtin}",
    response_model=ProductDetailResponse,
    summary="Look up a product by GTIN",
    description=(
        "Validates the GTIN (length, digits, GS1 check digit), converts it to the canonical "
        "14-digit form and looks up the exact stored identifier. This is a catalogue lookup "
        "only: it does **not** verify that a package is authentic and does **not** query "
        "Türkiye's İlaç Takip Sistemi (İTS)."
    ),
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_ERROR_RESPONSE},
)
def get_product_by_gtin(gtin: GTIN, catalog: CatalogDep) -> ProductDetailResponse:
    result = catalog.get_product_by_gtin(gtin)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return ProductDetailResponse.from_model(result.product, result.documents)


@router.get(
    "/{product_id}",
    response_model=ProductDetailResponse,
    summary="Product details",
    description=(
        "A product variant with its brand, active ingredients (structured amounts when "
        "recorded), identifiers and publicly visible official document metadata. The "
        "official strength text is returned exactly as stored and is not interpreted."
    ),
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_ERROR_RESPONSE},
)
def get_product(product_id: uuid.UUID, catalog: CatalogDep) -> ProductDetailResponse:
    result = catalog.get_product(product_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return ProductDetailResponse.from_model(result.product, result.documents)


@router.get(
    "/{product_id}/documents",
    response_model=ProductDocumentsResponse,
    summary="Official documents of a product",
    description=(
        "Metadata of publicly visible KÜB/KT document versions (no content). Only verified "
        "'current' and 'superseded' versions are listed; drafts, withdrawn and unverified "
        "documents are never returned. Per document type the current version comes first, "
        "then older versions by publication date (newest first)."
    ),
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_ERROR_RESPONSE},
)
def list_product_documents(
    product_id: uuid.UUID,
    catalog: CatalogDep,
    document_type: Annotated[
        DocumentType | None, Query(description="Filter by document type (KUB or KT).")
    ] = None,
) -> ProductDocumentsResponse:
    documents = catalog.list_public_documents(product_id, document_type)
    if documents is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return ProductDocumentsResponse(
        product_id=product_id,
        items=[DocumentMetadata.from_model(document) for document in documents],
    )
