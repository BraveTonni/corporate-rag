"""Tests for logging configuration."""

import logging

import pytest

from app.core.logging import configure_logging


@pytest.mark.parametrize(
    ("level", "expected"),
    [("DEBUG", logging.DEBUG), ("info", logging.INFO), ("not-a-level", logging.INFO)],
)
def test_configure_logging_maps_level_names(
    level: str,
    expected: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    captured: dict[str, object] = {}

    def fake_basic_config(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(logging, "basicConfig", fake_basic_config)

    # Act
    configure_logging(level)

    # Assert
    assert captured["level"] == expected
    assert "asctime" in str(captured["format"])
    assert captured["datefmt"] == "%Y-%m-%d %H:%M:%S"


def test_configure_logging_uses_info_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    captured: dict[str, object] = {}

    def fake_basic_config(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(logging, "basicConfig", fake_basic_config)

    # Act
    configure_logging()

    # Assert
    assert captured["level"] == logging.INFO
