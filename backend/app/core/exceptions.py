"""Domain exceptions independent from the HTTP layer."""


class AppError(Exception):
    """Base class for expected application errors."""

    status_code = 400
    code = "app_error"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class BadRequestError(AppError):
    """Request cannot be processed because its input is invalid."""

    status_code = 400
    code = "bad_request"


class NotFoundError(AppError):
    """Requested resource does not exist."""

    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    """Request conflicts with the current state of a resource."""

    status_code = 409
    code = "conflict"


class PayloadTooLargeError(AppError):
    """Uploaded payload exceeds the configured limit."""

    status_code = 413
    code = "payload_too_large"


class UpstreamServiceError(AppError):
    """An external service failed or returned an invalid response."""

    status_code = 502
    code = "upstream_error"


class ServiceUnavailableError(AppError):
    """A required service is not configured or not reachable."""

    status_code = 503
    code = "service_unavailable"


class GatewayTimeoutError(AppError):
    """An external service did not answer in time."""

    status_code = 504
    code = "upstream_timeout"
