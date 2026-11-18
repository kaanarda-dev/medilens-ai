"""Stage 1 — image validation and preprocessing (in memory only; nothing is written to disk).

Checks, in order:
1. declared content type is JPEG or PNG and the file signature agrees;
2. size limits (non-empty, at most ``max_bytes``) — enforced while reading the request;
3. header-only decode: format, dimensions, pixel budget (decompression-bomb guard) — before
   any pixel data is decoded;
4. full decode inside a guarded block (truncated / corrupted files are rejected).

Preprocessing for OCR: EXIF orientation applied, converted to 8-bit greyscale, downscaled
so the longest side is at most ``max_side`` (or upscaled up to 2x when very small, which
helps small package text), and encoded as lossless PNG for the OCR engine. A uniform
(blank) image is reported as such so OCR can be skipped.
"""

import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError

from app.services.recognition.errors import (
    ImageTooLargeError,
    InvalidImageError,
    UnsupportedImageError,
)

SUPPORTED_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG"}
_SIGNATURES = {"JPEG": (b"\xff\xd8\xff",), "PNG": (b"\x89PNG\r\n\x1a\n",)}
UPSCALE_BELOW = 1200
BLANK_RANGE = 12  # max - min grey level below which an image is considered blank


@dataclass(frozen=True)
class ImageLimits:
    max_bytes: int
    max_pixels: int
    max_side: int
    min_side: int


@dataclass(frozen=True)
class PreparedImage:
    """Greyscale PNG ready for OCR plus metadata (no pixels of the original are kept)."""

    png: bytes
    source_format: str
    original_width: int
    original_height: int
    width: int
    height: int
    blank: bool


def declared_format(content_type: str | None) -> str:
    media_type = (content_type or "").split(";", 1)[0].strip().lower()
    if media_type not in SUPPORTED_TYPES:
        raise UnsupportedImageError("Only JPEG and PNG images are supported.")
    return SUPPORTED_TYPES[media_type]


def check_size(size: int, limits: ImageLimits) -> None:
    if size == 0:
        raise InvalidImageError("The image is empty.", code="empty_image")
    if size > limits.max_bytes:
        raise ImageTooLargeError(f"The image exceeds the maximum size of {limits.max_bytes} bytes.")


def prepare_image(data: bytes, content_type: str | None, limits: ImageLimits) -> PreparedImage:
    expected = declared_format(content_type)
    check_size(len(data), limits)
    if not data.startswith(_SIGNATURES[expected]):
        raise UnsupportedImageError("The file content does not match the declared image type.")

    with warnings.catch_warnings():
        # Pillow warns (and later raises) for very large images; treat any warning as fatal.
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(io.BytesIO(data)) as image:
                if image.format != expected:
                    raise UnsupportedImageError("The file content does not match its type.")
                width, height = image.size
                if width * height > limits.max_pixels:
                    raise InvalidImageError(
                        "The image has too many pixels.", code="image_dimensions_too_large"
                    )
                if min(width, height) < limits.min_side:
                    raise InvalidImageError("The image is too small.", code="image_too_small")
                image.load()  # full decode: raises for truncated / corrupted data
                oriented = ImageOps.exif_transpose(image)
                grey = oriented.convert("L")
        except (UnsupportedImageError, InvalidImageError):
            raise
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
            raise InvalidImageError("The image is corrupted or cannot be decoded.") from exc
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise InvalidImageError(
                "The image has too many pixels.", code="image_dimensions_too_large"
            ) from exc

    longest = max(grey.size)
    if longest > limits.max_side:
        scale = limits.max_side / longest
    elif longest < UPSCALE_BELOW:
        scale = min(2.0, UPSCALE_BELOW / longest)
    else:
        scale = 1.0
    if scale != 1.0:
        size = (max(1, round(grey.width * scale)), max(1, round(grey.height * scale)))
        grey = grey.resize(size, Image.Resampling.LANCZOS)

    low, high = ImageStat.Stat(grey).extrema[0]
    buffer = io.BytesIO()
    grey.save(buffer, format="PNG", optimize=False)
    return PreparedImage(
        png=buffer.getvalue(),
        source_format=expected,
        original_width=width,
        original_height=height,
        width=grey.width,
        height=grey.height,
        blank=(high - low) < BLANK_RANGE,
    )
