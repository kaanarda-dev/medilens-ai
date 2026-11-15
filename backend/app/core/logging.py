"""Structured application logging (standard library only).

- ``json`` format: one JSON object per line, suitable for log aggregation.
- ``console`` format: human-readable lines for local development.

Every record automatically carries the current request id (when inside a request)
and any ``extra={...}`` fields passed by the caller. Request bodies are never logged.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings
from app.core.request_context import get_request_id

# Attributes present on every LogRecord; anything else was passed via ``extra``.
# "color_message" is an ANSI-coloured duplicate that uvicorn attaches to its records.
_RESERVED_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", None, None).__dict__.keys()) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
}


def _extra_fields(record: logging.LogRecord) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.__dict__.items()
        if key not in _RESERVED_ATTRS and not key.startswith("_")
    }


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = get_request_id()
        if request_id:
            payload["request_id"] = request_id
        payload.update(_extra_fields(record))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


class ConsoleFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__(fmt="%(asctime)s %(levelname)-8s %(name)s: %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        fields = _extra_fields(record)
        request_id = get_request_id()
        if request_id:
            fields = {"request_id": request_id, **fields}
        if fields:
            line += " | " + " ".join(f"{key}={value}" for key, value in fields.items())
        return line


class _StdoutHandler(logging.StreamHandler):
    """Writes to whatever ``sys.stdout`` currently is (robust to stream redirection)."""

    @property
    def stream(self) -> Any:
        return sys.stdout

    @stream.setter
    def stream(self, _value: Any) -> None:
        pass


def configure_logging(settings: Settings) -> None:
    """Configure the root logger and route uvicorn logs through it.

    Safe to call repeatedly: only the handler previously installed by this function is
    replaced, so handlers added by other tools (e.g. pytest) are left untouched.
    """
    handler = _StdoutHandler()
    handler.set_name("medilens")
    handler.setFormatter(JsonFormatter() if settings.log_format == "json" else ConsoleFormatter())

    root = logging.getLogger()
    for existing in [h for h in root.handlers if h.get_name() == "medilens"]:
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(settings.log_level)

    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True

    # Access logs are produced by RequestContextMiddleware (without query strings or bodies).
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.handlers.clear()
    access_logger.propagate = False
    access_logger.disabled = True

    # SQL statements may contain parameters; keep them out of logs by default.
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
