"""Confirm-and-save, and the client update drafted from a saved hearing."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from lawtion.api.deps import Session, Workspace
from lawtion.config import Settings, get_settings
from lawtion.db import queries
from lawtion.domain.schemas import (
    ClientMessageOut,
    ConfirmedHearing,
    HearingEntryOut,
    MessageRequest,
    MessageSource,
    SharedRequest,
    TaskOwner,
)
from lawtion.messaging import MessageFacts, draft_client_message
from lawtion.providers.factory import get_translator
from lawtion.understand.context import cache

router = APIRouter(prefix="/hearings", tags=["hearings"])

# The lawyers are in India (no daylight saving), so "today" is the date in IST, whatever
# timezone the server runs in.
IST = timezone(timedelta(hours=5, minutes=30))


@router.post("", status_code=201)
async def save_hearing(
    body: ConfirmedHearing, workspace: Workspace, session: Session
) -> HearingEntryOut:
    """Save a hearing the lawyer has confirmed. The only write in the core flow.

    `/api/drafts/*` never writes; this does, and keeps the correction history for audit.
    """
    hearing = await queries.save_hearing(session, workspace.id, body)
    if hearing is None:
        raise HTTPException(404, "Case not found")
    cache.invalidate(workspace.id)
    return hearing


@router.post("/{hearing_id}/message")
async def draft_client_message_for(
    hearing_id: UUID,
    body: MessageRequest,
    workspace: Workspace,
    session: Session,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ClientMessageOut:
    """Draft the client update in `language` from this hearing's confirmed fields only.

    Template first; free-text client tasks are translated only if a translator is configured
    AND the workspace has given AI consent. Never sent by the server: the lawyer reviews it
    and shares it themselves.
    """
    found = await queries.get_hearing(session, workspace.id, hearing_id)
    if found is None:
        raise HTTPException(404, "Hearing not found")
    hearing, case = found
    facts = MessageFacts(
        client_name=case.client_name,
        case_title=case.title,
        case_number=case.case_number,
        outcome=hearing.outcome,
        hearing_date=hearing.hearing_date,
        today=datetime.now(UTC).astimezone(IST).date(),
        next_date=hearing.next_date,
        next_purpose=hearing.next_purpose,
        client_tasks=[t.description for t in hearing.tasks if t.owner == TaskOwner.client],
    )
    translator = get_translator(settings) if workspace.ai_consent else None
    draft = await draft_client_message(facts, body.language, translator=translator)
    return ClientMessageOut(
        language=draft.language,
        body=draft.body,
        gloss_en=draft.gloss_en,
        flags=draft.flags,
        source=MessageSource(draft.source),
    )


@router.post("/{hearing_id}/shared")
async def mark_client_update_shared(
    hearing_id: UUID, body: SharedRequest, workspace: Workspace, session: Session
) -> HearingEntryOut:
    """Record that the lawyer shared the client update (called when they tap Share on
    WhatsApp). Case history then shows it as shared. Each share is kept, with its text."""
    hearing = await queries.mark_shared(session, workspace.id, hearing_id, body)
    if hearing is None:
        raise HTTPException(404, "Hearing not found")
    return hearing
