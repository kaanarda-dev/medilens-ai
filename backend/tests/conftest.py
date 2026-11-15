"""Shared test fixtures.

Unit tests are hermetic: settings-related environment variables are cleared, ``.env``
files are ignored, and the database is an in-memory SQLite engine (no PostgreSQL needed).
Integration tests against a real PostgreSQL live in ``tests/integration``.
"""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from tests.factories import make_settings


@pytest.fixture(autouse=True)
def _isolate_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Remove every settings-related environment variable for each test."""
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def app() -> FastAPI:
    return create_app(make_settings())


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # Context manager runs the lifespan (startup/shutdown) like a real server.
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
