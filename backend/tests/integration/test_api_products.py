"""API tests: product details, GTIN lookup and product documents (PostgreSQL)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.fixtures.fictional_catalog import FICTIONAL_GTIN_13
from tests.integration.conftest import SeededApiData

PRODUCTS = "/api/v1/products"


# --- Product details ---------------------------------------------------------------------------


def test_product_details(api_client: TestClient, api_data: SeededApiData) -> None:
    catalog = api_data.catalog
    product = catalog.kurgulin_500_tablet
    response = api_client.get(f"{PRODUCTS}/{product.id}")

    assert response.status_code == 200
    body = response.json()
    assert {key: body[key] for key in body if key not in {"active_ingredients", "documents"}} == {
        "id": str(product.id),
        "medication_id": str(catalog.kurgulin.id),
        "brand_name": "Kurgulin",
        "manufacturer": "Kurgusal İlaç Laboratuvarları (fictional)",
        "strength": "500 mg",
        "pharmaceutical_form": "film kaplı tablet",
        "package_description": "20 film kaplı tablet",
        "status": "active",
        "identifiers": [{"identifier_type": "gtin", "identifier_value": "02000000000008"}],
    }
    assert body["active_ingredients"] == [
        {
            "id": str(catalog.fiktivol.id),
            "name": "Fiktivol",
            "amount": "500",
            "unit": "mg",
            "concentration_basis": "1 film kaplı tablet",
        }
    ]


def test_product_details_include_only_public_documents(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    catalog = api_data.catalog
    documents = api_client.get(f"{PRODUCTS}/{catalog.kurgulin_500_tablet.id}").json()["documents"]
    # KÜB v2 (current) and v1 (superseded, verified); the KT draft is not exposed.
    assert [doc["id"] for doc in documents] == [str(catalog.kub_v2.id), str(catalog.kub_v1.id)]


def test_combination_product_keeps_official_strength_text(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    body = api_client.get(f"{PRODUCTS}/{api_data.catalog.demokombin_tablet.id}").json()
    assert body["strength"] == "200 mg + 50 mg"
    assert [(i["name"], i["amount"], i["unit"]) for i in body["active_ingredients"]] == [
        ("Demozin", "200", "mg"),
        ("Örnekamid", "50", "mg"),
    ]
    assert body["identifiers"] == []
    assert body["documents"] == []


def test_ingredient_without_structured_amount_returns_nulls(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    body = api_client.get(f"{PRODUCTS}/{api_data.cases.ciftli_tablet.id}").json()
    assert body["strength"] == "10 mg + 5 mg"
    assert all(
        (i["amount"], i["unit"], i["concentration_basis"]) == (None, None, None)
        for i in body["active_ingredients"]
    )


def test_missing_product_returns_404(api_client: TestClient) -> None:
    response = api_client.get(f"{PRODUCTS}/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Product not found."


# --- GTIN lookup -------------------------------------------------------------------------------


@pytest.mark.parametrize("gtin", [FICTIONAL_GTIN_13, "0" + FICTIONAL_GTIN_13])
def test_gtin_lookup_accepts_gtin13_and_canonical_gtin14(
    api_client: TestClient, api_data: SeededApiData, gtin: str
) -> None:
    response = api_client.get(f"{PRODUCTS}/by-gtin/{gtin}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(api_data.catalog.kurgulin_500_tablet.id)
    assert body["identifiers"][0]["identifier_value"] == "02000000000008"
    assert [doc["status"] for doc in body["documents"]] == ["current", "superseded"]


def test_gtin_lookup_matches_product_detail(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    by_gtin = api_client.get(f"{PRODUCTS}/by-gtin/{FICTIONAL_GTIN_13}").json()
    by_id = api_client.get(f"{PRODUCTS}/{api_data.catalog.kurgulin_500_tablet.id}").json()
    assert by_gtin == by_id


def test_unknown_valid_gtin_returns_404(api_client: TestClient) -> None:
    response = api_client.get(f"{PRODUCTS}/by-gtin/2000000000022")
    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "not_found",
        "message": "Product not found.",
        "request_id": response.headers["X-Request-ID"],
    }


@pytest.mark.parametrize(
    ("gtin", "message"),
    [
        ("2000000000009", "check digit"),
        ("12345", "8, 12, 13 or 14"),
        ("20000000000A8", "digits only"),
        ("2" * 33, "at most 32"),
    ],
)
def test_malformed_gtin_returns_validation_error(
    api_client: TestClient, gtin: str, message: str
) -> None:
    response = api_client.get(f"{PRODUCTS}/by-gtin/{gtin}")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["path", "gtin"]
    assert message in error["details"][0]["msg"]
    assert gtin not in response.text  # the submitted value is not echoed back


# --- Product documents -------------------------------------------------------------------------


def test_document_listing_returns_metadata_current_first(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    catalog = api_data.catalog
    response = api_client.get(f"{PRODUCTS}/{catalog.kurgulin_500_tablet.id}/documents")

    assert response.status_code == 200
    body = response.json()
    assert body["product_id"] == str(catalog.kurgulin_500_tablet.id)
    assert body["items"] == [
        {
            "id": str(catalog.kub_v2.id),
            "document_type": "KUB",
            "title": "Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
            "document_version": "2",
            "publication_date": "2025-03-01",
            "verified_at": "2025-03-05T09:00:00Z",
            "status": "current",
            "source_url": "https://example.invalid/kurgusal/kurgulin-500-kub-v2.pdf",
        },
        {
            "id": str(catalog.kub_v1.id),
            "document_type": "KUB",
            "title": "Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
            "document_version": "1",
            "publication_date": "2024-01-10",
            "verified_at": "2024-02-02T09:00:00Z",
            "status": "superseded",
            "source_url": "https://example.invalid/kurgusal/kurgulin-500-kub-v1.pdf",
        },
    ]


def test_document_listing_never_contains_content_or_internal_fields(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    items = api_client.get(
        f"{PRODUCTS}/{api_data.catalog.kurgulin_500_tablet.id}/documents"
    ).json()["items"]
    for item in items:
        assert not {"sections", "content", "checksum", "retrieved_at", "created_at"} & set(item)


def test_document_type_filter(api_client: TestClient, api_data: SeededApiData) -> None:
    product_id = api_data.catalog.kurgulin_500_tablet.id
    kub = api_client.get(f"{PRODUCTS}/{product_id}/documents", params={"document_type": "KUB"})
    kt = api_client.get(f"{PRODUCTS}/{product_id}/documents", params={"document_type": "KT"})

    assert [item["document_type"] for item in kub.json()["items"]] == ["KUB", "KUB"]
    # The only KT is a draft, which is not public.
    assert kt.json()["items"] == []


def test_invalid_document_type_filter_returns_validation_error(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    response = api_client.get(
        f"{PRODUCTS}/{api_data.catalog.kurgulin_500_tablet.id}/documents",
        params={"document_type": "PDF"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["loc"] == ["query", "document_type"]


def test_unverified_and_withdrawn_documents_are_not_listed(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    cases = api_data.cases
    items = api_client.get(
        f"{PRODUCTS}/{api_data.catalog.kurgulin_250_tablet.id}/documents"
    ).json()["items"]
    assert [item["id"] for item in items] == [str(cases.public_kub_250.id)]


def test_historical_versions_are_listed_with_their_own_metadata(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    items = api_client.get(
        f"{PRODUCTS}/{api_data.catalog.kurgulin_500_tablet.id}/documents"
    ).json()["items"]
    historical = [item for item in items if item["status"] == "superseded"]
    assert len(historical) == 1
    assert historical[0]["document_version"] == "1"
    assert historical[0]["source_url"].endswith("kurgulin-500-kub-v1.pdf")


def test_product_without_documents_returns_empty_list(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    product_id = api_data.catalog.demokombin_tablet.id
    assert api_client.get(f"{PRODUCTS}/{product_id}/documents").json() == {
        "product_id": str(product_id),
        "items": [],
    }


def test_documents_of_missing_product_return_404(api_client: TestClient) -> None:
    response = api_client.get(f"{PRODUCTS}/{uuid.uuid4()}/documents")
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Product not found."
