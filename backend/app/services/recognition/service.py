"""Recognition orchestration: image → OCR → normalized text → candidates → ranked result.

Stages live in separate modules (``images``, ``ocr``, ``text``, ``ranking``); candidate
retrieval reuses ``MedicationRepository`` on the public catalogue tables only (staged import
data in ``catalog_import_*`` is never read). Nothing is persisted and no OCR text is logged.

``RecognitionRuntime`` is created once per API process: it holds the OCR provider, limits
and a semaphore that caps concurrent OCR work (excess requests get HTTP 503 immediately).
"""

import logging
import threading
import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.services.medications.repository import MedicationRepository
from app.services.recognition.errors import RecognitionBusyError
from app.services.recognition.images import ImageLimits, PreparedImage, prepare_image
from app.services.recognition.ocr import OcrProvider, OcrResult, TesseractOcrProvider
from app.services.recognition.ranking import (
    MAX_CANDIDATES,
    Candidate,
    RecognitionStatus,
    assess,
    classify,
    rank,
)
from app.services.recognition.text import (
    NormalizedText,
    candidate_phrases,
    normalize_lines,
    strengths_found,
)

logger = logging.getLogger(__name__)
RETRIEVAL_LIMIT = 50


@dataclass
class RecognitionOutcome:
    status: RecognitionStatus
    reason: str | None
    image: PreparedImage
    ocr: OcrResult
    text: NormalizedText
    candidates: list[Candidate]
    candidates_truncated: bool
    strengths_seen: list[str] = field(default_factory=list)
    processing_ms: int = 0


@dataclass
class RecognitionRuntime:
    provider: OcrProvider
    limits: ImageLimits
    ocr_timeout_seconds: float
    max_concurrency: int
    _slots: threading.BoundedSemaphore = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._slots = threading.BoundedSemaphore(self.max_concurrency)

    @classmethod
    def from_settings(cls, settings: Settings) -> "RecognitionRuntime":
        return cls(
            provider=TesseractOcrProvider(
                settings.tesseract_cmd, settings.recognition_ocr_languages
            ),
            limits=ImageLimits(
                max_bytes=settings.recognition_max_upload_mb * 1024 * 1024,
                max_pixels=settings.recognition_max_pixels,
                max_side=settings.recognition_max_side,
                min_side=settings.recognition_min_side,
            ),
            ocr_timeout_seconds=settings.recognition_ocr_timeout_seconds,
            max_concurrency=settings.recognition_max_concurrency,
        )

    def acquire(self) -> None:
        if not self._slots.acquire(blocking=False):
            raise RecognitionBusyError("Recognition is busy; try again shortly.")

    def release(self) -> None:
        self._slots.release()


def match_candidates(
    session: Session, text: NormalizedText
) -> tuple[RecognitionStatus, list[Candidate], bool]:
    """Stages 4-5 on normalized OCR text (also used by the evaluation harness)."""
    if text.is_empty:
        return "not_recognized", [], False
    products = MedicationRepository(session).find_products_by_names(
        candidate_phrases(text), limit=RETRIEVAL_LIMIT
    )
    assessed = [candidate for p in products if (candidate := assess(p, text)) is not None]
    ranked = rank(assessed)
    status = classify(ranked)
    return status, ranked[:MAX_CANDIDATES], len(ranked) > MAX_CANDIDATES


class RecognitionService:
    def __init__(self, session: Session, runtime: RecognitionRuntime) -> None:
        self.session = session
        self.runtime = runtime

    def recognize(self, data: bytes, content_type: str | None) -> RecognitionOutcome:
        started = time.monotonic()
        image = prepare_image(data, content_type, self.runtime.limits)
        if image.blank:
            ocr = OcrResult(
                provider=self.runtime.provider.name,
                provider_version=None,
                languages="",
                rotation_degrees=0,
                skipped_reason="blank_image",
            )
        else:
            self.runtime.acquire()
            try:
                ocr = self.runtime.provider.recognize(
                    image, timeout_seconds=self.runtime.ocr_timeout_seconds
                )
            finally:
                self.runtime.release()

        text = normalize_lines(ocr.usable_lines)
        status, candidates, truncated = match_candidates(self.session, text)
        if ocr.skipped_reason:
            reason: str | None = ocr.skipped_reason
        elif text.is_empty:
            reason = "no_text"
        elif not candidates:
            reason = "no_catalog_match"
        else:
            reason = None
        outcome = RecognitionOutcome(
            status=status,
            reason=reason,
            image=image,
            ocr=ocr,
            text=text,
            candidates=candidates,
            candidates_truncated=truncated,
            strengths_seen=strengths_found(text),
            processing_ms=round((time.monotonic() - started) * 1000),
        )
        # Structured, content-free log: no OCR text, no image data.
        logger.info(
            "Recognition finished",
            extra={
                "status": status,
                "reason": reason,
                "candidates": len(candidates),
                "ocr_ms": ocr.duration_ms,
                "processing_ms": outcome.processing_ms,
            },
        )
        return outcome
