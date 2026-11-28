"""Health and capability endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.config import Settings, get_settings
from lawtion.db.session import get_session
from lawtion.domain.schemas import Capabilities
from lawtion.providers.registry import get_capabilities

router = APIRouter(tags=["system"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness: the process is up. Does not touch the DB."""
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, str]:
    """Readiness: the DB is reachable."""
    await session.execute(text("SELECT 1"))
    return {"status": "ok", "db": "ok"}


@router.get("/capabilities")
async def capabilities(settings: Annotated[Settings, Depends(get_settings)]) -> Capabilities:
    return get_capabilities(settings)
