"""Integration tests against a real PostgreSQL instance.

Skipped unless TEST_DATABASE_URL is set, e.g.::

    TEST_DATABASE_URL=postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens pytest
"""

import os

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import check_database_connection, get_db
from app.main import create_app
from tests.factories import make_settings

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL is not set"),
]


def test_postgres_readiness_reports_ok() -> None:
    app = create_app(make_settings(database_url=TEST_DATABASE_URL))
    with TestClient(app) as client:
        response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}


def test_postgres_engine_uses_psycopg_driver() -> None:
    app = create_app(make_settings(database_url=TEST_DATABASE_URL))
    engine = app.state.db_engine
    assert engine.dialect.name == "postgresql"
    assert engine.dialect.driver == "psycopg"
    assert check_database_connection(engine) is True
    engine.dispose()


def test_request_scoped_session_executes_queries() -> None:
    app = create_app(make_settings(database_url=TEST_DATABASE_URL))

    @app.get("/_test/db")
    def db_probe(db: Session = Depends(get_db)) -> dict[str, str]:
        version = db.execute(text("SHOW server_version")).scalar_one()
        return {"server_version": str(version)}

    with TestClient(app) as client:
        response = client.get("/_test/db")
    assert response.status_code == 200
    assert response.json()["server_version"]
