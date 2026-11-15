"""Official medication document models (KÜB / KT).

Every stored document row is one *version*. New versions are inserted as new rows and the
previous version is marked ``superseded``; rows are never overwritten, so the full history
is preserved. Sections hold the document text and will later feed retrieval (RAG).

Provenance is split into two groups:
- source-provided: ``title``, ``source_url``, ``document_version``, ``publication_date``,
  ``retrieved_at`` (only what the source / operator explicitly states — never invented);
- locally assigned: ``import_reference``, ``source_filename``, ``checksum``, ``page_count``,
  ``extraction_report``, ``created_at`` (import time), ``verified_at`` / ``verified_by``.

``DocumentAuditEvent`` is an append-only log of every review and publication action.
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import AuditAction, DocumentStatus, DocumentType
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
        # Public (current/superseded) versions must always cite their source.
        CheckConstraint(
            "status NOT IN ('current', 'superseded') OR source_url IS NOT NULL",
            name="public_requires_source_url",
        ),
        CheckConstraint("verified_by IS NULL OR verified_at IS NOT NULL", name="verifier_has_time"),
        CheckConstraint("page_count IS NULL OR page_count > 0", name="page_count_positive"),
        UniqueConstraint("import_reference"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medication_products.id", ondelete="RESTRICT")
    )
    document_type: Mapped[DocumentType] = mapped_column(
        constrained_enum(DocumentType, "document_type", length=8)
    )
    title: Mapped[str] = mapped_column(String(500))
    # Nullable: a locally supplied file may have no URL yet (required before publication).
    source_url: Mapped[str | None] = mapped_column(String(2048))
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
    # Reviewer identity recorded by the explicit verification step.
    verified_by: Mapped[str | None] = mapped_column(String(255))

    # --- Locally assigned import metadata ------------------------------------------------
    # Internal identifier of the import; NOT an official version number.
    import_reference: Mapped[str | None] = mapped_column(String(64))
    source_filename: Mapped[str | None] = mapped_column(String(255))
    page_count: Mapped[int | None]
    # Extraction / classification / matching report (no document text besides the
    # product name line). See app/services/ingestion/pipeline.py.
    extraction_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    product: Mapped[MedicationProduct] = relationship(back_populates="documents")
    audit_events: Mapped[list["DocumentAuditEvent"]] = relationship(
        back_populates="document",
        passive_deletes="all",
        order_by="DocumentAuditEvent.id",
    )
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


class DocumentAuditEvent(Base):
    """Append-only audit log entry for a document (import, review, publication).

    ``details`` holds structured, non-medical information (field names, old/new metadata
    values, counts, content hashes) — never document text.
    """

    __tablename__ = "document_audit_events"
    __table_args__ = (
        Index(None, "document_id", "id"),
        CheckConstraint("length(btrim(actor)) > 0", name="actor_not_blank"),
    )

    # Monotonic identity: gives a strict chronological order even within one transaction.
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    # RESTRICT: a document with audit history cannot be deleted.
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("official_documents.id", ondelete="RESTRICT")
    )
    action: Mapped[AuditAction] = mapped_column(constrained_enum(AuditAction, "action"))
    actor: Mapped[str] = mapped_column(String(255))
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), default=dict
    )
    # clock_timestamp(): real time of the action, not the transaction start time.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False
    )

    document: Mapped[OfficialDocument] = relationship(back_populates="audit_events")

    def __repr__(self) -> str:
        return f"<DocumentAuditEvent {self.action} by {self.actor!r}>"
