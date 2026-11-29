"""Shared request dependencies. Every data route resolves its workspace here."""

from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.db import queries
from lawtion.db.models import Workspace as WorkspaceRow
from lawtion.db.session import get_session

SESSION_COOKIE = "lawtion_session"

Session = Annotated[AsyncSession, Depends(get_session)]


async def get_optional_workspace(
    session: Session,
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> WorkspaceRow | None:
    """The caller's workspace from the httpOnly session cookie, or None without a valid one.

    No cookie (or a malformed one) never touches the database.
    """
    try:
        workspace_id = UUID(session_id) if session_id else None
    except ValueError:
        return None
    if workspace_id is None:
        return None
    return await queries.get_workspace(session, workspace_id)


async def get_workspace(
    workspace: Annotated[WorkspaceRow | None, Depends(get_optional_workspace)],
) -> WorkspaceRow:
    """The caller's workspace. 401 when there is no session.

    The client never sends a workspace id: every query is scoped by the one resolved here.
    """
    if workspace is None:
        raise HTTPException(401, "No session. Call POST /api/session/demo first.")
    return workspace


Workspace = Annotated[WorkspaceRow, Depends(get_workspace)]
OptionalWorkspace = Annotated[WorkspaceRow | None, Depends(get_optional_workspace)]
