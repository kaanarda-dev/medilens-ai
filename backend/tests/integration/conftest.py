"""PostgreSQL integration test infrastructure.

All tests in this directory require TEST_DATABASE_URL (a PostgreSQL URL whose user may
CREATE DATABASE). They are skipped when it is not set.

Isolation:
- ``migrated_engine`` (session scope) creates a uniquely named, disposable database,
  migrates it to ``head`` with Alembic and drops it at the end of the run.
- ``db_session`` wraps each test in a transaction that is always rolled back.
- ``temporary_database`` gives migration tests their own empty database.
- ``api_data`` (session scope) is a separate disposable database seeded once with the
  fictional catalogue and *committed*, so API tests exercise the real request-scoped
  session dependency, connection pool and read-only transactions.

The database named in TEST_DATABASE_URL is only used to issue CREATE/DROP DATABASE.
"""

import os
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.db.session import create_db_engine
from app.main import create_app
from tests.factories import make_settings
from tests.fixtures.fictional_catalog import (
    ApiCases,
    FictionalCatalog,
    seed_api_cases,
    seed_fictional_catalog,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    integration_dir = Path(__file__).parent
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL is not set")
    for item in items:
        if integration_dir in item.path.parents:
            item.add_marker(pytest.mark.integration)
            if not TEST_DATABASE_URL:
                item.add_marker(skip)


def alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = database_url
    config.attributes["configure_logger"] = False  # keep the test process's logging intact
    return config


@contextmanager
def _temporary_database(label: str) -> Iterator[str]:
    assert TEST_DATABASE_URL is not None
    base_url = make_url(TEST_DATABASE_URL)
    name = f"medilens_test_{label}_{uuid.uuid4().hex[:10]}"
    admin = create_engine(base_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield base_url.set(database=name).render_as_string(hide_password=False)
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def temporary_database() -> Callable[[str], AbstractContextManager[str]]:
    return _temporary_database


@pytest.fixture(scope="session")
def migrated_database_url() -> Iterator[str]:
    with _temporary_database("schema") as url:
        command.upgrade(alembic_config(url), "head")
        yield url


@pytest.fixture(scope="session")
def migrated_engine(migrated_database_url: str) -> Iterator[Engine]:
    # Same engine configuration as the application (UTC session time zone, pool settings).
    engine = create_db_engine(make_settings(database_url=migrated_database_url))
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(migrated_engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after the test, keeping tests independent."""
    connection = migrated_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def assert_violates(db_session: Session) -> Callable[..., None]:
    """Assert that ``action`` fails with an IntegrityError on the named constraint.

    The action runs inside a SAVEPOINT, so the session stays usable afterwards.
    """

    def _assert(constraint_name: str, action: Callable[[], object]) -> None:
        with pytest.raises(IntegrityError) as exc_info, db_session.begin_nested():
            action()
            db_session.flush()
        assert exc_info.value.orig is not None
        actual = exc_info.value.orig.diag.constraint_name
        assert actual == constraint_name, f"expected {constraint_name}, got {actual}"

    return _assert


# --- Public API test infrastructure ------------------------------------------------------


@dataclass(frozen=True)
class SeededApiData:
    database_url: str
    catalog: FictionalCatalog
    cases: ApiCases


@pytest.fixture(scope="session")
def api_data() -> Iterator[SeededApiData]:
    with _temporary_database("api") as url:
        command.upgrade(alembic_config(url), "head")
        engine = create_db_engine(make_settings(database_url=url))
        try:
            # expire_on_commit=False keeps ids/attributes readable after the session closes.
            with Session(engine, expire_on_commit=False) as session:
                catalog = seed_fictional_catalog(session)
                cases = seed_api_cases(session, catalog)
                session.commit()
        finally:
            engine.dispose()
        yield SeededApiData(database_url=url, catalog=catalog, cases=cases)


@pytest.fixture(scope="session")
def api_app(api_data: SeededApiData) -> Iterator[FastAPI]:
    app = create_app(make_settings(database_url=api_data.database_url))
    yield app
    app.state.db_engine.dispose()


@pytest.fixture
def api_client(api_app: FastAPI) -> Iterator[TestClient]:
    api_app.dependency_overrides.clear()
    with TestClient(api_app, raise_server_exceptions=False) as client:
        yield client
    api_app.dependency_overrides.clear()


@contextmanager
def count_queries(engine: Engine) -> Iterator[list[str]]:
    """Collect every SQL statement sent through ``engine`` while the block runs."""
    statements: list[str] = []

    def _record(_conn, _cursor, statement, _params, _context, _executemany) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", _record)
