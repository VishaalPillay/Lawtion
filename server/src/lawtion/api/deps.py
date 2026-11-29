"""Shared request dependencies. Every data route resolves its workspace here."""

from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, HTTPException

from lawtion.api.stub_store import STORE, StubWorkspace

SESSION_COOKIE = "lawtion_session"


def get_workspace(
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> StubWorkspace:
    """The caller's workspace, from the httpOnly session cookie. 401 when there is none.

    The client never sends a workspace id: every query is scoped by the one resolved here.
    """
    try:
        workspace = STORE.get(UUID(session_id)) if session_id else None
    except ValueError:
        workspace = None
    if workspace is None:
        raise HTTPException(401, "No session. Call POST /api/session/demo first.")
    return workspace


Workspace = Annotated[StubWorkspace, Depends(get_workspace)]
