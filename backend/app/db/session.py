"""SQLAlchemy engine and session management.

The engine and session factory are created once per application instance (see
``app.main.create_app``) and stored on ``app.state``. Request handlers obtain them through
the dependencies below, which keeps tests free to substitute their own engine.
"""

import logging
from collections.abc import Iterator
from typing import Any

from fastapi import Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings

logger = logging.getLogger(__name__)


def create_db_engine(settings: Settings) -> Engine:
    url = settings.sqlalchemy_database_url
    options: dict[str, Any] = {"pool_pre_ping": True}
    if url.get_backend_name() == "postgresql":
        options.update(
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            connect_args={
                "connect_timeout": settings.db_connect_timeout,
                # Session time zone UTC: timestamptz values are returned as UTC datetimes.
                "options": "-c timezone=UTC",
            },
        )
    return create_engine(url, **options)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def check_database_connection(engine: Engine) -> bool:
    """Return True if a trivial query succeeds. Never raises."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        # Log only the exception type: driver messages can include host/user details.
        logger.warning("Database connectivity check failed", extra={"error": type(exc).__name__})
        return False
    return True


# --- FastAPI dependencies ----------------------------------------------------


def get_engine(request: Request) -> Engine:
    return request.app.state.db_engine


def get_db(request: Request) -> Iterator[Session]:
    """Yield a session per request; roll back on error and always close."""
    session_factory: sessionmaker[Session] = request.app.state.db_session_factory
    session = session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_read_only_db(request: Request) -> Iterator[Session]:
    """Yield a request-scoped session for read-only endpoints.

    On PostgreSQL the transaction is declared ``READ ONLY``, so any accidental write is
    rejected by the database itself. The transaction is never committed: it is rolled
    back and the connection returned to the pool when the request finishes.
    """
    session_factory: sessionmaker[Session] = request.app.state.db_session_factory
    session = session_factory()
    try:
        if session.get_bind().dialect.name == "postgresql":
            session.execute(text("SET TRANSACTION READ ONLY"))
        yield session
    finally:
        session.close()  # rolls back the open transaction
