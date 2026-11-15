from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient


def test_unknown_route_returns_404_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Not Found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_wrong_method_returns_405_envelope(client: TestClient) -> None:
    response = client.post("/api/v1/health")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_validation_error_returns_422_without_echoing_input(app: FastAPI) -> None:
    @app.get("/_test/items/{item_id}")
    def read_item(item_id: int) -> dict[str, int]:
        return {"item_id": item_id}

    with TestClient(app) as client:
        response = client.get("/_test/items/sensitive-value")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["path", "item_id"]
    assert "input" not in error["details"][0]
    assert "sensitive-value" not in response.text


def test_unhandled_exception_returns_generic_500(app: FastAPI) -> None:
    @app.get("/_test/boom")
    def boom() -> None:
        raise RuntimeError("internal secret detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/_test/boom", headers={"Origin": "http://localhost:8081"})

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert error["message"] == "An unexpected error occurred."
    assert error["request_id"] == response.headers["X-Request-ID"]
    assert "internal secret detail" not in response.text
    # CORS headers are still present so browser clients can read the error.
    assert response.headers["access-control-allow-origin"] == "http://localhost:8081"


def test_http_exception_detail_is_preserved(app: FastAPI) -> None:
    @app.get("/_test/teapot")
    def teapot() -> None:
        raise HTTPException(status_code=418, detail="Custom message")

    with TestClient(app) as client:
        response = client.get("/_test/teapot")

    assert response.status_code == 418
    assert response.json()["error"] == {
        "code": "im_a_teapot",
        "message": "Custom message",
        "request_id": response.headers["X-Request-ID"],
    }
