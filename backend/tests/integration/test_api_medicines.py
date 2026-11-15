"""API tests: GET /api/v1/medicines and GET /api/v1/medicines/{id} (PostgreSQL)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.integration.conftest import SeededApiData

SEARCH = "/api/v1/medicines"
ALL_BRANDS = {"Kurgulin", "Demokombin", "Şifalin", "Kurgu%Test", "Çiftli"}


def _brands(body: dict) -> list[str]:
    return [item["brand_name"] for item in body["items"]]


# --- Search: matching ------------------------------------------------------------------------


def test_search_by_brand_name(api_client: TestClient, api_data: SeededApiData) -> None:
    response = api_client.get(SEARCH, params={"query": "Kurgulin"})

    assert response.status_code == 200
    body = response.json()
    assert body["items"][0] == {
        "id": str(api_data.catalog.kurgulin.id),
        "brand_name": "Kurgulin",
        "manufacturer": "Kurgusal İlaç Laboratuvarları (fictional)",
    }
    assert body["total"] == 1


def test_search_by_active_ingredient(api_client: TestClient) -> None:
    body = api_client.get(SEARCH, params={"query": "Demozin"}).json()
    assert _brands(body) == ["Demokombin"]


@pytest.mark.parametrize("query", ["kurgulin", "KURGULIN", "KurGuLiN", "  kurgulin  "])
def test_search_is_case_insensitive_and_trims_whitespace(
    api_client: TestClient, query: str
) -> None:
    assert _brands(api_client.get(SEARCH, params={"query": query}).json()) == ["Kurgulin"]


@pytest.mark.parametrize("query", ["Şifa", "şifa", "SİFA", "sifa", "ŞIFA"])
def test_search_folds_turkish_characters_in_brand(api_client: TestClient, query: str) -> None:
    assert _brands(api_client.get(SEARCH, params={"query": query}).json()) == ["Şifalin"]


@pytest.mark.parametrize("query", ["Örnekamid", "ornekamid", "ÖRNEKAMİD", "ORNEK"])
def test_search_folds_turkish_characters_in_ingredient(api_client: TestClient, query: str) -> None:
    assert _brands(api_client.get(SEARCH, params={"query": query}).json()) == ["Demokombin"]


@pytest.mark.parametrize(("query", "expected"), [("gulin", "Kurgulin"), ("kombi", "Demokombin")])
def test_search_matches_partial_names(api_client: TestClient, query: str, expected: str) -> None:
    assert _brands(api_client.get(SEARCH, params={"query": query}).json()) == [expected]


def test_search_partial_ingredient_name(api_client: TestClient) -> None:
    # "fiktiv" only matches the ingredient Fiktivol, used by Kurgulin.
    assert _brands(api_client.get(SEARCH, params={"query": "fiktiv"}).json()) == ["Kurgulin"]


def test_search_returns_each_medication_once(api_client: TestClient) -> None:
    # Both Çiftli ingredients (Ortakazol, Ortakamin) match, in two products each.
    body = api_client.get(SEARCH, params={"query": "ortak"}).json()
    assert _brands(body) == ["Çiftli"]
    assert body["total"] == 1


def test_brand_matches_rank_before_ingredient_only_matches(api_client: TestClient) -> None:
    # "kurgu": Kurgulin and Kurgu%Test match by brand prefix; Şifalin only via Kurgulamin.
    brands = _brands(api_client.get(SEARCH, params={"query": "kurgu"}).json())
    assert set(brands[:2]) == {"Kurgulin", "Kurgu%Test"}
    assert brands[2:] == ["Şifalin"]


def test_exact_brand_match_ranks_first(api_client: TestClient) -> None:
    brands = _brands(api_client.get(SEARCH, params={"query": "kurgulin"}).json())
    assert brands[0] == "Kurgulin"


def test_like_wildcards_in_query_are_literal(api_client: TestClient) -> None:
    percent = api_client.get(SEARCH, params={"query": "%"}).json()
    assert _brands(percent) == ["Kurgu%Test"]
    underscore = api_client.get(SEARCH, params={"query": "_"}).json()
    assert underscore == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_sql_injection_attempt_is_treated_as_text(api_client: TestClient) -> None:
    response = api_client.get(SEARCH, params={"query": "' OR 1=1; DROP TABLE medications; --"})
    assert response.status_code == 200
    assert response.json()["total"] == 0
    # The table still exists and is queryable.
    assert api_client.get(SEARCH).json()["total"] == len(ALL_BRANDS)


def test_empty_search_result(api_client: TestClient) -> None:
    response = api_client.get(SEARCH, params={"query": "bilinmeyenkurgu"})
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


@pytest.mark.parametrize("params", [{}, {"query": ""}, {"query": "   "}])
def test_missing_or_blank_query_lists_all_medications(api_client: TestClient, params: dict) -> None:
    body = api_client.get(SEARCH, params=params).json()
    assert set(_brands(body)) == ALL_BRANDS
    assert body["total"] == len(ALL_BRANDS)


def test_search_items_expose_only_public_fields(api_client: TestClient) -> None:
    item = api_client.get(SEARCH, params={"query": "Kurgulin"}).json()["items"][0]
    assert set(item) == {"id", "brand_name", "manufacturer"}


# --- Search: pagination ----------------------------------------------------------------------


def test_pagination_pages_are_disjoint_complete_and_stable(api_client: TestClient) -> None:
    full = _brands(api_client.get(SEARCH, params={"limit": 50}).json())
    pages = [
        api_client.get(SEARCH, params={"limit": 2, "offset": offset}).json() for offset in (0, 2, 4)
    ]

    assert [len(page["items"]) for page in pages] == [2, 2, 1]
    assert all(page["total"] == len(ALL_BRANDS) for page in pages)
    assert [brand for page in pages for brand in _brands(page)] == full
    # Repeating a request returns the same order.
    assert _brands(api_client.get(SEARCH, params={"limit": 50}).json()) == full


def test_pagination_metadata_is_echoed(api_client: TestClient) -> None:
    body = api_client.get(SEARCH, params={"limit": 3, "offset": 1}).json()
    assert (body["limit"], body["offset"], body["total"]) == (3, 1, len(ALL_BRANDS))


def test_offset_beyond_results_returns_empty_page(api_client: TestClient) -> None:
    body = api_client.get(SEARCH, params={"offset": 100}).json()
    assert body["items"] == []
    assert body["total"] == len(ALL_BRANDS)


def test_default_limit_is_20(api_client: TestClient) -> None:
    assert api_client.get(SEARCH).json()["limit"] == 20


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"limit": 0}, "limit"),
        ({"limit": 51}, "limit"),
        ({"limit": "abc"}, "limit"),
        ({"offset": -1}, "offset"),
        ({"offset": 10_001}, "offset"),
        ({"query": "x" * 101}, "query"),
    ],
)
def test_invalid_search_parameters_return_validation_error(
    api_client: TestClient, params: dict, field: str
) -> None:
    response = api_client.get(SEARCH, params=params)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["query", field]
    assert error["request_id"] == response.headers["X-Request-ID"]


# --- Medication details ----------------------------------------------------------------------


def test_medication_details_with_variants(api_client: TestClient, api_data: SeededApiData) -> None:
    catalog = api_data.catalog
    response = api_client.get(f"{SEARCH}/{catalog.kurgulin.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(catalog.kurgulin.id)
    assert body["brand_name"] == "Kurgulin"
    assert body["manufacturer"] == "Kurgusal İlaç Laboratuvarları (fictional)"
    assert body["products"] == [
        {
            "id": str(catalog.kurgulin_250_tablet.id),
            "strength": "250 mg",
            "pharmaceutical_form": "film kaplı tablet",
            "package_description": "20 film kaplı tablet",
            "status": "active",
            "active_ingredients": ["Fiktivol"],
        },
        {
            "id": str(catalog.kurgulin_500_tablet.id),
            "strength": "500 mg",
            "pharmaceutical_form": "film kaplı tablet",
            "package_description": "20 film kaplı tablet",
            "status": "active",
            "active_ingredients": ["Fiktivol"],
        },
        {
            "id": str(catalog.kurgulin_syrup.id),
            "strength": "125 mg/5 ml",
            "pharmaceutical_form": "şurup",
            "package_description": "100 ml şişe",
            "status": "discontinued",
            "active_ingredients": ["Fiktivol"],
        },
    ]


def test_medication_details_lists_combination_ingredients(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    body = api_client.get(f"{SEARCH}/{api_data.catalog.demokombin.id}").json()
    assert body["manufacturer"] is None
    assert body["products"][0]["strength"] == "200 mg + 50 mg"
    assert body["products"][0]["active_ingredients"] == ["Demozin", "Örnekamid"]


def test_medication_without_products_has_empty_variant_list(
    api_client: TestClient, api_data: SeededApiData
) -> None:
    body = api_client.get(f"{SEARCH}/{api_data.cases.kurgu_percent.id}").json()
    assert body["products"] == []


def test_missing_medication_returns_404(api_client: TestClient) -> None:
    response = api_client.get(f"{SEARCH}/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Medication not found.",
            "request_id": response.headers["X-Request-ID"],
        }
    }


def test_malformed_medication_id_returns_validation_error(api_client: TestClient) -> None:
    response = api_client.get(f"{SEARCH}/not-a-uuid")
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["loc"] == ["path", "medication_id"]
