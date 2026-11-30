"""The whole diary in one call, for the app's Today, Cases and Tasks screens."""

from fastapi import APIRouter

from lawtion.api.deps import Session, Workspace
from lawtion.db import queries
from lawtion.domain.schemas import Diary

router = APIRouter(prefix="/diary", tags=["diary"])


@router.get("")
async def get_diary(workspace: Workspace, session: Session) -> Diary:
    """Workspace, every case with its hearing history and open tasks, and every task.

    Same shapes as /api/workspace, /api/cases/{id} and /api/tasks, in one round trip.
    """
    return await queries.get_diary(session, workspace)
