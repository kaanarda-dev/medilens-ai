"""Schemas for official medication documents (KÜB / KT) and their sections.

Document content is immutable once stored: a changed document is added as a new version.
The update schema therefore only covers lifecycle metadata (status, verification time).
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BeforeValidator,
    Field,
    HttpUrl,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

from app.models.enums import DocumentStatus, DocumentType
from app.schemas.common import InputModel, ReadModel, Text64, Text100, Text500

_HTTP_URL = TypeAdapter(HttpUrl)


def _validate_http_url(value: str) -> str:
    # Validate as an http(s) URL but keep the original string (no normalization), so the
    # stored reference matches the official source exactly.
    _HTTP_URL.validate_python(value)
    return value


SourceUrl = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2048),
    AfterValidator(_validate_http_url),
]
Sha256Hex = Annotated[
    str,
    BeforeValidator(lambda value: value.strip().lower() if isinstance(value, str) else value),
    StringConstraints(pattern=r"^[0-9a-f]{64}$"),
]

# --- Sections -------------------------------------------------------------------------------


class DocumentSectionCreate(InputModel):
    section_key: Text64
    heading: Text500
    # May be empty, e.g. a KÜB heading immediately followed by its first subsection.
    content: str
    page_number: Annotated[int, Field(gt=0)] | None = None
    section_order: Annotated[int, Field(ge=0)]


class DocumentSectionRead(ReadModel):
    id: uuid.UUID
    section_key: str
    heading: str
    content: str
    page_number: int | None
    section_order: int


# --- Documents ------------------------------------------------------------------------------


class OfficialDocumentCreate(InputModel):
    document_type: DocumentType
    title: Text500
    source_url: SourceUrl | None = None
    document_version: Text100 | None = None
    publication_date: date | None = None
    retrieved_at: AwareDatetime | None = None
    verified_at: AwareDatetime | None = None
    checksum: Sha256Hex | None = None
    status: DocumentStatus = DocumentStatus.DRAFT
    sections: list[DocumentSectionCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_document(self) -> Self:
        if self.status is DocumentStatus.CURRENT and self.verified_at is None:
            raise ValueError("a current document must have verified_at")
        if self.status in {DocumentStatus.CURRENT, DocumentStatus.SUPERSEDED} and (
            self.source_url is None
        ):
            raise ValueError("a public (current or superseded) document must have source_url")
        keys = [section.section_key for section in self.sections]
        orders = [section.section_order for section in self.sections]
        if len(keys) != len(set(keys)):
            raise ValueError("section_key values must be unique within a document")
        if len(orders) != len(set(orders)):
            raise ValueError("section_order values must be unique within a document")
        return self


class OfficialDocumentUpdate(InputModel):
    status: DocumentStatus | None = None
    verified_at: AwareDatetime | None = None


class OfficialDocumentRead(ReadModel):
    """Document metadata (without section content)."""

    id: uuid.UUID
    product_id: uuid.UUID
    document_type: DocumentType
    title: str
    source_url: str
    document_version: str | None
    publication_date: date | None
    retrieved_at: datetime | None
    verified_at: datetime | None
    checksum: str | None
    status: DocumentStatus
    created_at: datetime
    updated_at: datetime


class OfficialDocumentDetailRead(OfficialDocumentRead):
    sections: list[DocumentSectionRead]
