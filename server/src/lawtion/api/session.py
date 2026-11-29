"""Anonymous demo sessions. Real sign-in comes in R3; the schema already supports it."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from lawtion.api.deps import SESSION_COOKIE
from lawtion.api.stub_store import STORE
from lawtion.config import Settings, get_settings
from lawtion.domain.schemas import DemoSession

router = APIRouter(prefix="/session", tags=["session"])

_WEEK = 7 * 24 * 3600


@router.post("/demo")
async def start_demo_session(
    response: Response, settings: Annotated[Settings, Depends(get_settings)]
) -> DemoSession:
    """Create a sandboxed demo workspace with fictional cases and set the session cookie."""
    workspace = STORE.create_demo()
    response.set_cookie(
        SESSION_COOKIE,
        str(workspace.id),
        max_age=_WEEK,
        httponly=True,
        samesite="lax",
        secure=settings.env == "prod",
        path="/",
    )
    return DemoSession(
        workspace_id=workspace.id,
        kind="demo",
        name=workspace.name,
        case_count=len(workspace.cases),
    )
