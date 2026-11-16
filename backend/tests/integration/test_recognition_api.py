"""POST /api/v1/recognition/image with a scripted OCR provider (no OCR engine needed).

The provider returns fixed text so the HTTP contract, validation, error envelope, privacy
headers and catalogue matching can be tested deterministically on the seeded API database.
"""

import io
import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.services.recognition.errors import OcrTimeoutError, OcrUnavailableError
from app.services.recognition.images import ImageLimits, PreparedImage
from app.services.recognition.ocr import BoundingBox, OcrLine, OcrResult, OcrWord
from app.services.recognition.service import RecognitionRuntime

URL = "/api/v1/recognition/image"
SECRET_LINE = "Hasta: Örnek Kişi (kurgusal)"


class ScriptedProvider:
    name = "scripted"

    def __init__(self, lines: list[str] | None = None, error: Exception | None = None) -> None:
        self.lines = lines or []
        self.error = error
        self.calls = 0

    def recognize(self, image: PreparedImage, *, timeout_seconds: float) -> OcrResult:
        self.calls += 1
        if self.error:
            raise self.error
        return OcrResult(
            provider=self.name,
            provider_version="test",
            languages="tur+eng",
            rotation_degrees=0,
            lines=[
                OcrLine(
                    text=line,
                    bbox=BoundingBox(0, index * 40, 300, 30),
                    words=[OcrWord(word, 90.0, None) for word in line.split()],
                )
                for index, line in enumerate(self.lines)
            ],
            duration_ms=5,
        )


@pytest.fixture
def use_provider(api_app: FastAPI) -> Iterator:
    original = api_app.state.recognition

    def _install(provider: ScriptedProvider, **limits) -> RecognitionRuntime:
        runtime = RecognitionRuntime(
            provider=provider,
            limits=ImageLimits(
                max_bytes=limits.get("max_bytes", 2_000_000),
                max_pixels=40_000_000,
                max_side=2400,
                min_side=64,
            ),
            ocr_timeout_seconds=5,
            max_concurrency=1,
        )
        api_app.state.recognition = runtime
        return runtime

    yield _install
    api_app.state.recognition = original


def _png(colour: int = 255) -> bytes:
    image = Image.new("L", (400, 300), colour)
    if colour == 255:
        image.paste(0, (40, 40, 200, 90))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _post(client: TestClient, data: bytes, content_type: str = "image/png"):
    return client.post(URL, content=data, headers={"Content-Type": content_type})


def test_matched_result_contract(api_client: TestClient, use_provider, api_data) -> None:
    use_provider(ScriptedProvider(["KURGULİN", "500 mg", "Film Kaplı Tablet"]))
    response = _post(api_client, _png())
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["status"] == "matched" and body["reason"] is None
    top = body["candidates"][0]
    assert top["product_id"] == str(api_data.catalog.kurgulin_500_tablet.id)
    assert top["match_level"] == "exact"
    assert top["evidence"] == {
        "brand": True,
        "strength": True,
        "pharmaceutical_form": True,
        "active_ingredients": [],
        "all_active_ingredients": False,
        "manufacturer": False,
    }
    assert set(top) == {
        "product_id",
        "medication_id",
        "brand_name",
        "manufacturer",
        "strength",
        "pharmaceutical_form",
        "package_description",
        "status",
        "active_ingredients",
        "match_level",
        "evidence",
    }  # public catalogue fields only; no import provenance, no numeric score
    assert body["ocr"]["provider"] == "scripted" and body["ocr"]["status"] == "text_found"
    assert body["ocr"]["lines"][1]["words"][0] == {
        "text": "500",
        "confidence": 90.0,
        "bbox": None,
        "used_as_evidence": True,
    }
    assert body["observed"]["strengths"] == ["500 mg"]
    assert "tıbbi doğrulama değildir" in body["disclaimer"]


def test_needs_confirmation_and_not_recognized(api_client: TestClient, use_provider) -> None:
    use_provider(ScriptedProvider(["KURGULİN", "Film Kaplı Tablet"]))
    body = _post(api_client, _png()).json()
    assert body["status"] == "needs_confirmation"
    assert len(body["candidates"]) >= 2

    use_provider(ScriptedProvider(["BİLİNMEZOL 10 mg tablet"]))
    body = _post(api_client, _png()).json()
    assert (body["status"], body["reason"], body["candidates"]) == (
        "not_recognized",
        "no_catalog_match",
        [],
    )

    use_provider(ScriptedProvider([]))
    body = _post(api_client, _png()).json()
    assert (body["status"], body["reason"], body["ocr"]["status"]) == (
        "not_recognized",
        "no_text",
        "no_text",
    )


def test_blank_images_skip_ocr(api_client: TestClient, use_provider) -> None:
    provider = ScriptedProvider(["KURGULİN 500 mg film kaplı tablet"])
    use_provider(provider)
    body = _post(api_client, _png(colour=230)).json()
    assert (body["status"], body["reason"], body["ocr"]["status"]) == (
        "not_recognized",
        "blank_image",
        "skipped",
    )
    assert provider.calls == 0


@pytest.mark.parametrize(
    ("data", "content_type", "status", "code"),
    [
        (b"GIF89a....", "image/gif", 415, "unsupported_image"),
        (b"%PDF-1.7", "application/pdf", 415, "unsupported_image"),
        (b"\xff\xd8\xff" + b"x" * 50, "image/png", 415, "unsupported_image"),
        (b"", "image/png", 422, "empty_image"),
        (b"\x89PNG\r\n\x1a\n" + b"broken" * 20, "image/png", 422, "invalid_image"),
    ],
)
def test_invalid_uploads_use_the_error_envelope(
    api_client: TestClient, use_provider, data: bytes, content_type: str, status: int, code: str
) -> None:
    provider = ScriptedProvider(["KURGULİN"])
    use_provider(provider)
    response = _post(api_client, data, content_type)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert provider.calls == 0


def test_oversized_upload_is_refused(api_client: TestClient, use_provider) -> None:
    use_provider(ScriptedProvider(["KURGULİN"]), max_bytes=1000)
    response = _post(api_client, _png() + b"\x00" * 2000)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "image_too_large"


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (OcrUnavailableError("missing"), 503, "ocr_unavailable"),
        (OcrTimeoutError("slow"), 504, "ocr_timeout"),
    ],
)
def test_ocr_failures_are_reported(
    api_client: TestClient, use_provider, error: Exception, status: int, code: str
) -> None:
    use_provider(ScriptedProvider(error=error))
    response = _post(api_client, _png())
    assert response.status_code == status and response.json()["error"]["code"] == code


def test_concurrency_limit_returns_busy(api_client: TestClient, use_provider) -> None:
    runtime = use_provider(ScriptedProvider(["KURGULİN"]))
    runtime.acquire()  # the only slot is taken by another request
    try:
        response = _post(api_client, _png())
    finally:
        runtime.release()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "recognition_busy"


def test_ocr_text_is_not_logged(
    api_client: TestClient, use_provider, caplog: pytest.LogCaptureFixture
) -> None:
    use_provider(ScriptedProvider([SECRET_LINE, "KURGULİN 500 mg film kaplı tablet"]))
    with caplog.at_level(logging.DEBUG):
        assert _post(api_client, _png()).status_code == 200
    logged = " ".join(f"{record.getMessage()} {record.__dict__}" for record in caplog.records)
    assert "Örnek Kişi" not in logged and "KURGULİN" not in logged
    assert "Recognition finished" in logged
