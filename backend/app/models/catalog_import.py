"""Catalogue data onboarding models (staging, provenance, review, audit).

    CatalogImportBatch   one source file + manifest (provenance, review decisions, status)
      ├── CatalogImportRecord   one staged product record (never public by itself)
      └── CatalogAuditEvent     append-only log of staging, review and publication

Imported data only reaches the public catalogue tables (medications, medication_products,
product_active_ingredients, product_identifiers) through an explicit, approved publication.
Staged rows are never deleted: rejected batches and records keep their review history, and
published records keep the link to the product they created or updated.

Source authenticity, usage authorization and product matching are separate review
decisions: the first two are recorded on the batch, the third per record.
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
from app.models.enums import (
    AuthorizationStatus,
    CatalogAuditAction,
    ImportBatchStatus,
    ProductStatus,
    RecordMatchStatus,
    RecordPublishResult,
    RecordReviewStatus,
    SourceType,
)
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, constrained_enum

SHA256_PATTERN = "'^[0-9a-f]{64}$'"
BATCH_REFERENCE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$"


class CatalogImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "catalog_import_batches"
    __table_args__ = (
        UniqueConstraint("batch_reference"),
        CheckConstraint(
            f"batch_reference ~ '{BATCH_REFERENCE_PATTERN}'", name="batch_reference_format"
        ),
        CheckConstraint(f"file_sha256 ~ {SHA256_PATTERN}", name="file_sha256_hex"),
        CheckConstraint(f"manifest_sha256 ~ {SHA256_PATTERN}", name="manifest_sha256_hex"),
        CheckConstraint("source_url IS NULL OR source_url ~ '^https?://'", name="source_url_http"),
        CheckConstraint("file_format IN ('csv', 'json')", name="file_format"),
        CheckConstraint("record_count > 0", name="record_count_positive"),
        CheckConstraint("length(btrim(imported_by)) > 0", name="imported_by_not_blank"),
        CheckConstraint("length(btrim(operator)) > 0", name="operator_not_blank"),
        # Approval needs all three explicit decisions (authenticity, authorization, approval).
        CheckConstraint(
            "status NOT IN ('approved', 'published') OR (approved_at IS NOT NULL"
            " AND approved_by IS NOT NULL AND source_authenticity_confirmed_at IS NOT NULL"
            " AND usage_authorization_confirmed_at IS NOT NULL)",
            name="approval_complete",
        ),
        CheckConstraint(
            "status <> 'published' OR (published_at IS NOT NULL AND published_by IS NOT NULL)",
            name="publication_complete",
        ),
        CheckConstraint(
            "status <> 'rejected' OR (rejected_at IS NOT NULL AND rejected_by IS NOT NULL"
            " AND rejection_reason IS NOT NULL)",
            name="rejection_complete",
        ),
        # Real data can only be published when its reuse is authorized.
        CheckConstraint(
            "status NOT IN ('approved', 'published') OR authorization_status = 'authorized'"
            " OR (source_type = 'fictional_test' AND authorization_status = 'not_applicable')",
            name="publication_requires_authorization",
        ),
    )

    # Explicit, operator-chosen identifier from the manifest (e.g. "PILOT-2026-001").
    batch_reference: Mapped[str] = mapped_column(String(64))
    status: Mapped[ImportBatchStatus] = mapped_column(constrained_enum(ImportBatchStatus, "status"))

    # --- Provenance (from the manifest; only what the operator states) ------------------
    source_organization: Mapped[str] = mapped_column(String(255))
    source_title: Mapped[str] = mapped_column(String(500))
    source_url: Mapped[str | None] = mapped_column(String(2048))
    source_publication_date: Mapped[date | None] = mapped_column(Date)
    source_type: Mapped[SourceType] = mapped_column(
        constrained_enum(SourceType, "source_type", length=40)
    )
    acquired_on: Mapped[date] = mapped_column(Date)
    authorization_status: Mapped[AuthorizationStatus] = mapped_column(
        constrained_enum(AuthorizationStatus, "authorization_status")
    )
    authorization_reference: Mapped[str | None] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(255))
    file_format: Mapped[str] = mapped_column(String(8))
    file_sha256: Mapped[str] = mapped_column(String(64))
    manifest_sha256: Mapped[str] = mapped_column(String(64))
    # Operator named in the manifest, and the CLI actor who staged the batch.
    operator: Mapped[str] = mapped_column(String(255))
    imported_by: Mapped[str] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    record_count: Mapped[int]

    # --- Review decisions (CLI actors; not cryptographically authenticated) -------------
    source_authenticity_confirmed_by: Mapped[str | None] = mapped_column(String(255))
    source_authenticity_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    usage_authorization_confirmed_by: Mapped[str | None] = mapped_column(String(255))
    usage_authorization_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    approved_by: Mapped[str | None] = mapped_column(String(255))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[str | None] = mapped_column(String(255))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_by: Mapped[str | None] = mapped_column(String(255))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)

    records: Mapped[list["CatalogImportRecord"]] = relationship(
        back_populates="batch", passive_deletes="all", order_by="CatalogImportRecord.row_number"
    )

    @property
    def is_fictional(self) -> bool:
        return self.source_type is SourceType.FICTIONAL_TEST

    def __repr__(self) -> str:
        return f"<CatalogImportBatch {self.batch_reference!r} {self.status}>"


class CatalogImportRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One staged product record, exactly as supplied (plus computed review data)."""

    __tablename__ = "catalog_import_records"
    __table_args__ = (
        UniqueConstraint("batch_id", "row_number"),
        # The same GTIN may not appear twice in one batch.
        Index(
            "uq_catalog_import_records_batch_gtin",
            "batch_id",
            "gtin",
            unique=True,
            postgresql_where=text("gtin IS NOT NULL"),
        ),
        Index(None, "published_product_id"),
        Index(None, "source_product_reference"),
        CheckConstraint("row_number > 0", name="row_number_positive"),
        CheckConstraint("gtin IS NULL OR gtin ~ '^[0-9]{14}$'", name="gtin_format"),
        CheckConstraint(f"record_sha256 ~ {SHA256_PATTERN}", name="record_sha256_hex"),
        CheckConstraint("length(btrim(brand_name)) > 0", name="brand_name_not_blank"),
        CheckConstraint("length(btrim(strength)) > 0", name="strength_not_blank"),
        CheckConstraint(
            "length(btrim(pharmaceutical_form)) > 0", name="pharmaceutical_form_not_blank"
        ),
        CheckConstraint(
            "review_status = 'pending' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="review_has_reviewer",
        ),
        CheckConstraint(
            "review_status <> 'rejected' OR review_note IS NOT NULL", name="rejection_has_reason"
        ),
        # An approved GTIN mapping must cite source evidence.
        CheckConstraint(
            "review_status <> 'approved' OR gtin IS NULL OR gtin_evidence IS NOT NULL",
            name="approved_gtin_has_evidence",
        ),
        CheckConstraint(
            "(publish_result IS NULL) = (published_product_id IS NULL)",
            name="publish_result_has_product",
        ),
        CheckConstraint(
            "publish_result IS NULL OR review_status = 'approved'",
            name="published_only_if_approved",
        ),
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("catalog_import_batches.id", ondelete="RESTRICT")
    )
    # 1-based position in the source file (CSV data row or JSON array index + 1).
    row_number: Mapped[int]

    # --- Supplied values (verbatim, trimmed) --------------------------------------------
    brand_name: Mapped[str] = mapped_column(String(255))
    normalized_brand_name: Mapped[str] = mapped_column(String(255))
    manufacturer: Mapped[str | None] = mapped_column(String(255))
    strength: Mapped[str] = mapped_column(String(255))
    pharmaceutical_form: Mapped[str] = mapped_column(String(255))
    package_description: Mapped[str | None] = mapped_column(String(500))
    # Optional in the source; new products default to "active" (reported for review).
    marketing_status: Mapped[ProductStatus | None] = mapped_column(
        constrained_enum(ProductStatus, "marketing_status")
    )
    # [{"name", "amount" (decimal string or null), "unit", "concentration_basis"}]
    active_ingredients: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list
    )
    gtin: Mapped[str | None] = mapped_column(String(14))  # canonical GTIN-14
    gtin_evidence: Mapped[str | None] = mapped_column(String(500))
    source_product_reference: Mapped[str | None] = mapped_column(String(255))
    source_document_reference: Mapped[str | None] = mapped_column(String(255))
    # Fingerprint of the normalized record (idempotency and diff detection).
    record_sha256: Mapped[str] = mapped_column(String(64))

    # --- Computed review data ------------------------------------------------------------
    match_status: Mapped[RecordMatchStatus] = mapped_column(
        constrained_enum(RecordMatchStatus, "match_status")
    )
    matched_medication_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("medications.id", ondelete="RESTRICT")
    )
    matched_product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("medication_products.id", ondelete="RESTRICT")
    )
    # [{"code", "message", "blocking"}] — no source values beyond identifiers.
    issues: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list
    )
    # {"field": {"current": ..., "incoming": ...}} against the matched product.
    diff: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), default=dict
    )

    review_status: Mapped[RecordReviewStatus] = mapped_column(
        constrained_enum(RecordReviewStatus, "review_status")
    )
    reviewed_by: Mapped[str | None] = mapped_column(String(255))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)

    publish_result: Mapped[RecordPublishResult | None] = mapped_column(
        constrained_enum(RecordPublishResult, "publish_result")
    )
    published_product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("medication_products.id", ondelete="RESTRICT")
    )

    batch: Mapped[CatalogImportBatch] = relationship(back_populates="records")

    @property
    def blocking_issues(self) -> list[dict[str, Any]]:
        return [issue for issue in self.issues if issue.get("blocking")]


class CatalogAuditEvent(Base):
    """Append-only audit entry for an import batch (optionally for one record).

    ``details`` holds structured review information (counts, record numbers, decisions,
    reasons) — never complete source records.
    """

    __tablename__ = "catalog_audit_events"
    __table_args__ = (
        Index(None, "batch_id", "id"),
        Index(None, "record_id"),
        CheckConstraint("length(btrim(actor)) > 0", name="actor_not_blank"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("catalog_import_batches.id", ondelete="RESTRICT")
    )
    record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("catalog_import_records.id", ondelete="RESTRICT")
    )
    action: Mapped[CatalogAuditAction] = mapped_column(
        constrained_enum(CatalogAuditAction, "action", length=40)
    )
    actor: Mapped[str] = mapped_column(String(255))
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<CatalogAuditEvent {self.action} by {self.actor!r}>"
