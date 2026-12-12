"""Confirm-and-save, and the client update drafted from a saved hearing."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from lawtion.api.deps import Session, Workspace
from lawtion.config import Settings, get_settings
from lawtion.db import queries
from lawtion.domain.schemas import (
    ClientMessageOut,
    ConfirmedHearing,
    FeeReminderRequest,
    HearingEntryOut,
    HearingPayment,
    MessageRequest,
    MessageSource,
    PaymentOut,
    SharedRequest,
    TaskOwner,
)
from lawtion.messaging import (
    FeeReminderFacts,
    MessageFacts,
    draft_client_message,
    draft_fee_reminder,
)
from lawtion.providers.factory import get_translator
from lawtion.understand.context import cache

router = APIRouter(prefix="/hearings", tags=["hearings"])


@router.post("", status_code=201)
async def save_hearing(
    body: ConfirmedHearing, workspace: Workspace, session: Session
) -> HearingEntryOut:
    """Save a hearing the lawyer has confirmed. The only write in the core flow.

    `/api/drafts/*` never writes; this does, and keeps the correction history for audit.
    If the case has a per-appearance fee and `appeared` is true, the fee is charged in the
    same transaction and returned as `fee`.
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
        today=queries.today_ist(),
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


@router.post("/{hearing_id}/payment", status_code=201)
async def pay_hearing_fee(
    hearing_id: UUID, body: HearingPayment, workspace: Workspace, session: Session
) -> PaymentOut:
    """The lawyer tapped "Yes, paid": record what is still owed for this hearing's
    appearance fee as a payment with a receipt. Asking again returns the same payment."""
    try:
        payment = await queries.pay_hearing_fee(session, workspace.id, hearing_id, body)
    except queries.NoFeeError:
        raise HTTPException(409, "This hearing charged no fee") from None
    if payment is None:
        raise HTTPException(404, "Hearing not found")
    cache.invalidate(workspace.id)
    return payment


@router.post("/{hearing_id}/fee-reminder")
async def draft_fee_reminder_for(
    hearing_id: UUID, body: FeeReminderRequest, workspace: Workspace, session: Session
) -> ClientMessageOut:
    """Draft a polite reminder for this hearing's unpaid appearance fee, in `language`.

    From a template only (the client's name, the case number, the hearing's day, the
    amount): no case facts and no AI. Never sent by the server: the lawyer reads it and
    shares it themselves.
    """
    found = await queries.get_hearing(session, workspace.id, hearing_id)
    if found is None:
        raise HTTPException(404, "Hearing not found")
    hearing, case = found
    if hearing.fee is None:
        raise HTTPException(409, "This hearing charged no fee")
    draft = draft_fee_reminder(
        FeeReminderFacts(
            client_name=case.client_name,
            case_label=case.case_number or case.title,
            hearing_date=hearing.hearing_date,
            amount_paise=hearing.fee.amount_paise,
        ),
        body.language,
    )
    return ClientMessageOut(
        language=draft.language,
        body=draft.body,
        gloss_en=draft.gloss_en,
        flags=draft.flags,
        source=MessageSource.template,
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
