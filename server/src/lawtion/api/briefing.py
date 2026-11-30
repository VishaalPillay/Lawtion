"""Daily briefing: what is listed on a day, grouped by court hall. Read-only, no advice."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from lawtion.api.deps import Session, Workspace
from lawtion.db import queries
from lawtion.domain.schemas import Briefing, BriefingHall, BriefingItem

router = APIRouter(prefix="/briefing", tags=["briefing"])


@router.get("")
async def get_briefing(
    workspace: Workspace,
    session: Session,
    day: Annotated[
        date | None, Query(alias="date", description="Day to brief on; today if unset.")
    ] = None,
) -> Briefing:
    """Hearings listed on `date`, grouped by court hall (P2: the app reads this aloud)."""
    target = day or date.today()
    by_hall: dict[tuple[str | None, str | None], list[BriefingItem]] = {}
    for case, open_tasks in await queries.briefing_cases(session, workspace.id, target):
        by_hall.setdefault((case.court_hall, case.court_name), []).append(
            BriefingItem(
                case_id=case.id,
                case_number=case.case_number,
                title=case.title,
                item_no=case.next_item_no,
                purpose=case.next_purpose,
                client_name=case.client_name,
                open_task_count=open_tasks,
            )
        )
    halls = [
        BriefingHall(
            court_hall=hall,
            court_name=court,
            # In cause-list order, as they'll be called; unnumbered ones last.
            hearings=sorted(items, key=lambda i: (i.item_no is None, i.item_no or 0)),
        )
        for (hall, court), items in sorted(
            by_hall.items(), key=lambda kv: (kv[0][0] is None, kv[0][0] or "")
        )
    ]
    return Briefing(for_date=target, total=sum(len(h.hearings) for h in halls), halls=halls)
