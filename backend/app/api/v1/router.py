"""Version 1 API routes."""

from fastapi import APIRouter

from app.api.v1.endpoints import enterprises, evaluation, knowledge

router = APIRouter()
router.include_router(enterprises.router)
router.include_router(knowledge.router)
router.include_router(evaluation.router)
