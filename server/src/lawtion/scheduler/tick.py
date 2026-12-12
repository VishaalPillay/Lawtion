"""The scheduler tick (D39): every minute, plan the pushes now due, send them, tidy up.

It runs inside the API process, started by the app's lifespan only when push is set up.
Each tick works only while holding a transaction-level advisory lock, so two app
instances on one database never send the same push twice. Logs carry counts only.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.config import Settings
from lawtion.db.models import Notification, NotificationStatus
from lawtion.db.session import get_sessionmaker
from lawtion.scheduler import fee_due
from lawtion.scheduler.push import Sender, deliver, fee_due_message, webpush_send

log = logging.getLogger(__name__)

# One scheduler per database. Any constant works; it only has to be the same everywhere.
LOCK_KEY = 0x1A57_7019
EVERY_S = 60.0
BATCH = 50
MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(minutes=5)
KEEP_FOR = timedelta(days=30)


@dataclass
class TickResult:
    ran: bool = False  # False: another instance holds the lock
    planned: int = 0
    sent: int = 0


async def send_due(session: AsyncSession, settings: Settings, now: datetime, send: Sender) -> int:
    rows = await session.scalars(
        select(Notification)
        .where(Notification.status == NotificationStatus.pending, Notification.due_at <= now)
        .order_by(Notification.due_at)
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    )
    sent = 0
    for n in rows.all():
        case_id, hearing_id = n.payload.get("case_id"), n.payload.get("hearing_id")
        if n.kind != fee_due.KIND or not case_id or not hearing_id:
            n.status = NotificationStatus.skipped
            continue
        if not await fee_due.still_unpaid(session, n.workspace_id, hearing_id):
            n.status = NotificationStatus.skipped
            continue
        result = await deliver(
            session, n.workspace_id, fee_due_message(case_id, hearing_id), settings, now, send
        )
        if result.ok:
            n.status = NotificationStatus.sent
            n.sent_at = now
            sent += 1
        elif result.tried == 0:
            n.status = NotificationStatus.skipped  # no phone signed up any more
        else:
            n.attempts += 1
            n.last_error = str(result.last_status)
            if n.attempts >= MAX_ATTEMPTS:
                n.status = NotificationStatus.failed
            else:
                n.due_at = now + RETRY_AFTER
    return sent


async def tick(
    session: AsyncSession, settings: Settings, now: datetime, send: Sender = webpush_send
) -> TickResult:
    if not await session.scalar(select(func.pg_try_advisory_xact_lock(LOCK_KEY))):
        await session.rollback()
        return TickResult()
    planned = await fee_due.plan(session, now)
    sent = await send_due(session, settings, now, send)
    await session.execute(
        delete(Notification).where(
            Notification.status != NotificationStatus.pending,
            Notification.created_at < now - KEEP_FOR,
        )
    )
    await session.commit()  # also releases the lock
    return TickResult(ran=True, planned=planned, sent=sent)


async def run_forever(settings: Settings) -> None:
    maker = get_sessionmaker()
    while True:
        try:
            async with maker() as session:
                result = await tick(session, settings, datetime.now(UTC))
            if result.planned or result.sent:
                log.info("push tick: %d planned, %d sent", result.planned, result.sent)
        except Exception as e:  # one bad tick must not stop the reminders
            log.error("push tick failed: %s", type(e).__name__)  # no details: no PII in logs
        await asyncio.sleep(EVERY_S)


def start(settings: Settings) -> asyncio.Task[None] | None:
    """Start the tick when push is set up (never in tests). The app cancels it on shutdown."""
    if settings.env == "test" or not settings.push_configured():
        return None
    return asyncio.create_task(run_forever(settings), name="lawtion-scheduler")
