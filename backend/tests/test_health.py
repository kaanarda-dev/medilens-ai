from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from tests.factories import make_settings


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "medilens-api"}


def test_ready_returns_200_when_database_is_reachable(client: TestClient) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}


def test_ready_returns_503_when_database_is_unreachable(tmp_path: Path) -> None:
    # A SQLite file inside a directory that does not exist cannot be opened.
    unreachable = (tmp_path / "missing-dir" / "db.sqlite").as_posix()
    app = create_app(make_settings(database_url=f"sqlite+pysqlite:///{unreachable}"))
    with TestClient(app) as client:
        response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "checks": {"database": "unavailable"}}


def test_ready_failure_does_not_leak_connection_details(tmp_path: Path) -> None:
    unreachable = (tmp_path / "missing-dir" / "db.sqlite").as_posix()
    app = create_app(make_settings(database_url=f"sqlite+pysqlite:///{unreachable}"))
    with TestClient(app) as client:
        body = client.get("/api/v1/ready").text
    assert "missing-dir" not in body
    assert "sqlite" not in body.lower()


def test_health_does_not_depend_on_database(tmp_path: Path) -> None:
    unreachable = (tmp_path / "missing-dir" / "db.sqlite").as_posix()
    app = create_app(make_settings(database_url=f"sqlite+pysqlite:///{unreachable}"))
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
