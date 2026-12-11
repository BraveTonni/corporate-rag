"""Tests for security header and rate limiting middleware."""

import time
from collections import deque

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from app.core.middleware import RateLimitMiddleware, SecurityHeadersMiddleware


def _build_app(middleware: type, **options: object) -> FastAPI:
    """Build a minimal app wrapped with the middleware under test."""
    app = FastAPI()
    app.add_middleware(middleware, **options)  # type: ignore[arg-type]

    @app.get("/ok")
    async def ok() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def _find_rate_limiter(app: FastAPI) -> RateLimitMiddleware:
    """Return the live RateLimitMiddleware instance from the built stack."""
    current: object = app.middleware_stack
    while current is not None and not isinstance(current, RateLimitMiddleware):
        current = getattr(current, "app", None)
    assert isinstance(current, RateLimitMiddleware)
    return current


async def _client(app: FastAPI) -> AsyncClient:
    """Yield an HTTP client bound to the given app."""
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_security_headers_are_attached() -> None:
    # Arrange
    client = await _client(_build_app(SecurityHeadersMiddleware))

    # Act
    response = await client.get("/ok")

    # Assert
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    await client.aclose()


async def test_security_headers_exempt_api_docs_from_csp() -> None:
    # Arrange
    client = await _client(_build_app(SecurityHeadersMiddleware))

    # Act
    response = await client.get("/docs")

    # Assert: the Swagger UI assets need the CSP exception; the rest stay.
    assert "Content-Security-Policy" not in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    await client.aclose()


async def test_rate_limit_blocks_requests_over_budget() -> None:
    # Arrange
    client = await _client(_build_app(RateLimitMiddleware, limit=2, window_seconds=60.0))

    # Act
    first = await client.get("/ok")
    second = await client.get("/ok")
    third = await client.get("/ok")

    # Assert
    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert third.headers["Retry-After"] == "60"
    assert third.json()["detail"] == "Rate limit exceeded. Try again later."
    await client.aclose()


async def test_rate_limit_exempts_probe_paths() -> None:
    # Arrange
    app = _build_app(
        RateLimitMiddleware,
        limit=1,
        window_seconds=60.0,
        exempt_paths=frozenset({"/health"}),
    )
    client = await _client(app)

    # Act
    responses = [await client.get("/health") for _ in range(5)]

    # Assert: Docker healthchecks must never be throttled.
    assert all(response.status_code == 200 for response in responses)
    await client.aclose()


async def test_rate_limit_disabled_with_zero_budget() -> None:
    # Arrange
    client = await _client(_build_app(RateLimitMiddleware, limit=0))

    # Act
    responses = [await client.get("/ok") for _ in range(10)]

    # Assert
    assert all(response.status_code == 200 for response in responses)
    await client.aclose()


async def test_rate_limit_prunes_idle_clients() -> None:
    # Arrange
    app = _build_app(RateLimitMiddleware, limit=5)
    client = await _client(app)
    await client.get("/ok")
    rate_limiter = _find_rate_limiter(app)
    stale_time = time.monotonic() - 999.0
    rate_limiter._hits["stale-a"] = deque([stale_time])
    rate_limiter._hits["stale-b"] = deque([stale_time])
    rate_limiter._max_clients = 1

    # Act: a further request pushes the map over max_clients and prunes it.
    response = await client.get("/ok")

    # Assert: idle clients are evicted, the active client is kept.
    assert response.status_code == 200
    assert "stale-a" not in rate_limiter._hits
    assert "stale-b" not in rate_limiter._hits
    assert len(rate_limiter._hits) == 1
    await client.aclose()


async def test_rate_limit_forgets_expired_hits() -> None:
    # Arrange
    app = _build_app(RateLimitMiddleware, limit=1)
    client = await _client(app)
    await client.get("/ok")
    rate_limiter = _find_rate_limiter(app)
    rate_limiter._hits["127.0.0.1"].clear()
    rate_limiter._hits["127.0.0.1"].append(time.monotonic() - 999.0)

    # Act: the only recorded hit is outside the window, so the budget resets.
    response = await client.get("/ok")

    # Assert
    assert response.status_code == 200
    await client.aclose()


async def test_rate_limit_tracks_requests_without_client_address() -> None:
    # Arrange: dispatch a fabricated scope with no client information.
    middleware = RateLimitMiddleware(app=Response(), limit=1, window_seconds=60.0)

    async def call_next(request: Request) -> PlainTextResponse:
        return PlainTextResponse("ok")

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/ok",
        "headers": [],
        "query_string": b"",
    }

    # Act
    response = await middleware.dispatch(Request(scope), call_next)

    # Assert: anonymous clients are tracked under a stable key.
    assert response.status_code == 200
    assert "anonymous" in middleware._hits
