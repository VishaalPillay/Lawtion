"""Case list, search, detail and quick-add."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from lawtion.api.deps import Session, Workspace
from lawtion.db import queries
from lawtion.domain.schemas import CaseCreate, CaseDetail, CaseSummary
from lawtion.understand.context import cache

router = APIRouter(prefix="/cases", tags=["cases"])


@router.get("")
async def list_cases(
    workspace: Workspace,
    session: Session,
    q: Annotated[
        str | None,
        Query(description='Search the way lawyers type: "412/2025", "os 412", "ramesh", "hall 4".'),
    ] = None,
) -> list[CaseSummary]:
    """Cases, soonest next hearing first. `q` narrows by number, parties, client, hall, category."""
    return await queries.search_cases(session, workspace.id, q)


@router.get("/{case_id}")
async def get_case(case_id: UUID, workspace: Workspace, session: Session) -> CaseDetail:
    """One case with its hearing history (newest first) and open tasks."""
    detail = await queries.get_case_detail(session, workspace.id, case_id)
    if detail is None:
        raise HTTPException(404, "Case not found")
    return detail


@router.post("", status_code=201)
async def create_case(body: CaseCreate, workspace: Workspace, session: Session) -> CaseDetail:
    """Quick-add a case. Case number and both parties are required."""
    created = await queries.add_case(session, workspace.id, body)
    cache.invalidate(workspace.id)
    return created
