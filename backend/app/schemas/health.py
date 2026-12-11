"""Health check schemas."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness probe and public capability flags."""

    status: Literal["ok"] = "ok"
    app: str
    version: str
    llm_configured: bool
    mineru_configured: bool
    max_upload_bytes: int
    supported_extensions: list[str]
