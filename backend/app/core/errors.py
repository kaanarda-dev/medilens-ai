"""Centralized error handling.

All errors are returned in a single envelope::

    {"error": {"code": "not_found", "message": "Not Found", "request_id": "..."}}

Internal details (exception messages, stack traces, submitted input values) are never
exposed to clients.
"""

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_context import get_request_id
from app.schemas.errors import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)


def _status_code_slug(status_code: int) -> str:
    try:
        phrase = HTTPStatus(status_code).phrase
    except ValueError:
        return "error"
    return phrase.lower().replace(" ", "_").replace("-", "_").replace("'", "")


def _status_phrase(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return "Error"


def error_response(
    status_code: int,
    *,
    code: str | None = None,
    message: str | None = None,
    details: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(
            code=code or _status_code_slug(status_code),
            message=message or _status_phrase(status_code),
            request_id=get_request_id(),
            details=details,
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(exclude_none=True),
        headers=headers,
    )


def internal_error_response() -> JSONResponse:
    return error_response(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        code="internal_error",
        message="An unexpected error occurred.",
    )


async def http_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    message = exc.detail if isinstance(exc.detail, str) else None
    return error_response(exc.status_code, message=message, headers=exc.headers)


async def validation_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Deliberately omit the "input" field so submitted values are never echoed back.
    details = [
        {"loc": list(err.get("loc", ())), "msg": err.get("msg", ""), "type": err.get("type", "")}
        for err in exc.errors()
    ]
    return error_response(
        422,
        code="validation_error",
        message="Request validation failed.",
        details=details,
    )


REQUEST_TOO_LARGE_MESSAGE = "The request body is too large."


class RequestTooLargeError(StarletteHTTPException):
    """Raised while a request body is read once it exceeds the configured limit."""

    def __init__(self) -> None:
        super().__init__(413, detail=REQUEST_TOO_LARGE_MESSAGE)


def request_too_large_response() -> JSONResponse:
    return error_response(413, code="request_too_large", message=REQUEST_TOO_LARGE_MESSAGE)


async def request_too_large_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestTooLargeError)
    return request_too_large_response()


async def database_unavailable_handler(_: Request, exc: Exception) -> JSONResponse:
    """Connection failures / cancelled statements: 503 instead of a generic 500.

    The driver message (host, user, SQL) is neither returned nor logged; only its class name is.
    """
    assert isinstance(exc, OperationalError)
    logger.warning(
        "Database unavailable", extra={"error_type": type(getattr(exc, "orig", exc)).__name__}
    )
    return error_response(
        503,
        code="database_unavailable",
        message="The service is temporarily unavailable. Please try again later.",
        headers={"Retry-After": "5"},
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(OperationalError, database_unavailable_handler)
    app.add_exception_handler(RequestTooLargeError, request_too_large_handler)
    # Unhandled exceptions are converted to 500 responses by RequestContextMiddleware.
