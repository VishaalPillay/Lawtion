"""Anonymous demo sessions. Real sign-in comes in R3; the schema already supports it."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from lawtion.api.deps import SESSION_COOKIE, Session
from lawtion.config import Settings, get_settings
from lawtion.db import queries
from lawtion.db.seed import create_demo_workspace
from lawtion.domain.schemas import DemoSession

router = APIRouter(prefix="/session", tags=["session"])

_WEEK = queries.DEMO_TTL_DAYS * 24 * 3600


@router.post("/demo")
async def start_demo_session(
    response: Response,
    session: Session,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DemoSession:
    """Create a sandboxed demo workspace with fictional cases and set the session cookie."""
    workspace = await create_demo_workspace(session, settings.seed_path)
    response.set_cookie(
        SESSION_COOKIE,
        str(workspace.id),
        max_age=_WEEK,
        httponly=True,
        samesite="lax",
        secure=settings.env == "prod",
        path="/",
    )
    cases = await queries.search_cases(session, workspace.id, None)
    return DemoSession(
        workspace_id=workspace.id,
        kind=workspace.kind,
        name=workspace.name,
        case_count=len(cases),
    )
