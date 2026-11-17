"""MediLens AI API entry point.

Run locally with the application factory::

    uvicorn app.main:create_app --factory --reload
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    REQUEST_ID_HEADER,
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
)
from app.db.session import create_db_engine, create_session_factory
from app.services.assistant.service import AssistantRuntime
from app.services.recognition.service import RecognitionRuntime

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    logger.info(
        "Application startup",
        extra={"environment": settings.app_env.value, "version": settings.app_version},
    )
    try:
        yield
    finally:
        app.state.db_engine.dispose()
        logger.info("Application shutdown")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    docs_enabled = settings.docs_enabled
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "MediLens AI backend API. Medication information service — "
            "not a diagnosis or treatment system."
        ),
        openapi_url=f"{settings.api_v1_prefix}/openapi.json" if docs_enabled else None,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.db_engine = create_db_engine(settings)  # lazy: no connection is opened here
    app.state.db_session_factory = create_session_factory(app.state.db_engine)
    # OCR provider, image limits and concurrency cap (the engine is only invoked on demand).
    app.state.recognition = RecognitionRuntime.from_settings(settings)
    # Answer generator: extractive unless an LLM provider + key are explicitly configured.
    app.state.assistant = AssistantRuntime.from_settings(settings)

    register_exception_handlers(app)

    # Middleware added last runs first: CORS wraps the request context middleware so
    # that even generated 500 responses carry CORS headers; the body size limit runs inside
    # the request context (its 413 responses carry the request id).
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=settings.request_max_body_kb * 1024,
        exempt_prefixes=(f"{settings.api_v1_prefix}/recognition/",),
    )
    app.add_middleware(RequestContextMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["*"],
            expose_headers=[REQUEST_ID_HEADER],
        )

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app
