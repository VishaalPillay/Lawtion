"""Tasks across cases, and ticking them off."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from lawtion.api.deps import Session, Workspace
from lawtion.db import queries
from lawtion.domain.schemas import TaskCreate, TaskOut, TaskOwner, TaskPatch, TaskStatus
from lawtion.understand.context import cache

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("")
async def list_tasks(
    workspace: Workspace,
    session: Session,
    status: Annotated[TaskStatus | None, Query()] = None,
    owner: Annotated[TaskOwner | None, Query()] = None,
    case_id: Annotated[UUID | None, Query()] = None,
) -> list[TaskOut]:
    """Tasks, soonest hearing first. Filter by status, owner or case."""
    return await queries.list_tasks(
        session, workspace.id, status=status, owner=owner, case_id=case_id
    )


@router.post("", status_code=201)
async def create_task(body: TaskCreate, workspace: Workspace, session: Session) -> TaskOut:
    """Add a task to a case by hand."""
    task = await queries.add_task(session, workspace.id, body)
    if task is None:
        raise HTTPException(404, "Case not found")
    cache.invalidate(workspace.id)
    return task


@router.patch("/{task_id}")
async def update_task(
    task_id: UUID, body: TaskPatch, workspace: Workspace, session: Session
) -> TaskOut:
    """Tick a task off, or back on."""
    task = await queries.set_task_status(session, workspace.id, task_id, body.status)
    if task is None:
        raise HTTPException(404, "Task not found")
    return task
