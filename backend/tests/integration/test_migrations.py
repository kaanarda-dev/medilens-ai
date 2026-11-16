"""Alembic migration tests on disposable PostgreSQL databases."""

from collections.abc import Callable
from contextlib import AbstractContextManager

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.pool import NullPool

from app.models import Base
from tests.integration.conftest import alembic_config

TemporaryDatabase = Callable[[str], AbstractContextManager[str]]

APPLICATION_TABLES = set(Base.metadata.tables)


def _engine(url: str) -> Engine:
    return create_engine(url, poolclass=NullPool)


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def _current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


HEAD = "0003"


def test_migrations_form_a_single_linear_chain() -> None:
    script = ScriptDirectory.from_config(alembic_config("postgresql+psycopg://unused/unused"))
    assert script.get_heads() == [HEAD]
    chain = [(rev.revision, rev.down_revision) for rev in script.walk_revisions()]
    assert chain == [("0003", "0002"), ("0002", "0001"), ("0001", None)]


def test_upgrade_downgrade_upgrade_cycle(temporary_database: TemporaryDatabase) -> None:
    with temporary_database("migrate") as url:
        config = alembic_config(url)
        engine = _engine(url)
        try:
            assert _tables(engine) == set()

            command.upgrade(config, "head")
            assert _tables(engine) == APPLICATION_TABLES
            assert _current_revision(engine) == HEAD

            command.downgrade(config, "base")
            assert _tables(engine) == set()
            assert _current_revision(engine) is None

            # A second upgrade on the downgraded database must succeed cleanly.
            command.upgrade(config, "head")
            assert _tables(engine) == APPLICATION_TABLES
        finally:
            engine.dispose()


def test_migrated_schema_matches_models(migrated_database_url: str) -> None:
    """Equivalent of ``alembic check``: no difference between migrations and models."""
    engine = _engine(migrated_database_url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(
                connection, opts={"compare_type": True, "compare_server_default": True}
            )
            assert compare_metadata(context, Base.metadata) == []
    finally:
        engine.dispose()


def test_migration_creates_expected_constraints_and_indexes(migrated_database_url: str) -> None:
    engine = _engine(migrated_database_url)
    try:
        with engine.connect() as connection:
            constraints = set(
                connection.scalars(
                    text(
                        "SELECT conname FROM pg_constraint c "
                        "JOIN pg_namespace n ON n.oid = c.connamespace "
                        "WHERE n.nspname = 'public'"
                    )
                )
            )
            indexes = set(
                connection.scalars(
                    text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
                )
            )
            partial_index = connection.scalar(
                text(
                    "SELECT indexdef FROM pg_indexes "
                    "WHERE indexname = 'uq_official_documents_one_current'"
                )
            )
            nulls_not_distinct = connection.scalar(
                text(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conname = 'uq_medication_products_variant'"
                )
            )
    finally:
        engine.dispose()

    assert {
        "fk_medication_products_medication_id_medications",
        "fk_official_documents_product_id_medication_products",
        "uq_product_identifiers_identifier_type_identifier_value",
        "ck_product_identifiers_gtin_format",
        "ck_official_documents_current_requires_verification",
        "ck_official_documents_document_type",
        # 0003 — catalogue onboarding invariants
        "uq_catalog_import_batches_batch_reference",
        "ck_catalog_import_batches_approval_complete",
        "ck_catalog_import_batches_publication_requires_authorization",
        "ck_catalog_import_records_approved_gtin_has_evidence",
        "ck_product_identifiers_imported_requires_evidence",
        "fk_product_identifiers_source_record_id",
    } <= constraints
    assert {
        "ix_product_identifiers_product_id",
        "ix_product_active_ingredients_active_ingredient_id",
        "ix_official_documents_product_id_document_type_publication_date",
        "uq_official_documents_one_current",
        "uq_catalog_import_records_batch_gtin",
        "ix_catalog_audit_events_batch_id_id",
    } <= indexes
    assert "WHERE" in partial_index and "'current'" in partial_index
    assert "NULLS NOT DISTINCT" in nulls_not_distinct


def test_no_pgvector_extension_is_installed(migrated_database_url: str) -> None:
    engine = _engine(migrated_database_url)
    try:
        with engine.connect() as connection:
            extensions = set(connection.scalars(text("SELECT extname FROM pg_extension")))
    finally:
        engine.dispose()
    assert "vector" not in extensions


def test_downgrade_of_0002_refuses_instead_of_deleting_data(
    temporary_database: TemporaryDatabase,
) -> None:
    with temporary_database("downgrade") as url:
        config = alembic_config(url)
        command.upgrade(config, "head")
        engine = _engine(url)
        try:
            with engine.begin() as connection:
                medication_id = connection.scalar(
                    text(
                        "INSERT INTO medications (brand_name, normalized_brand_name) "
                        "VALUES ('Kurgulin', 'kurgulin') RETURNING id"
                    )
                )
                product_id = connection.scalar(
                    text(
                        "INSERT INTO medication_products "
                        "(medication_id, strength, pharmaceutical_form, status) "
                        "VALUES (:m, '1 mg', 'tablet', 'active') RETURNING id"
                    ),
                    {"m": medication_id},
                )
                connection.execute(
                    text(
                        "INSERT INTO official_documents (product_id, document_type, title, status) "
                        "VALUES (:p, 'KT', 'Taslak (kurgusal)', 'draft')"
                    ),
                    {"p": product_id},
                )

            with pytest.raises(Exception, match="source_url"):
                command.downgrade(config, "0001")

            assert _current_revision(engine) == HEAD
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT count(*) FROM official_documents")) == 1
        finally:
            engine.dispose()


def test_downgrade_of_0003_refuses_while_import_batches_exist(
    temporary_database: TemporaryDatabase,
) -> None:
    with temporary_database("downgrade3") as url:
        config = alembic_config(url)
        command.upgrade(config, "head")
        engine = _engine(url)
        try:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO catalog_import_batches (batch_reference, status,"
                        " source_organization, source_title, source_type, acquired_on,"
                        " authorization_status, original_filename, file_format, file_sha256,"
                        " manifest_sha256, operator, imported_by, record_count) VALUES"
                        " ('KURGU-001', 'staged', 'Kurgusal kurum', 'Kurgusal liste',"
                        " 'fictional_test', '2026-11-16', 'not_applicable', 'a.csv', 'csv',"
                        " :sha, :sha, 'Operatör', 'Operatör', 1)"
                    ),
                    {"sha": "a" * 64},
                )

            with pytest.raises(Exception, match="Refusing to downgrade 0003"):
                command.downgrade(config, "0002")

            assert _current_revision(engine) == HEAD
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT count(*) FROM catalog_import_batches")) == 1
        finally:
            engine.dispose()
