"""Payments the lawyer records: the payment card, a paid advance, "yes, paid"."""

from fastapi import APIRouter, HTTPException

from lawtion.api.deps import Session, Workspace
from lawtion.db import queries
from lawtion.domain.schemas import PaymentCreate, PaymentOut
from lawtion.understand.context import cache

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("", status_code=201)
async def record_payment(body: PaymentCreate, workspace: Workspace, session: Session) -> PaymentOut:
    """Record a payment the lawyer confirmed, with the next receipt number.

    Nothing moves money: this writes down what the client already paid. A retry with the
    same `action_id` returns the payment already saved.
    """
    try:
        payment = await queries.record_payment(session, workspace.id, body)
    except queries.WrongCaseError:
        raise HTTPException(422, "That hearing belongs to another case") from None
    if payment is None:
        raise HTTPException(404, "Case not found")
    cache.invalidate(workspace.id)
    return payment
