"""Confirm-and-save, and the client update drafted from a saved hearing."""

from uuid import UUID

from fastapi import APIRouter, HTTPException

from lawtion.api.deps import Workspace
from lawtion.api.stub_message import draft_message
from lawtion.domain.schemas import (
    ClientMessageOut,
    ConfirmedHearing,
    HearingEntryOut,
    MessageRequest,
)

router = APIRouter(prefix="/hearings", tags=["hearings"])


@router.post("", status_code=201)
async def save_hearing(body: ConfirmedHearing, workspace: Workspace) -> HearingEntryOut:
    """Save a hearing the lawyer has confirmed. The only write in the core flow.

    `/api/drafts/*` never writes; this does, and keeps the correction history for audit.
    """
    hearing = workspace.save_hearing(body)
    if hearing is None:
        raise HTTPException(404, "Case not found")
    return hearing


@router.post("/{hearing_id}/message")
async def draft_client_message(
    hearing_id: UUID, body: MessageRequest, workspace: Workspace
) -> ClientMessageOut:
    """Draft the client update in `language` from this hearing's confirmed fields only.

    Never sent by the server: the lawyer reviews it and shares it themselves.
    """
    hearing = workspace.hearings.get(hearing_id)
    if hearing is None:
        raise HTTPException(404, "Hearing not found")
    case = workspace.cases[hearing.case_id]
    return draft_message(hearing, case, body.language)
