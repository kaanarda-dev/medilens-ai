"""API tests: GET /api/v1/documents/{id}/sections and the public visibility policy."""

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.fixtures.fictional_catalog import FICTIONAL_TEXT
from tests.integration.conftest import SeededApiData


def _sections_url(document_id: uuid.UUID) -> str:
    return f"/api/v1/documents/{document_id}/sections"


def test_sections_are_returned_in_section_order(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    document = api_data.catalog.kub_v2  # sections were inserted in reverse order
    response = api_client.get(_sections_url(document.id))

    assert response.status_code == 200
    body = response.json()
    assert body["document_id"] == str(document.id)
    assert body["document_type"] == "KUB"
    assert body["status"] == "current"
    assert [item["section_order"] for item in body["items"]] == [0, 1, 2]
    assert body["items"][0] == {
        "section_key": "1",
        "heading": "KÜB v2 — Bölüm 1 (kurgusal)",
        "content": FICTIONAL_TEXT,
        "page_number": 1,
        "section_order": 0,
    }


def test_sections_of_verified_superseded_version_are_available(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    response = api_client.get(_sections_url(api_data.catalog.kub_v1.id))
    assert response.status_code == 200
    assert response.json()["status"] == "superseded"
    assert len(response.json()["items"]) == 2


@pytest.mark.parametrize(
    "document_attr",
    [
        "catalog.kt_draft",  # draft
        "cases.withdrawn_kt_250",  # withdrawn (even though verified)
        "cases.unverified_superseded_kub_250",  # superseded but never verified
    ],
)
def test_non_public_documents_are_indistinguishable_from_missing(
    api_client: TestClient, api_data: SeededApiData, document_attr: str
) -> None:
    group, name = document_attr.split(".")
    document = getattr(getattr(api_data, group), name)

    hidden = api_client.get(_sections_url(document.id))
    missing = api_client.get(_sections_url(uuid.uuid4()))

    assert hidden.status_code == missing.status_code == 404
    hidden_error = {k: v for k, v in hidden.json()["error"].items() if k != "request_id"}
    missing_error = {k: v for k, v in missing.json()["error"].items() if k != "request_id"}
    assert hidden_error == missing_error == {"code": "not_found", "message": "Document not found."}
    assert FICTIONAL_TEXT not in hidden.text


def test_malformed_document_id_returns_validation_error(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/documents/123/sections")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
