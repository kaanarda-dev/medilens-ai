"""Request context and request size middleware (pure ASGI).

Responsibilities:
- Assign a request id (reusing a safe incoming ``X-Request-ID`` header) and echo it back.
- Emit one structured access-log line per request: method, path, status, duration.
  Query strings, headers and bodies are intentionally not logged.
- Convert unhandled exceptions into a generic JSON 500 response and log the traceback.
- ``BodySizeLimitMiddleware``: refuse oversized request bodies (HTTP 413) before they are
  buffered, using both the declared Content-Length and the bytes actually received.
"""

import logging
import re
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import (
    RequestTooLargeError,
    error_response,
    internal_error_response,
    request_too_large_response,
)
from app.core.request_context import request_id_ctx

logger = logging.getLogger("app.request")

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _resolve_request_id(scope: Scope) -> str:
    incoming = Headers(scope=scope).get(REQUEST_ID_HEADER)
    if incoming and _SAFE_REQUEST_ID.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _resolve_request_id(scope)
        token = request_id_ctx.set(request_id)
        start = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            logger.exception("Unhandled exception while processing request")
            if response_started:
                raise
            await internal_error_response()(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            # Successful liveness probes (every few seconds from Docker) are logged at DEBUG.
            path = scope.get("path", "")
            is_probe = path.endswith("/health") and status_code < 400
            logger.log(
                logging.DEBUG if is_probe else logging.INFO,
                "request completed",
                extra={
                    "method": scope.get("method"),
                    "path": path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_ctx.reset(token)


class BodySizeLimitMiddleware:
    """Rejects request bodies larger than ``max_bytes`` with HTTP 413 ``request_too_large``.

    Paths starting with one of ``exempt_prefixes`` (photo uploads, which enforce their own
    limit while streaming) are passed through unchanged. Chunked bodies without a
    Content-Length are counted while they are read.
    """

    def __init__(self, app: ASGIApp, *, max_bytes: int, exempt_prefixes: tuple[str, ...]) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.exempt_prefixes = exempt_prefixes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("path", "").startswith(self.exempt_prefixes):
            await self.app(scope, receive, send)
            return
        declared = Headers(scope=scope).get("content-length")
        if declared is not None:
            if not declared.isdigit():
                response = error_response(
                    400, code="invalid_content_length", message="Invalid Content-Length header."
                )
                await response(scope, receive, send)
                return
            if int(declared) > self.max_bytes:
                await request_too_large_response()(scope, receive, send)
                return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    # Raised inside the route's body read; its exception handler turns it
                    # into the standard 413 envelope.
                    raise RequestTooLargeError()
            return message

        await self.app(scope, limited_receive, send)
