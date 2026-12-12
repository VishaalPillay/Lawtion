"""The 7 pm fee reminder (D57): one push per appearance fee charged today and still unpaid.

Planned only for hearings held today and saved before 7 pm IST: a hearing saved after
7 pm was just asked about on screen ("Did {client} pay?"), so a push minutes later would
only repeat it. Diaries with no phone signed up are never planned for, so a demo diary gets
a push only when its lawyer turned notifications on.
"""

from datetime import UTC, datetime, time
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.db.queries import IST

REMIND_AT = time(19, 0)
KIND = "fee_due"  # written into _PLAN as a literal too

_PLAN = text("""
INSERT INTO notification
    (id, workspace_id, kind, dedup_key, due_at, status, attempts, payload, created_at)
SELECT gen_random_uuid(), fee.workspace_id, 'fee_due', 'fee_due:' || fee.hearing_entry_id,
       :now, 'pending', 0,
       jsonb_build_object('case_id', fee.case_id::text, 'hearing_id', fee.hearing_entry_id::text),
       :now
FROM ledger_entry AS fee
JOIN hearing_entry AS h ON h.id = fee.hearing_entry_id
WHERE fee.kind = 'appearance_fee'
  AND h.hearing_date = :today
  AND fee.recorded_at >= :day_start AND fee.recorded_at < :cutoff
  AND EXISTS (SELECT 1 FROM push_subscription AS s WHERE s.workspace_id = fee.workspace_id)
  AND NOT EXISTS (SELECT 1 FROM ledger_entry AS r WHERE r.reverses_id = fee.id)
  AND fee.amount_paise > COALESCE((
        SELECT -SUM(p.amount_paise) FROM ledger_entry AS p
        WHERE p.hearing_entry_id = fee.hearing_entry_id AND p.kind = 'payment'), 0)
ON CONFLICT (workspace_id, dedup_key) DO NOTHING
""")

# Paid in full in the meantime (the lawyer tapped Paid after the plan, before the send)?
_STILL_UNPAID = text("""
SELECT fee.amount_paise > COALESCE((
         SELECT -SUM(p.amount_paise) FROM ledger_entry AS p
         WHERE p.hearing_entry_id = fee.hearing_entry_id AND p.kind = 'payment'), 0)
FROM ledger_entry AS fee
WHERE fee.workspace_id = :workspace_id AND fee.hearing_entry_id = :hearing_id
  AND fee.kind = 'appearance_fee'
  AND NOT EXISTS (SELECT 1 FROM ledger_entry AS r WHERE r.reverses_id = fee.id)
""")


async def plan(session: AsyncSession, now: datetime) -> int:
    """Queue today's reminders once it is 7 pm in India. Safe to run every tick: each
    hearing's reminder is inserted once (`dedup_key`). Returns how many were new."""
    local = now.astimezone(IST)
    if local.time() < REMIND_AT:
        return 0
    today = local.date()
    result = await session.execute(
        _PLAN,
        {
            "now": now,
            "today": today,
            "day_start": datetime.combine(today, time(0), IST).astimezone(UTC),
            "cutoff": datetime.combine(today, REMIND_AT, IST).astimezone(UTC),
        },
    )
    return getattr(result, "rowcount", 0) or 0


async def still_unpaid(session: AsyncSession, workspace_id: UUID, hearing_id: str) -> bool:
    unpaid = await session.scalar(
        _STILL_UNPAID, {"workspace_id": workspace_id, "hearing_id": UUID(hearing_id)}
    )
    return bool(unpaid)
