"""Build a SEPARATE database with the fictional pilot data for Android device tests.

Run from ``backend/`` while PostgreSQL is running (``docker compose up -d db``)::

    python -m tests.tools.device_test_db \\
        --database-url postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens_device_test

It publishes the same fictional catalogue and synthetic KÜB/KT documents as the pilot
end-to-end test (PİLOTKURGU 500/250 mg, PİLOTKURGAN, BELGESİZKURGU; fictional GTINs with the
restricted prefix 20) through the real CLIs, so a phone can exercise matched barcode lookups,
photo recognition and assistant citations. Safeguards:

- the database name must end with ``_device_test``, so the development database is refused;
- an existing database is reused only if its catalogue is empty; ``--recreate`` drops and
  rebuilds a previous device-test database; ``--drop`` removes it after testing (cleanup);
- fictional publication is enabled for this process only, never in a configuration file.

The data is fictional and must never be copied into a real catalogue.
"""

import argparse
import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.db.session import create_db_engine, create_session_factory
from app.main import create_app
from app.models import Medication
from tests.factories import make_settings
from tests.fixtures.pilot_e2e.pipeline import (
    GTIN_250,
    GTIN_500,
    GTIN_NO_DOCS,
    GTIN_SIMILAR,
    IMAGES,
    Pilot,
    build_pilot,
    make_cli,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
REQUIRED_SUFFIX = "_device_test"


def _device_database_name(url: str) -> str:
    name = make_url(url).database or ""
    if not name.endswith(REQUIRED_SUFFIX) or not name.replace("_", "").isalnum():
        raise SystemExit(f"Refusing: the database name must end with '{REQUIRED_SUFFIX}'.")
    return name


def _admin_engine(url: str) -> Engine:
    return create_engine(
        make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )


def _drop_database(url: str) -> bool:
    """Drop the device-test database; returns False when it did not exist."""
    name = _device_database_name(url)
    admin = _admin_engine(url)
    with admin.connect() as connection:
        exists = connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
        )
        if exists:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()
    return bool(exists)


def _prepare_database(url: str, *, recreate: bool) -> None:
    name = _device_database_name(url)
    admin = _admin_engine(url)
    with admin.connect() as connection:
        exists = connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
        )
        if exists and recreate:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
            exists = None
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--database-url", required=True, help="…/<name>_device_test")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--recreate", action="store_true", help="Drop and rebuild it first.")
    action.add_argument("--drop", action="store_true", help="Only drop it (cleanup).")
    args = parser.parse_args(argv)

    if args.drop:
        dropped = _drop_database(args.database_url)
        database = make_url(args.database_url).database
        print(f"Dropped '{database}'." if dropped else f"'{database}' did not exist.")
        return 0

    _prepare_database(args.database_url, recreate=args.recreate)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = args.database_url
    # alembic.ini logging would disable the application's loggers in this process.
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")

    settings = make_settings(
        database_url=args.database_url,
        catalog_allow_fictional_publication=True,
        ingestion_max_file_size_mb=5,
        ingestion_max_pages=50,
    )
    engine = create_db_engine(settings)
    with Session(engine) as check:
        if check.scalar(select(func.count()).select_from(Medication)):
            engine.dispose()
            raise SystemExit("Refusing: the catalogue is not empty (use --recreate).")

    app = create_app(settings)
    session = Session(engine, expire_on_commit=False)
    try:
        with (
            TestClient(app, raise_server_exceptions=False) as client,
            tempfile.TemporaryDirectory() as tmp,
        ):
            state = Pilot(client, session, make_cli(settings, create_session_factory(engine)))
            build_pilot(state, Path(tmp))
    finally:
        session.close()
        app.state.db_engine.dispose()
        engine.dispose()

    database = make_url(args.database_url).database
    print(f"Device-test database '{database}' is ready (FICTIONAL data only).")
    print("EAN-13 barcodes to render or print:")
    for label, gtin in (
        ("PİLOTKURGU 500 mg (KÜB + KT)", GTIN_500),
        ("PİLOTKURGU 250 mg (no documents)", GTIN_250),
        ("PİLOTKURGAN 500 mg (similar name)", GTIN_SIMILAR),
        ("BELGESİZKURGU 10 mg (no documents)", GTIN_NO_DOCS),
    ):
        print(f"  {gtin}  {label}")
    print(f"Package images for photo recognition: {IMAGES}/*.png")
    print("Example assistant question (PİLOTKURGU 500 mg): 'PİLOTKURGU nasıl saklanmalıdır?'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
