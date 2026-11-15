"""API infrastructure tests: sessions, read-only transactions, N+1 guards, errors, logging."""

import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.db.session import get_read_only_db
from app.main import create_app
from app.models import Medication
from app.services.medications.catalog import MedicationCatalog
from tests.factories import make_settings
from tests.fixtures.fictional_catalog import FICTIONAL_GTIN_13
from tests.integration.conftest import SeededApiData, count_queries

# --- Session lifecycle -------------------------------------------------------------------------


def test_sessions_are_returned_to_the_pool_after_every_request(
    api_app: FastAPI, api_client: TestClient, api_data: SeededApiData
) -> None:
    catalog = api_data.catalog
    urls = [
        "/api/v1/medicines?query=kurgu",
        f"/api/v1/medicines/{catalog.kurgulin.id}",
        f"/api/v1/products/{catalog.kurgulin_500_tablet.id}",
        f"/api/v1/products/by-gtin/{FICTIONAL_GTIN_13}",
        f"/api/v1/products/{catalog.kurgulin_500_tablet.id}/documents",
        f"/api/v1/documents/{catalog.kub_v2.id}/sections",
        "/api/v1/products/by-gtin/2000000000009",  # 422
        f"/api/v1/documents/{catalog.kt_draft.id}/sections",  # 404
    ]
    for url in urls:
        api_client.get(url)
    assert api_app.state.db_engine.pool.checkedout() == 0


def test_session_is_released_when_the_handler_fails(
    api_app: FastAPI, api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("simulated failure with secret detail")

    monkeypatch.setattr(MedicationCatalog, "search", boom)
    response = api_client.get("/api/v1/medicines")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret detail" not in response.text
    assert api_app.state.db_engine.pool.checkedout() == 0


def test_api_sessions_are_read_only(api_app: FastAPI) -> None:
    request = Request({"type": "http", "app": api_app})
    dependency = get_read_only_db(request)
    session = next(dependency)
    try:
        with pytest.raises(InternalError, match="read-only transaction"):
            session.execute(
                text("INSERT INTO active_ingredients (name, normalized_name) VALUES ('x', 'x')")
            )
    finally:
        dependency.close()
    assert api_app.state.db_engine.pool.checkedout() == 0


def test_session_dependency_can_be_overridden(
    migrated_database_url: str, db_session: Session
) -> None:
    """Tests can inject their own session (here: one with uncommitted data)."""
    db_session.add(Medication(brand_name="Geçicimed", normalized_brand_name="gecicimed"))
    db_session.flush()

    app = create_app(make_settings(database_url=migrated_database_url))

    def override() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_read_only_db] = override
    try:
        with TestClient(app) as client:
            body = client.get("/api/v1/medicines", params={"query": "gecici"}).json()
    finally:
        app.state.db_engine.dispose()
    assert [item["brand_name"] for item in body["items"]] == ["Geçicimed"]


# --- N+1 query regression guards ---------------------------------------------------------------


def _query_count(app: FastAPI, client: TestClient, url: str) -> int:
    with count_queries(app.state.db_engine) as statements:
        assert client.get(url).status_code == 200
    return len(statements)


def test_medication_detail_query_count_does_not_grow_with_variants(
    api_app: FastAPI, api_client: TestClient, api_data: SeededApiData
) -> None:
    catalog = api_data.catalog
    three_variants = _query_count(api_app, api_client, f"/api/v1/medicines/{catalog.kurgulin.id}")
    one_variant = _query_count(api_app, api_client, f"/api/v1/medicines/{catalog.demokombin.id}")
    assert three_variants == one_variant
    assert three_variants <= 5


def test_search_query_count_does_not_grow_with_result_size(
    api_app: FastAPI, api_client: TestClient
) -> None:
    many = _query_count(api_app, api_client, "/api/v1/medicines?limit=50")
    one = _query_count(api_app, api_client, "/api/v1/medicines?limit=1")
    assert many == one
    assert many <= 3  # read-only setup + count + page


def test_product_detail_query_count_is_constant(
    api_app: FastAPI, api_client: TestClient, api_data: SeededApiData
) -> None:
    catalog = api_data.catalog
    with_documents = _query_count(
        api_app, api_client, f"/api/v1/products/{catalog.kurgulin_500_tablet.id}"
    )
    with_two_ingredients = _query_count(
        api_app, api_client, f"/api/v1/products/{catalog.demokombin_tablet.id}"
    )
    by_gtin = _query_count(api_app, api_client, f"/api/v1/products/by-gtin/{FICTIONAL_GTIN_13}")
    assert with_documents == with_two_ingredients == by_gtin
    assert with_documents <= 6


# --- Errors and logging -------------------------------------------------------------------------


def test_error_envelope_shape_is_stable_across_endpoints(api_client: TestClient) -> None:
    responses = [
        api_client.get("/api/v1/medicines/00000000-0000-0000-0000-000000000000"),
        api_client.get("/api/v1/products/00000000-0000-0000-0000-000000000000"),
        api_client.get("/api/v1/documents/00000000-0000-0000-0000-000000000000/sections"),
        api_client.get("/api/v1/medicines?limit=0"),
        api_client.get("/api/v1/products/by-gtin/abc"),
    ]
    for response in responses:
        body = response.json()
        assert set(body) == {"error"}
        assert {"code", "message", "request_id"} <= set(body["error"])
        assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_write_methods_are_not_allowed(api_client: TestClient, api_data: SeededApiData) -> None:
    for method in ("post", "put", "patch", "delete"):
        response = api_client.request(
            method, f"/api/v1/products/{api_data.catalog.kurgulin_500_tablet.id}"
        )
        assert response.status_code == 405
        assert response.json()["error"]["code"] == "method_not_allowed"


def test_search_terms_are_not_logged(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    api_client.get("/api/v1/medicines", params={"query": "gizliaramaterimi"})
    # Only server-side records: the test client's own HTTP library logs the full URL.
    server_records = [r for r in caplog.records if not r.name.startswith("httpx")]
    assert any(r.getMessage() == "request completed" for r in server_records)
    for record in server_records:
        assert "gizliaramaterimi" not in record.getMessage()
        assert "gizliaramaterimi" not in str(record.__dict__)


def test_openapi_documents_all_medication_endpoints(api_client: TestClient) -> None:
    paths = api_client.get("/api/v1/openapi.json").json()["paths"]
    assert {
        "/api/v1/medicines",
        "/api/v1/medicines/{medication_id}",
        "/api/v1/products/{product_id}",
        "/api/v1/products/by-gtin/{gtin}",
        "/api/v1/products/{product_id}/documents",
        "/api/v1/documents/{document_id}/sections",
    } <= set(paths)
    for path in paths.values():
        for operation in path.values():
            assert set(operation) >= {"summary", "responses"}
            if "422" in operation["responses"]:
                schema = operation["responses"]["422"]["content"]["application/json"]["schema"]
                assert schema == {"$ref": "#/components/schemas/ErrorResponse"}
