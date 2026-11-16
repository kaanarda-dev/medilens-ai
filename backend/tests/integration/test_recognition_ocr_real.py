"""Real OCR (Tesseract) on the labelled fictional dataset + the catalogue matcher.

Skipped when the Tesseract binary or its Turkish language data is not installed (e.g. on a
developer machine without it). It runs in CI and in the backend Docker image, which install
``tesseract-ocr`` and ``tesseract-ocr-tur``. The fixtures are synthetic; passing here says
nothing about real-world package recognition accuracy.
"""

import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.recognition.ocr import TesseractOcrProvider
from tests.fixtures.recognition_catalog import seed_recognition_catalog
from tests.tools.recognition_eval import DATASET_DIR, evaluate


def _tesseract_ready() -> bool:
    if shutil.which("tesseract") is None:
        return False
    output = subprocess.run(
        ["tesseract", "--list-langs"], capture_output=True, text=True, check=False
    ).stdout
    return "tur" in output.split()


pytestmark = pytest.mark.skipif(
    not _tesseract_ready(), reason="Tesseract with Turkish language data is not installed"
)


def test_fictional_dataset_evaluation(db_session: Session) -> None:
    ids = seed_recognition_catalog(db_session)
    report = evaluate(db_session, TesseractOcrProvider(), ids)
    by_id = {case["id"]: case for case in report["cases"]}

    # False-positive identification is the most serious failure.
    assert report["false_positives"] == []
    assert report["unexpected_candidates"] == []
    # Ambiguous evidence is never auto-matched.
    assert report["ambiguous_handled"] == 1.0
    # Real OCR reads the synthetic package text, including Turkish characters and rotation.
    assert by_id["turkish_characters"]["ocr_token_recall"] == 1.0
    assert by_id["rotated_90"]["rotation_degrees"] == 270
    assert report["ocr_token_recall"] >= 0.9
    mismatches = {
        c["id"]: c["status"] for c in report["cases"] if c["status"] != c["expected_status"]
    }
    assert mismatches == {}


def test_api_with_real_ocr(api_client: TestClient, api_data) -> None:
    data = (DATASET_DIR / "clear_exact.png").read_bytes()
    response = api_client.post(
        "/api/v1/recognition/image", content=data, headers={"Content-Type": "image/png"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ocr"]["provider"] == "tesseract"
    assert body["status"] == "matched"
    assert body["candidates"][0]["product_id"] == str(api_data.catalog.kurgulin_500_tablet.id)
    confidences = [w["confidence"] for line in body["ocr"]["lines"] for w in line["words"]]
    assert all(c is None or 0 <= c <= 100 for c in confidences)
