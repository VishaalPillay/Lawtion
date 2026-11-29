"""Case list, search, detail and quick-add."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from lawtion.api.deps import Workspace
from lawtion.domain.schemas import CaseCreate, CaseDetail, CaseSummary

router = APIRouter(prefix="/cases", tags=["cases"])


@router.get("")
async def list_cases(
    workspace: Workspace,
    q: Annotated[
        str | None,
        Query(description='Search the way lawyers type: "412/2025", "os 412", "ramesh", "hall 4".'),
    ] = None,
) -> list[CaseSummary]:
    """Cases, soonest next hearing first. `q` narrows by number, parties, client, hall, category."""
    return workspace.search_cases(q)


@router.get("/{case_id}")
async def get_case(case_id: UUID, workspace: Workspace) -> CaseDetail:
    """One case with its hearing history (newest first) and open tasks."""
    detail = workspace.case_detail(case_id)
    if detail is None:
        raise HTTPException(404, "Case not found")
    return detail


@router.post("", status_code=201)
async def create_case(body: CaseCreate, workspace: Workspace) -> CaseDetail:
    """Quick-add a case. Case number and both parties are required."""
    return workspace.add_case(body)
