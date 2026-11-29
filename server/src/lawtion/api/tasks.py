"""Tasks across cases, and ticking them off."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from lawtion.api.deps import Workspace
from lawtion.domain.schemas import TaskOut, TaskOwner, TaskPatch, TaskStatus

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("")
async def list_tasks(
    workspace: Workspace,
    status: Annotated[TaskStatus | None, Query()] = None,
    owner: Annotated[TaskOwner | None, Query()] = None,
    case_id: Annotated[UUID | None, Query()] = None,
) -> list[TaskOut]:
    """Tasks, soonest hearing first. Filter by status, owner or case."""
    return workspace.list_tasks(status=status, owner=owner, case_id=case_id)


@router.patch("/{task_id}")
async def update_task(task_id: UUID, body: TaskPatch, workspace: Workspace) -> TaskOut:
    """Tick a task off, or back on."""
    task = workspace.set_task_status(task_id, body.status)
    if task is None:
        raise HTTPException(404, "Task not found")
    return task
