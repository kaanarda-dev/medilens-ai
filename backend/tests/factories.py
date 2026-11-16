"""Test helpers for building hermetic settings."""

from typing import Any

from app.core.config import Settings

SQLITE_MEMORY_URL = "sqlite+pysqlite:///:memory:"


def make_settings(**overrides: Any) -> Settings:
    """Settings for tests: ignores .env files and uses in-memory SQLite by default."""
    values: dict[str, Any] = {
        "_env_file": None,
        "app_env": "test",
        "log_format": "console",
        "log_level": "WARNING",
        "cors_origins": ["http://localhost:8081"],
        "database_url": SQLITE_MEMORY_URL,
        # Explicit values so that environment variables of the host / container (e.g. the
        # Docker Compose import roots) never leak into tests.
        "ingestion_import_root": None,
        "catalog_import_root": None,
        "catalog_allow_fictional_publication": False,
    }
    values.update(overrides)
    return Settings(**values)
