from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings


def test_defaults_with_only_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "local-secret")
    settings = Settings(_env_file=None)

    assert settings.app_env is Environment.DEVELOPMENT
    assert settings.service_name == "medilens-api"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.log_format == "json"
    assert settings.docs_enabled is True
    assert settings.cors_origins == []


def test_missing_database_credentials_is_rejected() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL or POSTGRES_PASSWORD"):
        Settings(_env_file=None)


def test_postgres_url_is_built_from_components_with_escaping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("POSTGRES_USER", "svc")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:w/rd")
    monkeypatch.setenv("POSTGRES_DB", "medilens_test")

    url = Settings(_env_file=None).sqlalchemy_database_url

    assert url.drivername == "postgresql+psycopg"
    assert (url.host, url.port, url.username, url.database) == ("db", 6543, "svc", "medilens_test")
    assert url.password == "p@ss:w/rd"
    assert "p@ss:w/rd" not in str(url)  # rendered URLs mask the password


def test_database_url_takes_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@example:5432/other")
    monkeypatch.setenv("POSTGRES_PASSWORD", "ignored")

    url = Settings(_env_file=None).sqlalchemy_database_url

    assert url.host == "example"
    assert url.database == "other"


def test_empty_optional_values_are_treated_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("API_DOCS_ENABLED", "")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x")
    settings = Settings(_env_file=None)
    assert settings.database_url is None
    assert settings.api_docs_enabled is None
    assert settings.sqlalchemy_database_url.drivername == "postgresql+psycopg"


def test_cors_origins_parsed_from_comma_separated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "x")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8081, http://localhost:19006/ ,")

    assert Settings(_env_file=None).cors_origins == [
        "http://localhost:8081",
        "http://localhost:19006",
    ]


def test_log_level_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "x")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    assert Settings(_env_file=None).log_level == "DEBUG"


def test_invalid_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "x")
    monkeypatch.setenv("APP_ENV", "staging-typo")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_load_from_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_ENV=test\nPOSTGRES_PASSWORD=from-file\nLOG_FORMAT=console\n", encoding="utf-8"
    )
    settings = Settings(_env_file=env_file)

    assert settings.app_env is Environment.TEST
    assert settings.log_format == "console"
    assert settings.postgres_password is not None
    assert settings.postgres_password.get_secret_value() == "from-file"


def test_environment_variables_override_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_PASSWORD=x\nLOG_LEVEL=INFO\n", encoding="utf-8")
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    assert Settings(_env_file=env_file).log_level == "ERROR"


def test_secrets_are_not_exposed_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "top-secret-value")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:url-secret@h/db")
    text = repr(Settings(_env_file=None))
    assert "top-secret-value" not in text
    assert "url-secret" not in text


class TestProductionSettings:
    def test_docs_disabled_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("POSTGRES_PASSWORD", "a-strong-generated-password")
        settings = Settings(_env_file=None)
        assert settings.is_production
        assert settings.docs_enabled is False

    def test_docs_can_be_enabled_explicitly(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("POSTGRES_PASSWORD", "a-strong-generated-password")
        monkeypatch.setenv("API_DOCS_ENABLED", "true")
        assert Settings(_env_file=None).docs_enabled is True

    def test_wildcard_cors_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("POSTGRES_PASSWORD", "a-strong-generated-password")
        monkeypatch.setenv("CORS_ORIGINS", "*")
        with pytest.raises(ValidationError, match="Wildcard CORS"):
            Settings(_env_file=None)

    def test_placeholder_password_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("POSTGRES_PASSWORD", "change_me")
        with pytest.raises(ValidationError, match="placeholder"):
            Settings(_env_file=None)

    def test_placeholder_password_allowed_in_development(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("POSTGRES_PASSWORD", "change_me")
        assert Settings(_env_file=None).app_env is Environment.DEVELOPMENT

    def test_placeholder_password_in_database_url_rejected(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://medilens:change_me@db:5432/x")
        with pytest.raises(ValidationError, match="placeholder password in DATABASE_URL"):
            Settings(_env_file=None)

    def test_fictional_publication_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("POSTGRES_PASSWORD", "a-strong-generated-password")
        monkeypatch.setenv("CATALOG_ALLOW_FICTIONAL_PUBLICATION", "true")
        with pytest.raises(ValidationError, match="FICTIONAL_PUBLICATION"):
            Settings(_env_file=None)
