"""Tests for environment-driven settings and their validators."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def test_settings_parse_blank_optional_values_as_none() -> None:
    # Arrange
    overrides = {
        "llm_base_url": "   ",
        "llm_api_key": "  ",
        "llm_model": "",
        "s3_endpoint_url": " ",
    }

    # Act
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    assert settings.llm_base_url is None
    assert settings.llm_api_key is None
    assert settings.llm_model is None
    assert settings.s3_endpoint_url is None


def test_settings_keep_non_string_optional_values_untouched() -> None:
    # Arrange
    overrides = {"mineru_api_url": None, "mineru_api_key": None}

    # Act
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    assert settings.mineru_api_url is None
    assert settings.mineru_api_key is None


def test_settings_reject_overlap_not_smaller_than_chunk_size() -> None:
    # Arrange
    overrides = {"knowledge_chunk_size": 400, "knowledge_chunk_overlap": 400}

    # Act
    with pytest.raises(ValidationError, match="KNOWLEDGE_CHUNK_OVERLAP"):
        Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    # The validator must reject an overlap that would make chunking loop forever.


def test_settings_require_s3_credentials_when_enabled() -> None:
    # Arrange
    overrides = {
        "s3_enabled": True,
        "s3_endpoint_url": None,
        "s3_access_key": None,
        "s3_secret_key": None,
        "s3_bucket": "",
    }

    # Act
    with pytest.raises(ValidationError, match="Missing S3 settings") as error:
        Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    message = str(error.value)
    assert "S3_ENDPOINT_URL" in message
    assert "S3_ACCESS_KEY" in message
    assert "S3_SECRET_KEY" in message
    assert "S3_BUCKET" in message


def test_settings_accept_complete_s3_configuration() -> None:
    # Arrange
    overrides = {
        "s3_enabled": True,
        "s3_endpoint_url": "http://seaweedfs:8333",
        "s3_access_key": "key",
        "s3_secret_key": "secret",
        "s3_bucket": "bucket",
    }

    # Act
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    assert settings.s3_enabled is True
    assert settings.s3_bucket == "bucket"
    assert settings.knowledge_dir == Path("knowledge")


def test_get_settings_is_cached() -> None:
    # Arrange
    get_settings.cache_clear()

    # Act
    first = get_settings()
    second = get_settings()

    # Assert
    assert first is second
    get_settings.cache_clear()


def test_settings_reject_wildcard_cors_origins() -> None:
    # Arrange
    overrides = {"cors_origins": ["*"]}

    # Act
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    # A wildcard origin combined with browser requests would expose the API
    # to any website; explicit origins are mandatory.


def test_settings_force_debug_off_outside_local_and_test() -> None:
    # Arrange
    overrides = {"app_env": "docker", "debug": True}

    # Act
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    assert settings.debug is False


def test_settings_keep_debug_in_local_and_test() -> None:
    # Arrange
    overrides = {"app_env": "local", "debug": True}

    # Act
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    assert settings.debug is True


def test_settings_require_api_key_in_production() -> None:
    # Arrange
    overrides = {"app_env": "production", "api_key": None}

    # Act
    with pytest.raises(ValidationError, match="API_KEY"):
        Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    # The API must refuse to boot into production without authentication.


def test_settings_accept_production_with_api_key() -> None:
    # Arrange
    overrides = {"app_env": "production", "api_key": "secret-value", "debug": True}

    # Act
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    assert settings.api_key == "secret-value"
    assert settings.debug is False


def test_settings_parse_blank_api_key_as_none() -> None:
    # Arrange
    overrides = {"api_key": "   "}

    # Act
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    assert settings.api_key is None


def test_settings_require_embedding_api_configuration_for_api_provider() -> None:
    # Arrange
    overrides = {"embeddings_provider": "api"}

    # Act
    with pytest.raises(ValidationError, match="EMBEDDINGS_BASE_URL"):
        Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    # The "api" provider without an endpoint would break hybrid search boot.


def test_settings_accept_embedding_api_with_full_configuration() -> None:
    # Arrange
    overrides = {
        "embeddings_provider": "api",
        "embeddings_base_url": "https://embeddings.test/v1",
        "embeddings_model": "embed-model",
    }

    # Act
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]

    # Assert
    assert settings.embeddings_model == "embed-model"
