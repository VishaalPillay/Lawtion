"""This phone's notifications: sign up, sign out, and a test push (ARCHITECTURE §12, §14).

Signing up is always the lawyer's own tap in Settings (and the browser's own permission
prompt). Without VAPID keys these say "key not set" and the app keeps its in-app reminder.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select

from lawtion.api.deps import Session, Workspace
from lawtion.config import Settings, get_settings
from lawtion.db.models import PushSubscription
from lawtion.domain.schemas import (
    PushPublicKey,
    PushSubscriptionDelete,
    PushSubscriptionIn,
    PushTestOut,
)
from lawtion.scheduler.push import TEST_MESSAGE, Sender, deliver, webpush_send

router = APIRouter(prefix="/push", tags=["push"])

AppSettings = Annotated[Settings, Depends(get_settings)]


def get_sender() -> Sender:
    """The push service call; tests swap in a fake."""
    return webpush_send


def _require_keys(settings: Settings) -> None:
    if not settings.push_configured():
        raise HTTPException(503, "Notifications are not set up on this server (key not set)")


@router.get("/public-key")
async def public_key(settings: AppSettings) -> PushPublicKey:
    """The key the browser signs this phone up with, or null when push is not set up."""
    return PushPublicKey(
        public_key=settings.vapid_public_key if settings.push_configured() else None
    )


@router.post("/subscription", status_code=204)
async def subscribe(
    body: PushSubscriptionIn, workspace: Workspace, session: Session, settings: AppSettings
) -> None:
    """Sign this phone up for this diary's reminders. A phone already signed up (say, for an
    earlier demo diary) moves to this one."""
    _require_keys(settings)
    sub = await session.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
    )
    if sub is None:
        sub = PushSubscription(endpoint=body.endpoint, workspace_id=workspace.id)
        session.add(sub)
    sub.workspace_id = workspace.id
    sub.p256dh = body.keys.p256dh
    sub.auth = body.keys.auth
    sub.device_label = body.device_label
    sub.fail_count = 0
    await session.commit()


@router.delete("/subscription", status_code=204)
async def unsubscribe(body: PushSubscriptionDelete, workspace: Workspace, session: Session) -> None:
    """Sign this phone out. Works without keys too, so a phone can always switch it off."""
    await session.execute(
        delete(PushSubscription).where(
            PushSubscription.workspace_id == workspace.id,
            PushSubscription.endpoint == body.endpoint,
        )
    )
    await session.commit()


@router.post("/test")
async def send_test(
    workspace: Workspace,
    session: Session,
    settings: AppSettings,
    send: Annotated[Sender, Depends(get_sender)],
) -> PushTestOut:
    """Send "Notifications are on" to this diary's phones now: proof it works."""
    _require_keys(settings)
    result = await deliver(session, workspace.id, TEST_MESSAGE, settings, datetime.now(UTC), send)
    await session.commit()
    return PushTestOut(sent=result.ok)
