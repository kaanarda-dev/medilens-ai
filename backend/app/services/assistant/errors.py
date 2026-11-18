"""Assistant errors (each carries a stable ``code`` and the HTTP status the API uses)."""


class AssistantError(Exception):
    code = "assistant_error"
    status_code = 500

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code

    @property
    def message(self) -> str:
        return str(self)


class ProductNotFoundError(AssistantError):
    code = "not_found"
    status_code = 404


class AssistantTimeoutError(AssistantError):
    code = "assistant_timeout"
    status_code = 504


class GenerationError(AssistantError):
    """The optional LLM failed or produced output that did not pass validation."""

    code = "generation_failed"
    status_code = 502
