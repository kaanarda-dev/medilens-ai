"""Official medication document models (KÜB / KT).

Every stored document row is one *version*. New versions are inserted as new rows and the
previous version is marked ``superseded``; rows are never overwritten, so the full history
is preserved. Sections hold the document text and will later feed retrieval (RAG).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import DocumentStatus, DocumentType
from app.models.medication import MedicationProduct
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, constrained_enum


class OfficialDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "official_documents"
    __table_args__ = (
        # The same version label or the same file (checksum) cannot be stored twice for a
        # product and document type. NULL versions/checksums are allowed repeatedly.
        UniqueConstraint("product_id", "document_type", "document_version"),
        UniqueConstraint("product_id", "document_type", "checksum"),
        # At most one current version per product and document type.
        Index(
            "uq_official_documents_one_current",
            "product_id",
            "document_type",
            unique=True,
            postgresql_where=text("status = 'current'"),
        ),
        Index(None, "product_id", "document_type", "publication_date"),
        CheckConstraint("length(btrim(title)) > 0", name="title_not_blank"),
        CheckConstraint("source_url ~ '^https?://'", name="source_url_http"),
        CheckConstraint("checksum IS NULL OR checksum ~ '^[0-9a-f]{64}$'", name="checksum_sha256"),
        # Only a verified document may be presented as the current version.
        CheckConstraint(
            "status <> 'current' OR verified_at IS NOT NULL", name="current_requires_verification"
        ),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medication_products.id", ondelete="RESTRICT")
    )
    document_type: Mapped[DocumentType] = mapped_column(
        constrained_enum(DocumentType, "document_type", length=8)
    )
    title: Mapped[str] = mapped_column(String(500))
    source_url: Mapped[str] = mapped_column(String(2048))
    document_version: Mapped[str | None] = mapped_column(String(100))
    # Date printed on / announced for the document by the publisher.
    publication_date: Mapped[date | None] = mapped_column(Date)
    # When our system downloaded the document.
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the stored content was last checked against the official source.
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # SHA-256 hex digest of the source file (lower-case).
    checksum: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[DocumentStatus] = mapped_column(constrained_enum(DocumentStatus, "status"))

    product: Mapped[MedicationProduct] = relationship(back_populates="documents")
    sections: Mapped[list["DocumentSection"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DocumentSection.section_order",
    )

    def __repr__(self) -> str:
        return f"<OfficialDocument {self.document_type} {self.document_version!r} {self.status}>"


class DocumentSection(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "document_sections"
    __table_args__ = (
        UniqueConstraint("document_id", "section_order"),
        UniqueConstraint("document_id", "section_key"),
        CheckConstraint("length(btrim(section_key)) > 0", name="section_key_not_blank"),
        CheckConstraint("section_order >= 0", name="section_order_non_negative"),
        CheckConstraint("page_number IS NULL OR page_number > 0", name="page_number_positive"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("official_documents.id", ondelete="CASCADE")
    )
    # Stable key within the document, e.g. "4.2" (KÜB) or "3" (KT).
    section_key: Mapped[str] = mapped_column(String(64))
    heading: Mapped[str] = mapped_column(String(500))
    content: Mapped[str] = mapped_column(Text)
    page_number: Mapped[int | None]
    section_order: Mapped[int]

    document: Mapped[OfficialDocument] = relationship(back_populates="sections")
