"""catalog data onboarding

Adds the durable, auditable staging workflow for importing medication product metadata
(Milestone 6) and nothing else:

- catalog_import_batches: one source file + manifest (provenance, authorization, review
  decisions, status staged → approved → published | rejected).
- catalog_import_records: staged product records with match status, issues, diff and
  per-record review decision. Never public by themselves.
- catalog_audit_events: append-only log of staging, review and publication actions.
- product_identifiers.source_record_id / evidence_reference: provenance of GTIN mappings
  published through the workflow (NULL for identifiers created otherwise); a CHECK requires
  evidence whenever a source record is set.

Existing catalogue and document data are untouched.

Downgrade is intentionally non-destructive: it refuses to run while any import batch exists
(provenance and review history would be lost) instead of deleting it.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "catalog_import_batches",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("batch_reference", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "staged",
                "approved",
                "published",
                "rejected",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("source_organization", sa.String(length=255), nullable=False),
        sa.Column("source_title", sa.String(length=500), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("source_publication_date", sa.Date(), nullable=True),
        sa.Column(
            "source_type",
            sa.Enum(
                "official_registry_export",
                "official_document",
                "licensed_dataset",
                "authorization_holder",
                "fictional_test",
                name="source_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("acquired_on", sa.Date(), nullable=False),
        sa.Column(
            "authorization_status",
            sa.Enum(
                "authorized",
                "pending",
                "not_authorized",
                "not_applicable",
                name="authorization_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("authorization_reference", sa.String(length=500), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_format", sa.String(length=8), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False),
        sa.Column("operator", sa.String(length=255), nullable=False),
        sa.Column("imported_by", sa.String(length=255), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("source_authenticity_confirmed_by", sa.String(length=255), nullable=True),
        sa.Column("source_authenticity_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("usage_authorization_confirmed_by", sa.String(length=255), nullable=True),
        sa.Column("usage_authorization_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.String(length=255), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by", sa.String(length=255), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_by", sa.String(length=255), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "batch_reference ~ '^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$'",
            name=op.f("ck_catalog_import_batches_batch_reference_format"),
        ),
        sa.CheckConstraint(
            "file_format IN ('csv', 'json')", name=op.f("ck_catalog_import_batches_file_format")
        ),
        sa.CheckConstraint(
            "file_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_catalog_import_batches_file_sha256_hex")
        ),
        sa.CheckConstraint(
            "manifest_sha256 ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_catalog_import_batches_manifest_sha256_hex"),
        ),
        sa.CheckConstraint(
            "source_url IS NULL OR source_url ~ '^https?://'",
            name=op.f("ck_catalog_import_batches_source_url_http"),
        ),
        sa.CheckConstraint(
            "status <> 'published' OR (published_at IS NOT NULL AND published_by IS NOT NULL)",
            name=op.f("ck_catalog_import_batches_publication_complete"),
        ),
        sa.CheckConstraint(
            "status <> 'rejected' OR (rejected_at IS NOT NULL AND rejected_by IS NOT NULL"
            " AND rejection_reason IS NOT NULL)",
            name=op.f("ck_catalog_import_batches_rejection_complete"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('approved', 'published') OR (approved_at IS NOT NULL"
            " AND approved_by IS NOT NULL AND source_authenticity_confirmed_at IS NOT NULL"
            " AND usage_authorization_confirmed_at IS NOT NULL)",
            name=op.f("ck_catalog_import_batches_approval_complete"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('approved', 'published') OR authorization_status = 'authorized'"
            " OR (source_type = 'fictional_test' AND authorization_status = 'not_applicable')",
            name=op.f("ck_catalog_import_batches_publication_requires_authorization"),
        ),
        sa.CheckConstraint(
            "length(btrim(imported_by)) > 0",
            name=op.f("ck_catalog_import_batches_imported_by_not_blank"),
        ),
        sa.CheckConstraint(
            "length(btrim(operator)) > 0", name=op.f("ck_catalog_import_batches_operator_not_blank")
        ),
        sa.CheckConstraint(
            "record_count > 0", name=op.f("ck_catalog_import_batches_record_count_positive")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_import_batches")),
        sa.UniqueConstraint(
            "batch_reference", name=op.f("uq_catalog_import_batches_batch_reference")
        ),
    )
    op.create_table(
        "catalog_import_records",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("brand_name", sa.String(length=255), nullable=False),
        sa.Column("normalized_brand_name", sa.String(length=255), nullable=False),
        sa.Column("manufacturer", sa.String(length=255), nullable=True),
        sa.Column("strength", sa.String(length=255), nullable=False),
        sa.Column("pharmaceutical_form", sa.String(length=255), nullable=False),
        sa.Column("package_description", sa.String(length=500), nullable=True),
        sa.Column(
            "marketing_status",
            sa.Enum(
                "active",
                "suspended",
                "discontinued",
                name="marketing_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column(
            "active_ingredients",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("gtin", sa.String(length=14), nullable=True),
        sa.Column("gtin_evidence", sa.String(length=500), nullable=True),
        sa.Column("source_product_reference", sa.String(length=255), nullable=True),
        sa.Column("source_document_reference", sa.String(length=255), nullable=True),
        sa.Column("record_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "match_status",
            sa.Enum(
                "new_medication",
                "new_product",
                "identical",
                "changed",
                "conflict",
                "ambiguous",
                "invalid",
                name="match_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("matched_medication_id", sa.Uuid(), nullable=True),
        sa.Column("matched_product_id", sa.Uuid(), nullable=True),
        sa.Column(
            "issues",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "diff",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "review_status",
            sa.Enum(
                "pending",
                "approved",
                "rejected",
                name="review_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("reviewed_by", sa.String(length=255), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column(
            "publish_result",
            sa.Enum(
                "created",
                "updated",
                "unchanged",
                name="publish_result",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("published_product_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "gtin IS NULL OR gtin ~ '^[0-9]{14}$'",
            name=op.f("ck_catalog_import_records_gtin_format"),
        ),
        sa.CheckConstraint(
            "publish_result IS NULL OR review_status = 'approved'",
            name=op.f("ck_catalog_import_records_published_only_if_approved"),
        ),
        sa.CheckConstraint(
            "record_sha256 ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_catalog_import_records_record_sha256_hex"),
        ),
        sa.CheckConstraint(
            "review_status <> 'approved' OR gtin IS NULL OR gtin_evidence IS NOT NULL",
            name=op.f("ck_catalog_import_records_approved_gtin_has_evidence"),
        ),
        sa.CheckConstraint(
            "review_status <> 'rejected' OR review_note IS NOT NULL",
            name=op.f("ck_catalog_import_records_rejection_has_reason"),
        ),
        sa.CheckConstraint(
            "review_status = 'pending' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name=op.f("ck_catalog_import_records_review_has_reviewer"),
        ),
        sa.CheckConstraint(
            "(publish_result IS NULL) = (published_product_id IS NULL)",
            name=op.f("ck_catalog_import_records_publish_result_has_product"),
        ),
        sa.CheckConstraint(
            "length(btrim(brand_name)) > 0",
            name=op.f("ck_catalog_import_records_brand_name_not_blank"),
        ),
        sa.CheckConstraint(
            "length(btrim(pharmaceutical_form)) > 0",
            name=op.f("ck_catalog_import_records_pharmaceutical_form_not_blank"),
        ),
        sa.CheckConstraint(
            "length(btrim(strength)) > 0", name=op.f("ck_catalog_import_records_strength_not_blank")
        ),
        sa.CheckConstraint(
            "row_number > 0", name=op.f("ck_catalog_import_records_row_number_positive")
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["catalog_import_batches.id"],
            name=op.f("fk_catalog_import_records_batch_id_catalog_import_batches"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["matched_medication_id"],
            ["medications.id"],
            name=op.f("fk_catalog_import_records_matched_medication_id_medications"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["matched_product_id"],
            ["medication_products.id"],
            name=op.f("fk_catalog_import_records_matched_product_id_medication_products"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["published_product_id"],
            ["medication_products.id"],
            name=op.f("fk_catalog_import_records_published_product_id_medication_products"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_import_records")),
        sa.UniqueConstraint(
            "batch_id", "row_number", name=op.f("uq_catalog_import_records_batch_id_row_number")
        ),
    )
    op.create_index(
        op.f("ix_catalog_import_records_published_product_id"),
        "catalog_import_records",
        ["published_product_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_catalog_import_records_source_product_reference"),
        "catalog_import_records",
        ["source_product_reference"],
        unique=False,
    )
    op.create_index(
        "uq_catalog_import_records_batch_gtin",
        "catalog_import_records",
        ["batch_id", "gtin"],
        unique=True,
        postgresql_where=sa.text("gtin IS NOT NULL"),
    )
    op.create_table(
        "catalog_audit_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("record_id", sa.Uuid(), nullable=True),
        sa.Column(
            "action",
            sa.Enum(
                "staged",
                "reimport_ignored",
                "source_authenticity_confirmed",
                "usage_authorization_confirmed",
                "record_approved",
                "record_rejected",
                "batch_approved",
                "batch_rejected",
                "published",
                name="action",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("actor", sa.String(length=255), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(btrim(actor)) > 0", name=op.f("ck_catalog_audit_events_actor_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["catalog_import_batches.id"],
            name=op.f("fk_catalog_audit_events_batch_id_catalog_import_batches"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["record_id"],
            ["catalog_import_records.id"],
            name=op.f("fk_catalog_audit_events_record_id_catalog_import_records"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_audit_events")),
    )
    op.create_index(
        op.f("ix_catalog_audit_events_batch_id_id"),
        "catalog_audit_events",
        ["batch_id", "id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_catalog_audit_events_record_id"),
        "catalog_audit_events",
        ["record_id"],
        unique=False,
    )
    op.add_column("product_identifiers", sa.Column("source_record_id", sa.Uuid(), nullable=True))
    op.add_column(
        "product_identifiers", sa.Column("evidence_reference", sa.String(length=500), nullable=True)
    )
    op.create_index(
        op.f("ix_product_identifiers_source_record_id"),
        "product_identifiers",
        ["source_record_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_product_identifiers_source_record_id",
        "product_identifiers",
        "catalog_import_records",
        ["source_record_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_product_identifiers_imported_requires_evidence"),
        "product_identifiers",
        "source_record_id IS NULL OR evidence_reference IS NOT NULL",
    )


def downgrade() -> None:
    batches = op.get_bind().scalar(sa.text("SELECT count(*) FROM catalog_import_batches"))
    if batches:
        raise RuntimeError(
            f"Refusing to downgrade 0003: {batches} catalog import batch(es) exist. Their "
            "provenance and review history would be deleted. Export and remove them "
            "deliberately before downgrading."
        )
    op.drop_constraint(
        op.f("ck_product_identifiers_imported_requires_evidence"),
        "product_identifiers",
        type_="check",
    )
    op.drop_constraint(
        "fk_product_identifiers_source_record_id", "product_identifiers", type_="foreignkey"
    )
    op.drop_index(op.f("ix_product_identifiers_source_record_id"), table_name="product_identifiers")
    op.drop_column("product_identifiers", "evidence_reference")
    op.drop_column("product_identifiers", "source_record_id")
    op.drop_index(op.f("ix_catalog_audit_events_record_id"), table_name="catalog_audit_events")
    op.drop_index(op.f("ix_catalog_audit_events_batch_id_id"), table_name="catalog_audit_events")
    op.drop_table("catalog_audit_events")
    op.drop_index(
        "uq_catalog_import_records_batch_gtin",
        table_name="catalog_import_records",
        postgresql_where=sa.text("gtin IS NOT NULL"),
    )
    op.drop_index(
        op.f("ix_catalog_import_records_source_product_reference"),
        table_name="catalog_import_records",
    )
    op.drop_index(
        op.f("ix_catalog_import_records_published_product_id"), table_name="catalog_import_records"
    )
    op.drop_table("catalog_import_records")
    op.drop_table("catalog_import_batches")
