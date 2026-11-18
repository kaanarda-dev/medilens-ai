"""Oversized JSON request bodies are refused (HTTP 413) before being buffered."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.factories import make_settings

ASK = "/api/v1/assistant/ask"


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(make_settings(request_max_body_kb=1))
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def _payload(size: int) -> bytes:
    question = "a" * size
    return f'{{"product_id": "{uuid.uuid4()}", "question": "{question}"}}'.encode()


def test_declared_oversized_body_is_refused(client: TestClient) -> None:
    response = client.post(
        ASK, content=_payload(4000), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    error = response.json()["error"]
    assert error["code"] == "request_too_large"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_chunked_oversized_body_is_refused_while_reading(client: TestClient) -> None:
    body = _payload(4000)

    def chunks() -> Iterator[bytes]:
        for start in range(0, len(body), 256):
            yield body[start : start + 256]

    response = client.post(ASK, content=chunks(), headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_invalid_content_length_is_rejected(client: TestClient) -> None:
    response = client.post(
        ASK, content=b"{}", headers={"Content-Type": "application/json", "Content-Length": "-1"}
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_content_length"


def test_small_bodies_pass_through(client: TestClient) -> None:
    # Reaches validation (question too long for the schema) rather than the size limit.
    response = client.post(ASK, content=_payload(600), headers={"Content-Type": "application/json"})
    assert response.status_code == 422


def test_photo_uploads_keep_their_own_limit(client: TestClient) -> None:
    # 2 KiB > the 1 KiB JSON limit, but recognition enforces its own (MB) limit instead.
    response = client.post(
        "/api/v1/recognition/image", content=b"\x00" * 2048, headers={"Content-Type": "image/png"}
    )
    assert response.status_code != 413
