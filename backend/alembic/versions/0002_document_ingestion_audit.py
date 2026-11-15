"""document ingestion audit

Adds what controlled document ingestion needs and nothing more:

official_documents
- source_url becomes nullable (a locally supplied PDF may have no URL yet); a new CHECK
  requires it for public (current / superseded) versions.
- verified_by: reviewer identity of the explicit verification step.
- import_reference (unique): internal import identifier, NOT an official version number.
- source_filename, page_count, extraction_report (JSONB): locally assigned import metadata.

document_audit_events (new): append-only log of import, review and publication actions.

Downgrade is intentionally non-destructive: restoring NOT NULL on source_url fails if
documents without a source URL exist, instead of deleting them.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AUDIT_ACTIONS = (
    "imported",
    "metadata_updated",
    "product_relinked",
    "sections_replaced",
    "verified",
    "published",
    "superseded",
)


def upgrade() -> None:
    # --- official_documents ------------------------------------------------------------
    op.alter_column(
        "official_documents", "source_url", existing_type=sa.String(length=2048), nullable=True
    )
    op.add_column(
        "official_documents", sa.Column("verified_by", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "official_documents", sa.Column("import_reference", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "official_documents", sa.Column("source_filename", sa.String(length=255), nullable=True)
    )
    op.add_column("official_documents", sa.Column("page_count", sa.Integer(), nullable=True))
    op.add_column(
        "official_documents",
        sa.Column("extraction_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_unique_constraint(
        op.f("uq_official_documents_import_reference"), "official_documents", ["import_reference"]
    )
    op.create_check_constraint(
        op.f("ck_official_documents_public_requires_source_url"),
        "official_documents",
        "status NOT IN ('current', 'superseded') OR source_url IS NOT NULL",
    )
    op.create_check_constraint(
        op.f("ck_official_documents_verifier_has_time"),
        "official_documents",
        "verified_by IS NULL OR verified_at IS NOT NULL",
    )
    op.create_check_constraint(
        op.f("ck_official_documents_page_count_positive"),
        "official_documents",
        "page_count IS NULL OR page_count > 0",
    )

    # --- document_audit_events -----------------------------------------------------------
    op.create_table(
        "document_audit_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_audit_events")),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["official_documents.id"],
            name=op.f("fk_document_audit_events_document_id_official_documents"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "action IN (" + ", ".join(f"'{action}'" for action in AUDIT_ACTIONS) + ")",
            name=op.f("ck_document_audit_events_action"),
        ),
        sa.CheckConstraint(
            "length(btrim(actor)) > 0", name=op.f("ck_document_audit_events_actor_not_blank")
        ),
    )
    op.create_index(
        op.f("ix_document_audit_events_document_id_id"),
        "document_audit_events",
        ["document_id", "id"],
    )


def downgrade() -> None:
    op.drop_table("document_audit_events")

    op.drop_constraint(
        op.f("ck_official_documents_page_count_positive"), "official_documents", type_="check"
    )
    op.drop_constraint(
        op.f("ck_official_documents_verifier_has_time"), "official_documents", type_="check"
    )
    op.drop_constraint(
        op.f("ck_official_documents_public_requires_source_url"),
        "official_documents",
        type_="check",
    )
    op.drop_constraint(
        op.f("uq_official_documents_import_reference"), "official_documents", type_="unique"
    )
    op.drop_column("official_documents", "extraction_report")
    op.drop_column("official_documents", "page_count")
    op.drop_column("official_documents", "source_filename")
    op.drop_column("official_documents", "import_reference")
    op.drop_column("official_documents", "verified_by")
    # Fails (rather than deleting data) if any document has no source URL.
    op.alter_column(
        "official_documents", "source_url", existing_type=sa.String(length=2048), nullable=False
    )
