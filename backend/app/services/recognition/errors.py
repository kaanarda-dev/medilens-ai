"""Recognition errors. Each carries a stable ``code`` and the HTTP status the API uses."""


class RecognitionError(Exception):
    code = "recognition_error"
    status_code = 500

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code

    @property
    def message(self) -> str:
        return str(self)


class UnsupportedImageError(RecognitionError):
    """Not a JPEG/PNG (declared type or file signature)."""

    code = "unsupported_image"
    status_code = 415


class ImageTooLargeError(RecognitionError):
    code = "image_too_large"
    status_code = 413


class InvalidImageError(RecognitionError):
    """Empty, corrupted, truncated, too small or too many pixels."""

    code = "invalid_image"
    status_code = 422


class OcrUnavailableError(RecognitionError):
    """The OCR engine is not installed or failed to run."""

    code = "ocr_unavailable"
    status_code = 503


class RecognitionBusyError(RecognitionError):
    code = "recognition_busy"
    status_code = 503


class OcrTimeoutError(RecognitionError):
    code = "ocr_timeout"
    status_code = 504
