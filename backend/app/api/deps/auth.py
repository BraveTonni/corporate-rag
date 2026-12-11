"""Authentication dependencies (security layer)."""

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException

from app.core.config import settings


def require_api_key(
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """Require a valid API key when one is configured.

    Authentication is disabled while ``settings.api_key`` is unset so that
    loopback-only development stays friction-free; deployments must set it.
    """
    expected = settings.api_key
    if expected is None:
        return
    if x_api_key is None or not secrets.compare_digest(
        x_api_key.encode("utf-8"),
        expected.encode("utf-8"),
    ):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")


ApiKeyDep = Depends(require_api_key)
