import json
import logging

from app.core.logging import ConsoleFormatter, JsonFormatter
from app.core.request_context import request_id_ctx


def _record(message: str, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, message, None, None)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_json_formatter_emits_structured_fields() -> None:
    token = request_id_ctx.set("req-123")
    try:
        line = JsonFormatter().format(_record("request completed", status_code=200))
    finally:
        request_id_ctx.reset(token)

    payload = json.loads(line)
    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert payload["message"] == "request completed"
    assert payload["request_id"] == "req-123"
    assert payload["status_code"] == 200
    assert payload["timestamp"].endswith("+00:00")


def test_json_formatter_omits_request_id_outside_requests() -> None:
    payload = json.loads(JsonFormatter().format(_record("startup")))
    assert "request_id" not in payload


def test_console_formatter_appends_extra_fields() -> None:
    line = ConsoleFormatter().format(_record("hello", path="/api/v1/health"))
    assert "hello" in line
    assert "path=/api/v1/health" in line
