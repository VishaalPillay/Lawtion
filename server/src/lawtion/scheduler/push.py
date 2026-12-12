"""Web push to the lawyer's own phones (VAPID, `pywebpush`; ARCHITECTURE §12).

Lock screens are public and push services keep the encrypted payload, so a message carries
no names, amounts or case facts: a short line and where to open the app. Details load when
the app opens.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pywebpush import WebPushException, webpush
from requests import RequestException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.config import Settings
from lawtion.db.models import PushSubscription

# The push service says this phone's subscription is gone: forget it.
GONE = frozenset({404, 410})
# Keep an undelivered push this long (phone off or offline), then drop it.
TTL_S = 12 * 3600


@dataclass(frozen=True)
class PushMessage:
    title: str
    body: str
    url: str  # where a tap opens the app
    tag: str  # one notification per tag on the phone: a repeat replaces, never stacks

    def to_json(self) -> str:
        return json.dumps(
            {"title": self.title, "body": self.body, "url": self.url, "tag": self.tag}
        )


def fee_due_message(case_id: str, hearing_id: str) -> PushMessage:
    """The 7 pm reminder for one unpaid appearance (D57). Ids only: no client name."""
    return PushMessage(
        title="Fee not paid yet",
        body="Payment for your last court appearance isn't in. Draft a message?",
        url=f"/cases/{case_id}?remind={hearing_id}",
        tag=f"fee_due:{hearing_id}",
    )


TEST_MESSAGE = PushMessage(
    title="Notifications are on",
    body="At 7 pm LAWTION tells you when a fee from that day's hearing is still unpaid.",
    url="/settings",
    tag="test",
)

# One push to one phone: returns the push service's HTTP status, 0 when it didn't answer.
Sender = Callable[[PushSubscription, str, Settings], Awaitable[int]]


async def webpush_send(sub: PushSubscription, data: str, settings: Settings) -> int:
    key = settings.vapid_private_key
    if key is None:
        return 0

    def send() -> int:
        try:
            response = webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=data,
                vapid_private_key=key.get_secret_value(),
                # A fresh dict each time: pywebpush writes `aud` and `exp` into it.
                vapid_claims={"sub": settings.vapid_subject},
                ttl=TTL_S,
                timeout=10,
            )
        except WebPushException as e:
            return e.response.status_code if e.response is not None else 0
        except RequestException:
            return 0
        return response.status_code if isinstance(response, Response) else 0

    return await asyncio.to_thread(send)  # pywebpush is synchronous


@dataclass
class Delivery:
    ok: int = 0  # phones the push service accepted it for
    tried: int = 0  # phones it was sent to (0: this diary has none now)
    last_status: int = 0


async def deliver(
    session: AsyncSession,
    workspace_id: UUID,
    message: PushMessage,
    settings: Settings,
    now: datetime,
    send: Sender = webpush_send,
) -> Delivery:
    """Send one message to every phone of this diary. Gone subscriptions are deleted; the
    caller commits."""
    subs = await session.scalars(
        select(PushSubscription).where(PushSubscription.workspace_id == workspace_id)
    )
    result = Delivery()
    data = message.to_json()
    for sub in subs.all():
        status = await send(sub, data, settings)
        result.tried += 1
        result.last_status = status
        if 200 <= status < 300:
            result.ok += 1
            sub.last_ok_at = now
            sub.fail_count = 0
        elif status in GONE:
            await session.delete(sub)
        else:
            sub.fail_count += 1
    return result
