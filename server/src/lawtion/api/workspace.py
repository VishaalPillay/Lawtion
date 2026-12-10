"""The caller's workspace: read it, set AI consent, delete everything (DPDP)."""

from fastapi import APIRouter, Response

from lawtion.api.deps import SESSION_COOKIE, Session, Workspace
from lawtion.db import queries
from lawtion.db.models import Workspace as WorkspaceRow
from lawtion.domain.schemas import WorkspaceOut, WorkspacePatch
from lawtion.understand.context import cache

router = APIRouter(prefix="/workspace", tags=["workspace"])


def _out(ws: WorkspaceRow) -> WorkspaceOut:
    return WorkspaceOut(id=ws.id, kind=ws.kind, name=ws.name, ai_consent=ws.ai_consent)


@router.get("")
async def get_workspace_info(workspace: Workspace) -> WorkspaceOut:
    return _out(workspace)


@router.patch("")
async def update_workspace(
    body: WorkspacePatch, workspace: Workspace, session: Session
) -> WorkspaceOut:
    """Turn AI consent on or off. Nothing reaches an AI provider while it is off."""
    workspace.ai_consent = body.ai_consent
    await session.commit()
    return _out(workspace)


@router.delete("", status_code=204)
async def delete_workspace(workspace: Workspace, session: Session) -> Response:
    """Delete this workspace and everything in it, and end the session."""
    await queries.delete_workspace(session, workspace.id)
    cache.invalidate(workspace.id)  # nothing of a deleted diary stays in memory
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response
