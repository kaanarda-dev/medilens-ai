"""Source-grounded assistant endpoint. Read-only; questions and answers are not stored."""

from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.api.v1.deps import ReadOnlySession
from app.core.errors import error_response
from app.schemas.assistant import AskRequest, AskResponse
from app.schemas.errors import ErrorResponse
from app.services.assistant.errors import AssistantError
from app.services.assistant.questions import InvalidQuestionError
from app.services.assistant.service import AssistantRuntime, AssistantService

router = APIRouter(prefix="/assistant", tags=["assistant"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "The product does not exist."},
    422: {"model": ErrorResponse, "description": "Invalid product id or question."},
    504: {"model": ErrorResponse, "description": "The assistant exceeded its time limit."},
}


@router.post(
    "/ask",
    response_model=AskResponse,
    summary="Ask a question about the selected product",
    description=(
        "Answers only from the selected product's **current, verified, published** KÜB/KT "
        "documents. Default mode is extractive: verbatim official passages with citations, no "
        "generative AI. Personal dosing, start/stop, diagnosis and substitution questions are "
        "refused; emergencies get an urgent-help message. Insufficient evidence produces an "
        "explicit `insufficient_evidence` response instead of an answer. Not medical advice."
    ),
    responses=_ERRORS,
)
async def ask(payload: AskRequest, request: Request, session: ReadOnlySession) -> Response:
    runtime: AssistantRuntime = request.app.state.assistant
    try:
        answer = await run_in_threadpool(
            AssistantService(session, runtime).ask, payload.product_id, payload.question
        )
    except InvalidQuestionError as exc:
        return error_response(422, code="invalid_question", message=str(exc))
    except AssistantError as exc:
        return error_response(exc.status_code, code=exc.code, message=exc.message)
    body = AskResponse.from_answer(answer)
    return Response(
        content=body.model_dump_json(),
        media_type="application/json",
        headers={"Cache-Control": "no-store"},
    )
