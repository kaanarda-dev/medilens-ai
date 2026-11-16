"""Photo recognition endpoint (OCR + conservative catalogue candidate matching).

The image is sent as the raw request body (``Content-Type: image/jpeg`` or ``image/png``),
read into memory with a hard size limit and processed without being written to disk,
stored or logged. The endpoint is read-only with respect to the catalogue.
"""

from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.api.v1.deps import ReadOnlySession
from app.core.errors import error_response
from app.schemas.errors import ErrorResponse
from app.schemas.recognition import RecognitionResponse
from app.services.recognition.errors import ImageTooLargeError, InvalidImageError, RecognitionError
from app.services.recognition.images import declared_format
from app.services.recognition.service import RecognitionRuntime, RecognitionService

router = APIRouter(prefix="/recognition", tags=["recognition"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    413: {"model": ErrorResponse, "description": "Image larger than the configured limit."},
    415: {"model": ErrorResponse, "description": "Not a JPEG or PNG image."},
    422: {"model": ErrorResponse, "description": "Empty, corrupted, too small or too many pixels."},
    503: {"model": ErrorResponse, "description": "OCR engine unavailable or busy."},
    504: {"model": ErrorResponse, "description": "OCR did not finish within the time limit."},
}
_IMAGE_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
            "image/png": {"schema": {"type": "string", "format": "binary"}},
        },
    }
}


async def _read_body(request: Request, max_bytes: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > max_bytes:
                raise ImageTooLargeError(
                    f"The image exceeds the maximum size of {max_bytes} bytes."
                )
        except ValueError as exc:
            raise InvalidImageError("Invalid Content-Length header.") from exc
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > max_bytes:
            raise ImageTooLargeError(f"The image exceeds the maximum size of {max_bytes} bytes.")
    return bytes(body)


@router.post(
    "/image",
    response_model=RecognitionResponse,
    summary="Recognize a medication package photo",
    description=(
        "Runs self-hosted OCR (Tesseract) on a JPEG/PNG photo and matches the visible text "
        "conservatively against the published catalogue (exact brand / ingredient names, "
        "strength and form). The image is not stored. The result is **not** a medical "
        "verification: `matched` still requires the user's confirmation, and several plausible "
        "products are returned as `needs_confirmation` without choosing one."
    ),
    responses=_ERRORS,
    openapi_extra=_IMAGE_BODY,
)
async def recognize_image(request: Request, session: ReadOnlySession) -> Response:
    runtime: RecognitionRuntime = request.app.state.recognition
    content_type = request.headers.get("content-type")
    try:
        declared_format(content_type)
        data = await _read_body(request, runtime.limits.max_bytes)
        outcome = await run_in_threadpool(
            RecognitionService(session, runtime).recognize, data, content_type
        )
    except RecognitionError as exc:
        return error_response(exc.status_code, code=exc.code, message=exc.message)
    payload = RecognitionResponse.from_outcome(outcome)
    return Response(
        content=payload.model_dump_json(),
        media_type="application/json",
        headers={"Cache-Control": "no-store"},
    )
