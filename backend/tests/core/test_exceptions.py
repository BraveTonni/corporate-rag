"""Tests for the domain exception hierarchy."""

import pytest

from app.core.exceptions import (
    AppError,
    BadRequestError,
    ConflictError,
    GatewayTimeoutError,
    NotFoundError,
    PayloadTooLargeError,
    ServiceUnavailableError,
    UpstreamServiceError,
)


@pytest.mark.parametrize(
    ("error_class", "status_code", "code"),
    [
        (AppError, 400, "app_error"),
        (BadRequestError, 400, "bad_request"),
        (NotFoundError, 404, "not_found"),
        (ConflictError, 409, "conflict"),
        (PayloadTooLargeError, 413, "payload_too_large"),
        (UpstreamServiceError, 502, "upstream_error"),
        (ServiceUnavailableError, 503, "service_unavailable"),
        (GatewayTimeoutError, 504, "upstream_timeout"),
    ],
)
def test_app_errors_expose_status_code_and_code(
    error_class: type[AppError],
    status_code: int,
    code: str,
) -> None:
    # Arrange
    message = "safe public message"

    # Act
    error = error_class(message)

    # Assert
    assert isinstance(error, AppError)
    assert error.status_code == status_code
    assert error.code == code
    assert error.message == message
    assert str(error) == message
