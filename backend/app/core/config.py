"""Environment-based application configuration.

Values are read (highest priority first) from:
1. Explicit keyword arguments (used by tests),
2. Process environment variables,
3. A ``.env`` file at the repository root or in ``backend/``.

Secrets are never hardcoded; ``POSTGRES_PASSWORD`` (or ``DATABASE_URL``) must be provided.
"""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent

# Placeholder values shipped in .env.example. They are rejected in production.
INSECURE_PLACEHOLDER_PASSWORDS = frozenset({"change_me", "changeme", "password", "postgres"})


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Later files take priority: backend/.env overrides the repository root .env.
        env_file=(_REPO_ROOT / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Application -------------------------------------------------------
    app_name: str = "MediLens AI API"
    service_name: str = "medilens-api"
    app_version: str = "0.1.0"
    app_env: Environment = Environment.DEVELOPMENT

    # --- Logging -------------------------------------------------------------
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    # --- API -----------------------------------------------------------------
    api_v1_prefix: str = "/api/v1"
    # None = automatic: enabled outside production, disabled in production.
    api_docs_enabled: bool | None = None
    # Comma-separated list in the environment, e.g. "http://localhost:8081,http://localhost:19006".
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # --- Database ------------------------------------------------------------
    # Full SQLAlchemy URL. When set, it takes precedence over the POSTGRES_* values.
    database_url: SecretStr | None = None
    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_user: str = "medilens"
    postgres_password: SecretStr | None = None
    postgres_db: str = "medilens"
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)
    db_connect_timeout: int = Field(default=5, ge=1, description="Seconds")

    # --- Document ingestion (administrative CLI) ----------------------------------------
    ingestion_max_file_size_mb: int = Field(default=20, ge=1, le=200)
    ingestion_max_pages: int = Field(default=200, ge=1, le=2000)
    # When set, the CLI only reads PDF files located inside this directory.
    ingestion_import_root: Path | None = None

    # --- Catalogue data onboarding (administrative CLI) ---------------------------------
    catalog_import_max_file_size_mb: int = Field(default=5, ge=1, le=100)
    catalog_import_max_records: int = Field(default=5000, ge=1, le=100_000)
    # When set, the CLI only reads data and manifest files located inside this directory.
    catalog_import_root: Path | None = None
    # Fictional test batches may only be published where this is explicitly enabled
    # (isolated test / demo databases). Keep it false for development and production data.
    catalog_allow_fictional_publication: bool = False

    # --- Request protection ---------------------------------------------------------------
    # Maximum body size of JSON requests (photo uploads have their own, larger limit).
    request_max_body_kb: int = Field(default=64, ge=1, le=1024)

    # --- Photo recognition (self-hosted OCR; images are never stored) -------------------
    recognition_max_upload_mb: int = Field(default=8, ge=1, le=25)
    # Decompression-bomb guard: images with more pixels are refused before decoding.
    recognition_max_pixels: int = Field(default=40_000_000, ge=1_000_000, le=100_000_000)
    # Larger images are downscaled to this longest side before OCR.
    recognition_max_side: int = Field(default=2400, ge=800, le=6000)
    recognition_min_side: int = Field(default=64, ge=16, le=1000)
    # Total OCR time budget per request (all rotation attempts together).
    recognition_ocr_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    # Concurrent OCR processes per API process; further requests get HTTP 503.
    recognition_max_concurrency: int = Field(default=2, ge=1, le=16)
    tesseract_cmd: str = "tesseract"

    # --- Source-grounded assistant -------------------------------------------------------
    # "extractive" (default): verbatim official passages + citations, no external calls.
    # "llm": only effective with an explicit provider AND API key; otherwise extractive.
    assistant_generation_mode: Literal["extractive", "llm"] = "extractive"
    assistant_llm_provider: Literal["anthropic"] | None = None
    assistant_llm_model: str = "claude-opus-5-5"
    assistant_llm_api_key: SecretStr | None = None
    assistant_llm_timeout_seconds: float = Field(default=12.0, gt=0, le=120)
    assistant_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    recognition_ocr_languages: str = Field(
        default="tur+eng", pattern=r"^[a-z_]{3,8}(\+[a-z_]{3,8})*$"
    )

    @field_validator(
        "database_url",
        "postgres_password",
        "api_docs_enabled",
        "ingestion_import_root",
        "catalog_import_root",
        "assistant_llm_provider",
        "assistant_llm_api_key",
        mode="before",
    )
    @classmethod
    def _empty_string_as_unset(cls, value: object) -> object:
        # Allows "DATABASE_URL=" in .env files / compose to mean "not configured".
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _validate_settings(self) -> Self:
        if self.database_url is None and self.postgres_password is None:
            raise ValueError("Either DATABASE_URL or POSTGRES_PASSWORD must be set.")

        if self.is_production:
            if "*" in self.cors_origins:
                raise ValueError("Wildcard CORS origin '*' is not allowed in production.")
            if (
                self.postgres_password is not None
                and self.postgres_password.get_secret_value().lower()
                in INSECURE_PLACEHOLDER_PASSWORDS
            ):
                raise ValueError("A placeholder POSTGRES_PASSWORD is not allowed in production.")
            if self.database_url is not None:
                url_password = make_url(self.database_url.get_secret_value()).password
                if url_password and url_password.lower() in INSECURE_PLACEHOLDER_PASSWORDS:
                    raise ValueError("A placeholder password in DATABASE_URL is not allowed.")
            if self.catalog_allow_fictional_publication:
                raise ValueError("CATALOG_ALLOW_FICTIONAL_PUBLICATION must be false in production.")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env is Environment.PRODUCTION

    @property
    def docs_enabled(self) -> bool:
        if self.api_docs_enabled is not None:
            return self.api_docs_enabled
        return not self.is_production

    @property
    def sqlalchemy_database_url(self) -> URL:
        """Database URL built safely (credentials are escaped by SQLAlchemy)."""
        if self.database_url is not None:
            return make_url(self.database_url.get_secret_value())
        assert self.postgres_password is not None  # guaranteed by _validate_settings
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance (loaded once)."""
    return Settings()
