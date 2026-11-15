from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app
from tests.factories import make_settings


def test_app_starts_and_shuts_down_cleanly() -> None:
    app = create_app(make_settings())
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert app.state.settings.app_env.value == "test"


def test_api_routes_are_mounted_under_v1_prefix(app: FastAPI) -> None:
    assert app.url_path_for("health") == "/api/v1/health"
    assert app.url_path_for("ready") == "/api/v1/ready"


def test_openapi_docs_available_outside_production(client: TestClient) -> None:
    schema = client.get("/api/v1/openapi.json")
    assert schema.status_code == 200
    assert "/api/v1/health" in schema.json()["paths"]
    assert client.get("/docs").status_code == 200


def test_openapi_docs_disabled_by_default_in_production() -> None:
    app = create_app(make_settings(app_env="production"))
    with TestClient(app) as client:
        assert client.get("/api/v1/openapi.json").status_code == 404
        assert client.get("/docs").status_code == 404


def test_request_id_is_generated_and_returned(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    request_id = response.headers.get("X-Request-ID")
    assert request_id
    assert len(request_id) == 32


def test_safe_incoming_request_id_is_preserved(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "mobile-abc.123"})
    assert response.headers["X-Request-ID"] == "mobile-abc.123"


def test_unsafe_incoming_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "bad id\twith<script>"})
    assert response.headers["X-Request-ID"] != "bad id\twith<script>"


def test_cors_allows_configured_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={"Origin": "http://localhost:8081", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:8081"


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_cors_disabled_when_no_origins_configured() -> None:
    app = create_app(make_settings(cors_origins=[]))
    with TestClient(app) as client:
        response = client.get("/api/v1/health", headers={"Origin": "http://localhost:8081"})
    assert "access-control-allow-origin" not in response.headers
