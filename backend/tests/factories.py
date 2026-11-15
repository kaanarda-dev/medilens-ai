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
    }
    values.update(overrides)
    return Settings(**values)
