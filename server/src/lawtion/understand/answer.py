"""Stage 7 (§9): a fixed, workspace-scoped query and a template, built only from the rows it
returns. Reads the database itself, never the context cache, so a just-saved date is never
missed. These templates answer first and stand whenever the AI can't (no key, no consent, rate
limit); a question they can't answer goes to `agent.py` (D61).

Built: `day_schedule`, `next_date`, `money_owed`, `earnings` (all time, from the ledger),
`tasks_due` (open tasks, who must do each, for the case asked about or all), `case_status`
(one case: the detail asked about, its fee, court, hall…, or how it stands).
TODO: `lapsed_cases`, and Tamil and Hindi templates; until then answers are
English and `speech_lang` says so.
"""

import re
from collections.abc import Callable, Sequence
from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.db import queries
from lawtion.domain.schemas import (
    Answer,
    AnswerItem,
    CaseEditField,
    CaseMatchStatus,
    CaseSummary,
    FeeKind,
    Language,
    QueryType,
    QuestionPlan,
    TaskOwner,
    TaskStatus,
)

REFUSE_ADVICE = "I can only help with your diary."
UNKNOWN = "I can answer about your diary: what is listed on a day, and a case's next date."
NOT_YET = "I can't answer that yet. Ask what is listed on a day, or a case's next date."
NO_DIARY = "No diary is open, so I can't look that up."
NO_OWED = "No client owes you anything in your diary."
NO_EARNINGS = "No payment is recorded in your diary yet."
NOT_FOUND = "I couldn't find that case in your diary."


def full_date(day: date) -> str:
    """Always with the weekday and the year."""
    return f"{day:%A} {day.day} {day:%B %Y}"


def rupees(paise: int) -> str:
    """Indian grouping: 120000000 paise -> "₹12,00,000"; paise shown only when there are any."""
    whole, part = divmod(abs(paise), 100)
    digits = str(whole)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        head = ",".join(re.findall(r"\d{1,2}(?=(?:\d{2})*$)", head))
        digits = f"{head},{tail}"
    sign = "-" if paise < 0 else ""
    return f"{sign}₹{digits}" + (f".{part:02d}" if part else "")


def _by_client(
    cases: Sequence[CaseSummary], pick: Callable[[CaseSummary], int]
) -> list[tuple[str, int, list[CaseSummary]]]:
    """(client, total, cases) for every client with a non-zero total, biggest first."""
    grouped: dict[str, list[CaseSummary]] = {}
    for c in cases:
        if pick(c):
            grouped.setdefault(c.client_name or c.title, []).append(c)
    rows = [(name, sum(pick(c) for c in cs), cs) for name, cs in grouped.items()]
    return sorted(rows, key=lambda r: -r[1])


async def _money(session: AsyncSession, workspace_id: UUID, owed: bool) -> Answer:
    cases = await queries.search_cases(session, workspace_id, None)
    rows = _by_client(
        cases, (lambda c: max(c.balance_paise, 0)) if owed else (lambda c: c.paid_paise)
    )
    if not rows:
        return _say(NO_OWED if owed else NO_EARNINGS)
    total = rupees(sum(r[1] for r in rows))
    items = [
        AnswerItem(title=name, detail=f"{rupees(amount)} · {', '.join(c.title for c in cs)}",
                   case_id=cs[0].id)
        for name, amount, cs in rows
    ]  # fmt: skip
    listed = "; ".join(f"{name} {rupees(amount)}" for name, amount, _ in rows)
    if owed:
        who = "1 client owes" if len(rows) == 1 else f"{len(rows)} clients owe"
        return _say(f"{who} you {total} in all: {listed}.", items)
    return _say(f"You have received {total} in all: {listed}.", items)


MAX_TASKS_SAID = 8
_WHO = {
    TaskOwner.lawyer: "you",
    TaskOwner.client: "the client",
    TaskOwner.opposite_party: "the other side",
}


async def _tasks_due(session: AsyncSession, workspace_id: UUID, plan: QuestionPlan) -> Answer:
    """Open tasks and who must do each. A name that fits several cases (a client with two)
    lists the tasks of all of them: reading more never hurts."""
    match = plan.case_match
    cases = (
        [match.case_id]
        if match.status is CaseMatchStatus.matched and match.case_id
        else [c.case_id for c in match.candidates]
        if match.status is CaseMatchStatus.ambiguous
        else []
    )
    found = await queries.list_tasks(session, workspace_id, status=TaskStatus.open)
    tasks = [t for t in found if not cases or t.case_id in cases]
    if not tasks:
        if len(cases) == 1:
            title = next((c.title for c in match.candidates if c.case_id == cases[0]), None)
            return _say(f"{title} has no open tasks." if title else "No open tasks there.")
        return _say("No open tasks in your diary." if not cases else "No open tasks there.")
    by_case: dict[str, list[str]] = {}
    for t in tasks[:MAX_TASKS_SAID]:
        by_case.setdefault(t.case_title or "", []).append(f"{_WHO[t.owner]}: {t.description}")
    said = "; ".join(f"{title}: {', '.join(lines)}" for title, lines in by_case.items())
    more = len(tasks) - MAX_TASKS_SAID
    count = "1 open task" if len(tasks) == 1 else f"{len(tasks)} open tasks"
    items = [
        AnswerItem(title=t.case_title or t.description, detail=f"{_WHO[t.owner]}: {t.description}",
                   case_id=t.case_id, on_date=t.due_before)
        for t in tasks
    ]  # fmt: skip
    return _say(f"{count}. {said}" + (f"; and {more} more." if more > 0 else "."), items)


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


def _fee_words(case: CaseSummary) -> str:
    fee = case.fee
    if fee is None or (fee.appearance_fee_paise is None and fee.total_paise is None):
        return f"No fee is recorded for {case.title}."
    parts: list[str] = []
    if fee.appearance_fee_paise:
        parts.append(f"{rupees(fee.appearance_fee_paise)} per appearance")
    if fee.total_paise:
        whole = "per stage" if fee.kind is FeeKind.per_stage else "for the whole case"
        parts.append(f"{rupees(fee.total_paise)} {whole}")
    text = f"The fee for {case.title} is {' and '.join(parts)}."
    if case.billed_paise or case.paid_paise:
        text += (
            f" Billed {rupees(case.billed_paise)}, paid {rupees(case.paid_paise)},"
            f" owed {rupees(max(case.balance_paise, 0))}."
        )
    return text


def _detail_words(case: CaseSummary, about: CaseEditField | None) -> str:
    """One detail of the case, or how it stands. Only what the diary holds; never a guess."""
    title = case.title
    if about in (CaseEditField.appearance_fee, CaseEditField.total_fee):
        return _fee_words(case)
    if about is CaseEditField.advance:
        if not case.advance_paise:
            return f"No advance is recorded for {title}."
        paid = {True: "paid", False: "not paid yet", None: ""}[case.advance_paid]
        return f"The advance for {title} is {rupees(case.advance_paise)}" + (
            f", {paid}." if paid else "."
        )
    if about is CaseEditField.case_number:
        return (
            f"{title} is {case.case_number}."
            if case.case_number
            else f"No case number is recorded for {title} yet."
        )
    if about is CaseEditField.court_hall:
        hall = _hall(case.court_hall)
        return f"{title} is in {hall}." if hall else f"No hall is recorded for {title}."
    if about is CaseEditField.court_name:
        where = ", ".join(x for x in (case.court_name, _hall(case.court_hall)) if x)
        return f"{title} is in {where}." if where else f"No court is recorded for {title}."
    if about is CaseEditField.opposite_advocate:
        if not case.opposite_advocate:
            return f"No advocate for the other side is recorded for {title}."
        return f"The other side's advocate in {title} is {case.opposite_advocate}."
    # How it stands: the last outcome, the next date, what the client owes.
    bits = []
    if case.last_outcome:
        bits.append(f"last time it was {case.last_outcome.value.replace('_', ' ')}")
    if case.next_date:
        bits.append(f"next on {full_date(case.next_date)}")
    if case.balance_paise > 0:
        bits.append(f"{rupees(case.balance_paise)} still owed")
    return f"{title}: {', '.join(bits)}." if bits else f"Nothing is recorded yet for {title}."


async def _case_status(session: AsyncSession, workspace_id: UUID, plan: QuestionPlan) -> Answer:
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
    item = AnswerItem(title=case.title, case_id=case.id, on_date=case.next_date)
    return _say(_detail_words(case, plan.asked_about), [item])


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
    if kind is QueryType.tasks_due:
        return await _tasks_due(session, workspace_id, plan)
    if kind is QueryType.case_status:
        return await _case_status(session, workspace_id, plan)
    if kind in (QueryType.money_owed, QueryType.earnings):
        return await _money(session, workspace_id, owed=kind is QueryType.money_owed)
    return _say(NOT_YET)
