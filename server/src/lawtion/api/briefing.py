"""Daily briefing: what is listed on a day, grouped by court hall. Read-only, no advice."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from lawtion.api.deps import Workspace
from lawtion.domain.schemas import Briefing, BriefingHall, BriefingItem, TaskStatus

router = APIRouter(prefix="/briefing", tags=["briefing"])


@router.get("")
async def get_briefing(
    workspace: Workspace,
    day: Annotated[
        date | None, Query(alias="date", description="Day to brief on; today if unset.")
    ] = None,
) -> Briefing:
    """Hearings listed on `date`, grouped by court hall (P2: the app reads this aloud)."""
    target = day or date.today()
    open_counts: dict[object, int] = {}
    for t in workspace.list_tasks(status=TaskStatus.open):
        open_counts[t.case_id] = open_counts.get(t.case_id, 0) + 1

    by_hall: dict[tuple[str | None, str | None], list[BriefingItem]] = {}
    for case in workspace.search_cases(None):
        if case.next_date != target:
            continue
        item = BriefingItem(
            case_id=case.id,
            case_number=case.case_number,
            title=case.title,
            purpose=case.next_purpose,
            client_name=case.client_name,
            open_task_count=open_counts.get(case.id, 0),
        )
        by_hall.setdefault((case.court_hall, case.court_name), []).append(item)

    halls = [
        BriefingHall(court_hall=hall, court_name=court, hearings=items)
        for (hall, court), items in sorted(
            by_hall.items(), key=lambda kv: (kv[0][0] is None, kv[0][0] or "")
        )
    ]
    return Briefing(for_date=target, total=sum(len(h.hearings) for h in halls), halls=halls)
