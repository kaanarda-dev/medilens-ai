"""Database outages surface as HTTP 503 (``database_unavailable``) on every data endpoint.

Clients (the mobile app) can then show a "service unavailable, try again" state instead of a
generic server error; connection details are never returned or logged.
"""

import logging
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.factories import make_settings

GTIN = "02000001000014"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    # A SQLite file inside a directory that does not exist cannot be opened.
    unreachable = (tmp_path / "missing-dir" / "db.sqlite").as_posix()
    app = create_app(make_settings(database_url=f"sqlite+pysqlite:///{unreachable}"))
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/v1/medicines?query=kurgulin", None),
        ("GET", f"/api/v1/products/by-gtin/{GTIN}", None),
        ("GET", f"/api/v1/products/{uuid.uuid4()}", None),
        ("GET", f"/api/v1/documents/{uuid.uuid4()}/sections", None),
        (
            "POST",
            "/api/v1/assistant/ask",
            {"product_id": str(uuid.uuid4()), "question": "Nasıl saklanır?"},
        ),
    ],
)
def test_data_endpoints_return_503_without_details(
    client: TestClient, method: str, path: str, body: dict | None
) -> None:
    response = client.request(method, path, json=body)
    assert response.status_code == 503, response.text
    error = response.json()["error"]
    assert error["code"] == "database_unavailable"
    assert response.headers["Retry-After"] == "5"
    assert "missing-dir" not in response.text
    assert "sqlite" not in response.text.lower()


def test_outage_is_logged_without_connection_details(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        client.get("/api/v1/medicines?query=kurgulin")
    records = [r for r in caplog.records if r.getMessage() == "Database unavailable"]
    assert len(records) == 1
    assert records[0].error_type == "OperationalError"
    assert all("missing-dir" not in r.getMessage() for r in caplog.records)
