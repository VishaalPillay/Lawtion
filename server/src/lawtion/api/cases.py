"""Case list, search, detail and quick-add."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from lawtion.api.deps import Session, Workspace
from lawtion.db import queries
from lawtion.domain.schemas import (
    CaseCreate,
    CaseDetail,
    CasePatch,
    CaseSummary,
    FeeAgreementIn,
)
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
    """Add a case the lawyer confirmed. Both parties are required (the case number can come
    later); the fee, contacts and a paid advance (recorded as a payment with a receipt) are
    saved with it."""
    created = await queries.add_case(session, workspace.id, body)
    cache.invalidate(workspace.id)
    return created


@router.patch("/{case_id}")
async def update_case(
    case_id: UUID, body: CasePatch, workspace: Workspace, session: Session
) -> CaseDetail:
    """Add or correct details after filing: only the fields sent change; null or "" clears
    one. 409 for a client detail on a case with no client, unless `client_name` is sent with
    it: that adds the client."""
    try:
        detail = await queries.patch_case(session, workspace.id, case_id, body)
    except queries.NoClientError:
        raise HTTPException(409, "This case has no client on record") from None
    if detail is None:
        raise HTTPException(404, "Case or contact not found")
    cache.invalidate(workspace.id)
    return detail


@router.put("/{case_id}/fee")
async def set_case_fee(
    case_id: UUID, body: FeeAgreementIn, workspace: Workspace, session: Session
) -> CaseDetail:
    """Agree a new fee for the case. Fees already charged keep their amount; the next
    appearance is charged at the new one."""
    detail = await queries.set_fee(session, workspace.id, case_id, body)
    if detail is None:
        raise HTTPException(404, "Case not found")
    cache.invalidate(workspace.id)
    return detail
