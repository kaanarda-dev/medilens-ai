"""Unit tests for the ORM metadata: tables, delete rules and constraint names (no database)."""

import pytest
from sqlalchemy import ForeignKeyConstraint, Table

from app.models import Base

EXPECTED_TABLES = {
    "active_ingredients",
    "medications",
    "medication_products",
    "product_active_ingredients",
    "product_identifiers",
    "official_documents",
    "document_sections",
    "document_audit_events",
    # Milestone 6 — catalogue data onboarding (staging, provenance, audit)
    "catalog_import_batches",
    "catalog_import_records",
    "catalog_audit_events",
}


def _foreign_key(table: Table, column: str) -> ForeignKeyConstraint:
    for constraint in table.foreign_key_constraints:
        if constraint.column_keys == [column]:
            return constraint
    raise AssertionError(f"no foreign key on {table.name}.{column}")


def test_all_expected_tables_are_registered() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES


@pytest.mark.parametrize(
    ("table", "column", "ondelete"),
    [
        # Deleting a parent must never silently remove official document history.
        ("medication_products", "medication_id", "RESTRICT"),
        ("official_documents", "product_id", "RESTRICT"),
        ("product_active_ingredients", "active_ingredient_id", "RESTRICT"),
        # Rows that only make sense with their parent are removed together with it.
        ("product_active_ingredients", "product_id", "CASCADE"),
        ("product_identifiers", "product_id", "CASCADE"),
        # Import provenance and review history can never be deleted as a side effect.
        ("catalog_import_records", "batch_id", "RESTRICT"),
        ("catalog_import_records", "published_product_id", "RESTRICT"),
        ("catalog_audit_events", "batch_id", "RESTRICT"),
        ("product_identifiers", "source_record_id", "RESTRICT"),
        ("document_sections", "document_id", "CASCADE"),
        # Audit history must never disappear with its document.
        ("document_audit_events", "document_id", "RESTRICT"),
    ],
)
def test_foreign_key_delete_rules(table: str, column: str, ondelete: str) -> None:
    assert _foreign_key(Base.metadata.tables[table], column).ondelete == ondelete


def test_every_table_has_timezone_aware_timestamps() -> None:
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if column.name.endswith("_at"):
                assert column.type.timezone is True, f"{table.name}.{column.name}"


def test_no_embedding_or_vector_columns_exist() -> None:
    column_types = {
        type(column.type).__name__.lower()
        for table in Base.metadata.tables.values()
        for column in table.columns
    }
    assert not any("vector" in name for name in column_types)
