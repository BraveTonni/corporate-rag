"""ASGI middleware for baseline security headers and rate limiting."""

import time
from collections import deque
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

# Swagger/ReDoc ship their UI assets from a CDN and inline bootstrap scripts;
# the strict CSP below would break them. These pages are disabled in
# production, so exempting them from CSP is safe.
CSP_EXEMPT_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})

SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
    (
        "Content-Security-Policy",
        "default-src 'self'; frame-ancestors 'none'; base-uri 'self'",
    ),
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach baseline security headers to every response."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        headers = response.headers
        for name, value in SECURITY_HEADERS:
            if name == "Content-Security-Policy" and request.url.path in CSP_EXEMPT_PATHS:
                continue
            headers.setdefault(name, value)
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-client fixed-window rate limiter.

    Counters live in process memory, which suits the single-process
    deployments this stack targets. ``limit`` of 0 disables the limiter;
    ``exempt_paths`` lets probes such as Docker healthchecks through.
    """

    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        limit: int,
        window_seconds: float = 60.0,
        exempt_paths: frozenset[str] = frozenset(),
        max_clients: int = 10000,
    ) -> None:
        super().__init__(app)
        self._limit = limit
        self._window = window_seconds
        self._exempt_paths = exempt_paths
        self._max_clients = max_clients
        self._hits: dict[str, deque[float]] = {}

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if self._limit <= 0 or request.url.path in self._exempt_paths:
            return await call_next(request)
        now = time.monotonic()
        client = request.client.host if request.client is not None else "anonymous"
        hits = self._hits.setdefault(client, deque())
        self._forget_expired(hits, now)
        if len(hits) >= self._limit:
            return JSONResponse(
                {"detail": "Rate limit exceeded. Try again later."},
                status_code=429,
                headers={"Retry-After": str(int(self._window))},
            )
        hits.append(now)
        if len(self._hits) > self._max_clients:
            self._prune_idle_clients(now)
        return await call_next(request)

    def _forget_expired(self, hits: deque[float], now: float) -> None:
        oldest_allowed = now - self._window
        while hits and hits[0] <= oldest_allowed:
            hits.popleft()

    def _prune_idle_clients(self, now: float) -> None:
        oldest_allowed = now - self._window
        stale = [
            client for client, hits in self._hits.items() if not hits or hits[-1] <= oldest_allowed
        ]
        for client in stale:
            del self._hits[client]
