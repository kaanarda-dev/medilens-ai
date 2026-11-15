"""initial medication schema

Creates the medication catalogue and official document tables:
active_ingredients, medications, medication_products, product_active_ingredients,
product_identifiers, official_documents, document_sections.

Constrained value columns are VARCHAR + explicitly named CHECK constraints (no native
PostgreSQL ENUM types), and every constraint name is written out explicitly so this
migration does not depend on the models' naming convention at run time.

Revision ID: 0001
Revises:
Create Date: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id_column() -> sa.Column:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _updated_at() -> sa.Column:
    return sa.Column(
        "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "active_ingredients",
        _id_column(),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("normalized_name", sa.String(length=255), nullable=False),
        _created_at(),
        _updated_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_active_ingredients")),
        sa.UniqueConstraint("normalized_name", name=op.f("uq_active_ingredients_normalized_name")),
        sa.CheckConstraint(
            "length(btrim(name)) > 0", name=op.f("ck_active_ingredients_name_not_blank")
        ),
        sa.CheckConstraint(
            "length(normalized_name) > 0",
            name=op.f("ck_active_ingredients_normalized_name_not_blank"),
        ),
    )

    op.create_table(
        "medications",
        _id_column(),
        sa.Column("brand_name", sa.String(length=255), nullable=False),
        sa.Column("normalized_brand_name", sa.String(length=255), nullable=False),
        sa.Column("manufacturer", sa.String(length=255), nullable=True),
        _created_at(),
        _updated_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_medications")),
        sa.UniqueConstraint(
            "normalized_brand_name",
            "manufacturer",
            name=op.f("uq_medications_normalized_brand_name_manufacturer"),
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint(
            "length(btrim(brand_name)) > 0", name=op.f("ck_medications_brand_name_not_blank")
        ),
        sa.CheckConstraint(
            "length(normalized_brand_name) > 0",
            name=op.f("ck_medications_normalized_brand_name_not_blank"),
        ),
    )

    op.create_table(
        "medication_products",
        _id_column(),
        sa.Column("medication_id", sa.Uuid(), nullable=False),
        sa.Column("strength", sa.String(length=255), nullable=False),
        sa.Column("pharmaceutical_form", sa.String(length=255), nullable=False),
        sa.Column("package_description", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        _created_at(),
        _updated_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_medication_products")),
        sa.ForeignKeyConstraint(
            ["medication_id"],
            ["medications.id"],
            name=op.f("fk_medication_products_medication_id_medications"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "medication_id",
            "strength",
            "pharmaceutical_form",
            "package_description",
            name=op.f("uq_medication_products_variant"),
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'discontinued')",
            name=op.f("ck_medication_products_status"),
        ),
        sa.CheckConstraint(
            "length(btrim(strength)) > 0", name=op.f("ck_medication_products_strength_not_blank")
        ),
        sa.CheckConstraint(
            "length(btrim(pharmaceutical_form)) > 0",
            name=op.f("ck_medication_products_pharmaceutical_form_not_blank"),
        ),
    )

    op.create_table(
        "product_active_ingredients",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("active_ingredient_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("concentration_basis", sa.String(length=100), nullable=True),
        sa.PrimaryKeyConstraint(
            "product_id", "active_ingredient_id", name=op.f("pk_product_active_ingredients")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["medication_products.id"],
            name=op.f("fk_product_active_ingredients_product_id_medication_products"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["active_ingredient_id"],
            ["active_ingredients.id"],
            name=op.f("fk_product_active_ingredients_active_ingredient_id"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "amount IS NULL OR amount > 0",
            name=op.f("ck_product_active_ingredients_amount_positive"),
        ),
        sa.CheckConstraint(
            "(amount IS NULL) = (unit IS NULL)",
            name=op.f("ck_product_active_ingredients_amount_unit_together"),
        ),
    )
    op.create_index(
        op.f("ix_product_active_ingredients_active_ingredient_id"),
        "product_active_ingredients",
        ["active_ingredient_id"],
    )

    op.create_table(
        "product_identifiers",
        _id_column(),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("identifier_type", sa.String(length=32), nullable=False),
        sa.Column("identifier_value", sa.String(length=64), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_identifiers")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["medication_products.id"],
            name=op.f("fk_product_identifiers_product_id_medication_products"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "identifier_type",
            "identifier_value",
            name=op.f("uq_product_identifiers_identifier_type_identifier_value"),
        ),
        sa.CheckConstraint(
            "identifier_type IN ('gtin')", name=op.f("ck_product_identifiers_identifier_type")
        ),
        sa.CheckConstraint(
            "identifier_type <> 'gtin' OR identifier_value ~ '^[0-9]{14}$'",
            name=op.f("ck_product_identifiers_gtin_format"),
        ),
    )
    op.create_index(
        op.f("ix_product_identifiers_product_id"), "product_identifiers", ["product_id"]
    )

    op.create_table(
        "official_documents",
        _id_column(),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("document_type", sa.String(length=8), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=False),
        sa.Column("document_version", sa.String(length=100), nullable=True),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checksum", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        _created_at(),
        _updated_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_official_documents")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["medication_products.id"],
            name=op.f("fk_official_documents_product_id_medication_products"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "product_id",
            "document_type",
            "document_version",
            name=op.f("uq_official_documents_product_id_document_type_document_version"),
        ),
        sa.UniqueConstraint(
            "product_id",
            "document_type",
            "checksum",
            name=op.f("uq_official_documents_product_id_document_type_checksum"),
        ),
        sa.CheckConstraint(
            "document_type IN ('KUB', 'KT')", name=op.f("ck_official_documents_document_type")
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'current', 'superseded', 'withdrawn')",
            name=op.f("ck_official_documents_status"),
        ),
        sa.CheckConstraint(
            "length(btrim(title)) > 0", name=op.f("ck_official_documents_title_not_blank")
        ),
        sa.CheckConstraint(
            "source_url ~ '^https?://'", name=op.f("ck_official_documents_source_url_http")
        ),
        sa.CheckConstraint(
            "checksum IS NULL OR checksum ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_official_documents_checksum_sha256"),
        ),
        sa.CheckConstraint(
            "status <> 'current' OR verified_at IS NOT NULL",
            name=op.f("ck_official_documents_current_requires_verification"),
        ),
    )
    op.create_index(
        op.f("ix_official_documents_product_id_document_type_publication_date"),
        "official_documents",
        ["product_id", "document_type", "publication_date"],
    )
    op.create_index(
        op.f("uq_official_documents_one_current"),
        "official_documents",
        ["product_id", "document_type"],
        unique=True,
        postgresql_where=sa.text("status = 'current'"),
    )

    op.create_table(
        "document_sections",
        _id_column(),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("section_key", sa.String(length=64), nullable=False),
        sa.Column("heading", sa.String(length=500), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_order", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_sections")),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["official_documents.id"],
            name=op.f("fk_document_sections_document_id_official_documents"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "document_id",
            "section_order",
            name=op.f("uq_document_sections_document_id_section_order"),
        ),
        sa.UniqueConstraint(
            "document_id", "section_key", name=op.f("uq_document_sections_document_id_section_key")
        ),
        sa.CheckConstraint(
            "length(btrim(section_key)) > 0",
            name=op.f("ck_document_sections_section_key_not_blank"),
        ),
        sa.CheckConstraint(
            "section_order >= 0", name=op.f("ck_document_sections_section_order_non_negative")
        ),
        sa.CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name=op.f("ck_document_sections_page_number_positive"),
        ),
    )


def downgrade() -> None:
    # Reverse dependency order; indexes and constraints are dropped with their tables.
    op.drop_table("document_sections")
    op.drop_table("official_documents")
    op.drop_table("product_identifiers")
    op.drop_table("product_active_ingredients")
    op.drop_table("medication_products")
    op.drop_table("medications")
    op.drop_table("active_ingredients")
