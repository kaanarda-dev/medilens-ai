"""Stage 2 — OCR text extraction.

``OcrProvider`` is the extension point (a future on-device or vision-model provider can
implement it). The implemented provider runs the open-source Tesseract engine locally:

- the image is passed on **stdin** and results are read from stdout — no temporary files;
- TSV output gives words with bounding boxes and Tesseract's own per-word confidence
  (0-100). Confidences are reported exactly as Tesseract supplies them; nothing is invented;
- if the upright pass yields almost no usable text, 90°/270°/180° rotations are tried within
  the same time budget and the pass with the most usable text is kept;
- every subprocess call has a timeout derived from the request's total OCR budget.

OCR text is returned to the caller only; it is never logged or stored.
"""

import io
import os
import subprocess
import time
from dataclasses import dataclass, field
from functools import cached_property
from typing import Protocol

from PIL import Image

from app.services.recognition.errors import OcrTimeoutError, OcrUnavailableError
from app.services.recognition.images import PreparedImage

# Words below this Tesseract confidence are returned for transparency but not used as
# matching evidence.
MIN_WORD_CONFIDENCE = 45.0
# Minimum usable characters on the upright pass before rotations are tried.
MIN_USABLE_CHARACTERS = 12
ROTATIONS = (0, 90, 270, 180)
STRENGTH_SYMBOLS = frozenset({"+", "/", "%"})


@dataclass(frozen=True)
class BoundingBox:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class OcrWord:
    text: str
    confidence: float | None  # as supplied by the provider; None if it supplies none
    bbox: BoundingBox | None

    @property
    def usable(self) -> bool:
        # Stand-alone "+", "/" and "%" are kept: they are part of compound strengths
        # such as "200 mg + 50 mg".
        return (
            self.confidence is not None
            and self.confidence >= MIN_WORD_CONFIDENCE
            and (any(ch.isalnum() for ch in self.text) or self.text in STRENGTH_SYMBOLS)
        )


@dataclass(frozen=True)
class OcrLine:
    text: str
    bbox: BoundingBox | None
    words: list[OcrWord]

    @property
    def usable_text(self) -> str:
        return " ".join(word.text for word in self.words if word.usable)


@dataclass(frozen=True)
class OcrResult:
    provider: str
    provider_version: str | None
    languages: str
    rotation_degrees: int
    lines: list[OcrLine] = field(default_factory=list)
    duration_ms: int = 0
    skipped_reason: str | None = None  # e.g. "blank_image"

    @property
    def usable_lines(self) -> list[str]:
        return [line.usable_text for line in self.lines if line.usable_text]

    @property
    def has_text(self) -> bool:
        return bool(self.usable_lines)


class OcrProvider(Protocol):
    name: str

    def recognize(self, image: PreparedImage, *, timeout_seconds: float) -> OcrResult: ...


def usable_characters(lines: list[OcrLine]) -> int:
    return sum(
        len(word.text)
        for line in lines
        for word in line.words
        if word.usable and len(word.text) > 1
    )


def text_score(lines: list[OcrLine]) -> float:
    """Rotation selection only: usable characters weighted by the engine's own confidence."""
    return sum(
        len(word.text) * (word.confidence or 0) / 100
        for line in lines
        for word in line.words
        if word.usable and len(word.text) > 1
    )


def parse_tsv(tsv: str) -> list[OcrLine]:
    """Group Tesseract TSV word rows into lines (block, paragraph, line)."""
    grouped: dict[tuple[int, int, int], list[OcrWord]] = {}
    rows = tsv.splitlines()
    for row in rows[1:]:  # header
        parts = row.split("\t")
        if len(parts) < 12 or parts[0] != "5":
            continue
        text = parts[11].strip()
        if not text:
            continue
        try:
            key = (int(parts[2]), int(parts[3]), int(parts[4]))
            left, top, width, height = (int(value) for value in parts[6:10])
            confidence = float(parts[10])
        except ValueError:
            continue
        grouped.setdefault(key, []).append(
            OcrWord(
                text=text,
                confidence=confidence if confidence >= 0 else None,
                bbox=BoundingBox(left, top, width, height),
            )
        )
    lines: list[OcrLine] = []
    for key in sorted(grouped):
        words = grouped[key]
        boxes = [word.bbox for word in words if word.bbox is not None]
        bbox = None
        if boxes:
            x0 = min(box.x for box in boxes)
            y0 = min(box.y for box in boxes)
            x1 = max(box.x + box.width for box in boxes)
            y1 = max(box.y + box.height for box in boxes)
            bbox = BoundingBox(x0, y0, x1 - x0, y1 - y0)
        lines.append(OcrLine(text=" ".join(word.text for word in words), bbox=bbox, words=words))
    return lines


class TesseractOcrProvider:
    name = "tesseract"

    def __init__(self, command: str = "tesseract", languages: str = "tur+eng") -> None:
        self.command = command
        self.languages = languages

    def _run(self, args: list[str], *, data: bytes | None, timeout: float) -> str:
        environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}
        try:
            completed = subprocess.run(
                [self.command, *args],
                input=data,
                capture_output=True,
                timeout=max(timeout, 0.1),
                check=False,
                env=environment,
            )
        except FileNotFoundError as exc:
            raise OcrUnavailableError("The OCR engine (Tesseract) is not installed.") from exc
        except subprocess.TimeoutExpired as exc:
            raise OcrTimeoutError("OCR did not finish within the time limit.") from exc
        if completed.returncode != 0:
            raise OcrUnavailableError("The OCR engine failed to process the image.")
        return completed.stdout.decode("utf-8", errors="replace")

    @cached_property
    def version(self) -> str | None:
        output = self._run(["--version"], data=None, timeout=10)
        first = output.strip().splitlines()[0] if output.strip() else ""
        return first.removeprefix("tesseract ").strip() or None

    @cached_property
    def installed_languages(self) -> set[str]:
        output = self._run(["--list-langs"], data=None, timeout=10)
        return {line.strip() for line in output.splitlines()[1:] if line.strip()}

    def check_available(self) -> None:
        missing = set(self.languages.split("+")) - self.installed_languages
        if missing:
            raise OcrUnavailableError(f"OCR language data missing: {', '.join(sorted(missing))}.")

    def _ocr_pass(self, png: bytes, timeout: float) -> list[OcrLine]:
        tsv = self._run(
            ["stdin", "stdout", "-l", self.languages, "--oem", "1", "--psm", "11", "tsv"],
            data=png,
            timeout=timeout,
        )
        return parse_tsv(tsv)

    def recognize(self, image: PreparedImage, *, timeout_seconds: float) -> OcrResult:
        started = time.monotonic()
        deadline = started + timeout_seconds
        self.check_available()

        best_rotation, best_lines = 0, self._ocr_pass(image.png, timeout_seconds)
        if usable_characters(best_lines) < MIN_USABLE_CHARACTERS:
            # The upright pass found almost nothing: try every other rotation (within the
            # budget) and keep the one with the most confident text. Stopping at the first
            # rotation above the threshold would accept confident-looking garbage.
            with Image.open(io.BytesIO(image.png)) as decoded:
                upright = decoded.copy()
            best_score = text_score(best_lines)
            for rotation in ROTATIONS[1:]:
                remaining = deadline - time.monotonic()
                if remaining <= 0.5:
                    break
                buffer = io.BytesIO()
                upright.rotate(rotation, expand=True).save(buffer, format="PNG")
                lines = self._ocr_pass(buffer.getvalue(), remaining)
                score = text_score(lines)
                if score > best_score:
                    best_rotation, best_lines, best_score = rotation, lines, score

        return OcrResult(
            provider=self.name,
            provider_version=self.version,
            languages=self.languages,
            rotation_degrees=best_rotation,
            lines=best_lines,
            duration_ms=round((time.monotonic() - started) * 1000),
        )
