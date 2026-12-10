"""Development helper for creating tables from ORM metadata."""

from app import models  # noqa: F401  # Registers ORM models on Base.metadata.
from app.db.base import Base
from app.db.session import engine


async def init_db() -> None:
    """Create all tables that do not exist yet."""
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
