"""Version 1 API routes."""

from fastapi import APIRouter

from app.api.v1.endpoints import knowledge

router = APIRouter()
router.include_router(knowledge.router)
