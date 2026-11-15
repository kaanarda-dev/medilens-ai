"""Alembic migration environment.

The database URL is taken from the application settings (``DATABASE_URL`` or the
``POSTGRES_*`` variables), never from ``alembic.ini``.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.models import Base

config = context.config

# Programmatic callers (e.g. migration tests) can skip logging setup, which would
# otherwise reconfigure the caller's loggers.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    # Programmatic override (e.g. tests targeting a disposable database).
    override = config.attributes.get("database_url")
    if override:
        return str(override)
    # render_as_string keeps the password; it is only passed to the engine, never logged.
    return get_settings().sqlalchemy_database_url.render_as_string(hide_password=False)


def run_migrations_offline() -> None:
    """Generate SQL scripts without a database connection (``alembic upgrade --sql``)."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database connection."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
