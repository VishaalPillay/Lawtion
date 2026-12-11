"""Stage 7 (§9): a fixed, workspace-scoped query and a template, built only from the rows it
returns. The AI never queries the database and never writes the answer. Reads the database
itself, never the context cache, so a just-saved date is never missed.

Built: `day_schedule`, `next_date`. Money isn't recorded yet, so `money_owed` and `earnings`
say so (never "nothing due"). TODO: `case_status`, `tasks_due`, `lapsed_cases`, and Tamil and
Hindi templates; until then answers are English and `speech_lang` says so.
"""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.db import queries
from lawtion.domain.schemas import (
    Answer,
    AnswerItem,
    CaseMatchStatus,
    CaseSummary,
    Language,
    QueryType,
    QuestionPlan,
)

REFUSE_ADVICE = "I can only help with your diary."
UNKNOWN = "I can answer about your diary: what is listed on a day, and a case's next date."
NOT_YET = "I can't answer that yet. Ask what is listed on a day, or a case's next date."
NO_DIARY = "No diary is open, so I can't look that up."
NO_OWED = "Money isn't recorded in your diary yet, so I can't tell what is due."
NO_EARNINGS = "Money isn't recorded in your diary yet, so I can't tell what you received."
NOT_FOUND = "I couldn't find that case in your diary."


def full_date(day: date) -> str:
    """Always with the weekday and the year."""
    return f"{day:%A} {day.day} {day:%B %Y}"


def _say(text: str, items: Sequence[AnswerItem] = ()) -> Answer:
    return Answer(answer_text=text, items=list(items), speech_lang=Language.en)


def _hall(court_hall: str | None) -> str | None:
    """The hall as the diary holds it ("Hall 4", "Court 7"); a bare number gets "Hall"."""
    if not court_hall or not court_hall.strip():
        return None
    hall = court_hall.strip()
    return f"Hall {hall}" if hall.isdigit() else hall


def _listed(case: CaseSummary) -> str:
    parts = [
        _hall(case.court_hall),
        f"item {case.next_item_no}" if case.next_item_no else None,
        case.next_purpose,
    ]
    return ", ".join(p for p in parts if p)


async def _day_schedule(session: AsyncSession, workspace_id: UUID, day: date) -> Answer:
    cases = [c for c, _ in await queries.briefing_cases(session, workspace_id, day)]
    if not cases:
        return _say(f"Nothing is listed on {full_date(day)}.")
    items = [
        AnswerItem(title=c.title, detail=_listed(c) or None, case_id=c.id, on_date=day)
        for c in cases
    ]
    count = "1 case" if len(cases) == 1 else f"{len(cases)} cases"
    lines = "; ".join(f"{i.title} ({i.detail})" if i.detail else i.title for i in items)
    return _say(f"{count} on {full_date(day)}: {lines}.", items)


async def _next_date(
    session: AsyncSession, workspace_id: UUID, plan: QuestionPlan, today: date
) -> Answer:
    match = plan.case_match
    if match.status is CaseMatchStatus.ambiguous:
        items = [AnswerItem(title=c.title, case_id=c.case_id) for c in match.candidates]
        return _say(f"Which case did you mean: {' or '.join(i.title for i in items)}?", items)
    case = (
        await queries.get_case_detail(session, workspace_id, match.case_id)
        if match.case_id
        else None
    )
    if case is None:
        return _say(NOT_FOUND)
    if case.next_date is None:
        return _say(f"No next date is recorded for {case.title}.")
    item = AnswerItem(
        title=case.title, detail=_listed(case) or None, case_id=case.id, on_date=case.next_date
    )
    if case.next_date < today:
        text = (
            f"{case.title}: the last date recorded was {full_date(case.next_date)}, nothing after."
        )
    else:
        purpose = f", for {case.next_purpose}" if case.next_purpose else ""
        text = f"{case.title} is next on {full_date(case.next_date)}{purpose}."
    return _say(text, [item])


async def answer(
    plan: QuestionPlan,
    *,
    session: AsyncSession | None,
    workspace_id: UUID | None,
    today: date,
) -> Answer:
    kind = plan.query_type
    if kind is QueryType.advice:
        return _say(REFUSE_ADVICE)
    if kind is QueryType.unknown:
        return _say(UNKNOWN)
    if session is None or workspace_id is None:
        return _say(NO_DIARY)
    if kind is QueryType.day_schedule:
        return await _day_schedule(session, workspace_id, plan.day.value or today)
    if kind is QueryType.next_date:
        return await _next_date(session, workspace_id, plan, today)
    if kind is QueryType.money_owed:
        return _say(NO_OWED)
    if kind is QueryType.earnings:
        return _say(NO_EARNINGS)
    return _say(NOT_YET)
