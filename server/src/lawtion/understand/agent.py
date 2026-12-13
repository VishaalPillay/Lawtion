"""The question agent (D61, [PROPOSED]): for a question the templates in `answer.py` can't
answer well, the LLM looks things up in the lawyer's own diary through a few fixed, read-only
tools and phrases a short answer.

Safe by construction:
- The diary is loaded once (`queries.get_diary`, this workspace only). Tools are pure
  functions over that snapshot: the LLM never writes SQL and never sees another workspace.
- Our code does every sum, count and ranking; the LLM only picks tools and phrases.
- At most `MAX_STEPS` calls, inside one time limit, then it must answer.
- Every number, date and name in the answer must appear in what the tools returned, the
  question or today's date (`unsupported`); otherwise the answer is dropped and the template
  answer stands. Advice is refused before we get here and checked again on the answer.
- Phones are never handed to the LLM. Logs carry counts only.

When it runs (`needed`): the question type isn't built or is unknown, the question has
analysis words (how many, most, total, compare, kitne, sabse, evlo, ellam...), the question
model is unsure, or the template found nothing. A sure, built question ("next date for Ramesh
vs Suresh") stays template-only: instant, free, and nothing leaves the server.
"""

import asyncio
import calendar
import difflib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

import structlog
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.db import queries
from lawtion.db.seed import court_day
from lawtion.domain.schemas import (
    Answer,
    AnswerItem,
    CaseDetail,
    FieldStatus,
    Language,
    QueryType,
    QuestionPlan,
    TaskOut,
    TaskOwner,
    TaskStatus,
)
from lawtion.providers.base import LlmProvider, ProviderError
from lawtion.understand.answer import NOT_FOUND, NOT_YET, UNKNOWN, full_date, rupees
from lawtion.understand.extract.question import load_question_model
from lawtion.understand.normalise import AnalysisView
from lawtion.understand.route import model_input

log = structlog.get_logger()

MAX_STEPS = 3  # LLM calls per question, the last one must answer
MAX_CALLS_PER_STEP = 3
MAX_ROWS = 20  # rows per tool result: small prompts, small bills
SURE_P = 0.85  # the question model below this: let the agent look

BUILT = {
    QueryType.day_schedule,
    QueryType.next_date,
    QueryType.money_owed,
    QueryType.earnings,
    QueryType.tasks_due,
}
_ANALYSIS = re.compile(
    r"\bhow\s+(?:many|much)\b|\bmost\b|\bleast\b|\bhighest\b|\blowest\b|\bbiggest\b|\bbest\b"
    r"|\btotal\b|\bcompare\b|\banaly[sz]\w*|\bcount\b|\bnumber\s+of\b|\baverage\b"
    r"|\ball\s+(?:my\s+|the\s+)?(?:clients|cases|hearings|payments|money)\b|\bwhich\s+client\b"
    r"|\bweeks?\b|\bmonths?\b|\beverything\b|\bhaf?te\b|\bmahine\b|\bvaaram\b|\bmaasam\b"
    r"|\bkitn[eai]\b|\bsabse\b|\bjyaa?da\b|\bzyaa?da\b|\bkul\b"
    r"|\bev(?:a|v)?lo\b|\bevvalavu\b|\bet+h?anai\b|\bellaa?m\b|\bmoth(?:a|t)ham?\b|\badhigam\b",
    re.IGNORECASE,
)
_TEMPLATE_GAVE_UP = {NOT_FOUND, NOT_YET, UNKNOWN}


def needed(view: AnalysisView, plan: QuestionPlan, answered: Answer | None) -> bool:
    """Whether the templates' answer should be checked and improved by the agent."""
    kind = plan.query_type
    if kind is QueryType.advice:
        return False  # refused, never looked up
    if (
        kind is QueryType.case_status
        and plan.asked_about is not None
        and answered is not None
        and answered.answer_text not in _TEMPLATE_GAVE_UP
    ):
        return False  # one detail, read from that case's file: nothing to improve
    if kind not in BUILT:
        return True
    if _ANALYSIS.search(view.latin):
        return True  # "how many clients" read as a day's list: the type is likely wrong
    if answered is None or answered.answer_text in _TEMPLATE_GAVE_UP:
        return True
    if (
        kind is QueryType.day_schedule
        and plan.day.status is FieldStatus.inferred
        and plan.day.evidence is None
        and not answered.items
    ):
        return True  # no day said and nothing found: probably not a day's list at all
    return not _model_sure(view)


def _model_sure(view: AnalysisView) -> bool:
    clf = load_question_model()
    if clf is None:
        return True  # rules alone: nothing to be unsure about
    proba = clf.predict_proba(model_input(view))
    return max(proba.values(), default=0.0) >= SURE_P


# --- The diary snapshot and the tools -------------------------------------------------


@dataclass
class Snapshot:
    today: date
    cases: list[CaseDetail]
    tasks: list[TaskOut]

    def __post_init__(self) -> None:
        self.refs = {f"c{i + 1}": c for i, c in enumerate(self.cases)}
        self.ref_of = {c.id: ref for ref, c in self.refs.items()}

    def case(self, ref: str | None) -> CaseDetail | None:
        return self.refs.get((ref or "").strip().lower())


def _client(c: CaseDetail) -> str:
    return c.client_name or c.title


def _brief(s: Snapshot, c: CaseDetail) -> dict[str, object]:
    row: dict[str, object] = {"ref": s.ref_of[c.id], "title": c.title, "client": _client(c)}
    if c.case_number:
        row["number"] = c.case_number
    if c.case_type:
        row["type"] = c.case_type.value
    if c.next_date:
        row["next_date"] = full_date(c.next_date)
    if c.next_purpose:
        row["purpose"] = c.next_purpose
    return row


def overview(s: Snapshot) -> dict[str, object]:
    active = [c for c in s.cases if c.status == "active"]
    by_type: dict[str, int] = {}
    for c in s.cases:
        key = c.case_type.value if c.case_type else "not set"
        by_type[key] = by_type.get(key, 0) + 1
    upcoming = [c for c in s.cases if c.next_date and c.next_date >= s.today]
    return {
        "cases": len(s.cases),
        "active_cases": len(active),
        "clients": len({_client(c) for c in s.cases}),
        "cases_by_type": by_type,
        "hearings_recorded": sum(len(c.history) for c in s.cases),
        "cases_with_a_coming_date": len(upcoming),
        "open_tasks": sum(1 for t in s.tasks if t.status is TaskStatus.open),
        "fees_billed": rupees(sum(c.billed_paise for c in s.cases)),
        "received": rupees(sum(c.paid_paise for c in s.cases)),
        "owed_to_you": rupees(sum(max(c.balance_paise, 0) for c in s.cases)),
        # The usual rankings, so most questions need no look-up (one call, not three).
        "top_clients_by_hearings": _top(s, lambda cs: sum(len(c.history) for c in cs)),
        "top_clients_by_cases": _top(s, len),
        "top_clients_by_paid": _top(s, lambda cs: sum(c.paid_paise for c in cs), money=True),
        "top_clients_by_owed": _top(
            s, lambda cs: sum(max(c.balance_paise, 0) for c in cs), money=True
        ),
        "listed_this_week": listings(s, None, None, "this_week")["listed_count"],
    }


def _top(
    s: Snapshot, score: Callable[[list[CaseDetail]], int], *, money: bool = False, n: int = 3
) -> list[str]:
    """ "Name: value" for the `n` clients with the highest non-zero `score`, ties kept."""
    per: dict[str, list[CaseDetail]] = {}
    for c in s.cases:
        per.setdefault(_client(c), []).append(c)
    scored = sorted(((score(cs), name) for name, cs in per.items()), key=lambda x: -x[0])
    scored = [x for x in scored if x[0]]
    if len(scored) > n:
        cut = scored[n - 1][0]
        scored = [x for x in scored if x[0] >= cut]
    return [f"{name}: {rupees(v) if money else v}" for v, name in scored]


def find_cases(s: Snapshot, text: str | None) -> list[dict[str, object]]:
    words = [w for w in re.findall(r"\w+", (text or "").lower()) if len(w) >= 3]
    if not words:
        return []
    hits = []
    for c in s.cases:
        names = " ".join(
            x or "" for x in (c.title, c.petitioner, c.respondent, c.client_name, c.case_number)
        ).lower()
        vocab = re.findall(r"\w+", names)
        if any(w in names or difflib.get_close_matches(w, vocab, n=1, cutoff=0.8) for w in words):
            row = _brief(s, c)
            if c.open_tasks:
                row["open_tasks"] = [t.description for t in c.open_tasks[:5]]
            hits.append(row)
    return hits[:MAX_ROWS]


def case_detail(s: Snapshot, ref: str | None) -> dict[str, object]:
    c = s.case(ref)
    if c is None:
        return {"error": "no such case ref; use find_cases first"}
    row = _brief(s, c) | {
        "status": c.status,
        "court": ", ".join(x for x in (c.court_name, c.court_hall) if x) or None,
        "our_side": c.our_side.value if c.our_side else None,
        "opposite_advocate": c.opposite_advocate,
        "allegations": c.allegations,
        "last_outcome": c.last_outcome.value if c.last_outcome else None,
        # The fee agreed: not the same as what has been billed so far.
        "fee_per_appearance": (
            rupees(c.fee.appearance_fee_paise) if c.fee and c.fee.appearance_fee_paise else None
        ),
        "fee_for_the_case": rupees(c.fee.total_paise) if c.fee and c.fee.total_paise else None,
        "advance": rupees(c.advance_paise) if c.advance_paise else None,
        "billed": rupees(c.billed_paise),
        "paid": rupees(c.paid_paise),
        "owes": rupees(max(c.balance_paise, 0)),
        "hearings_recorded": len(c.history),
        "hearings": [
            {
                "date": full_date(h.hearing_date),
                "outcome": h.outcome.value,
                "next_date": full_date(h.next_date) if h.next_date else None,
            }
            for h in c.history[:10]
        ],
        "open_tasks": [t.description for t in c.open_tasks[:10]],
    }
    return {k: v for k, v in row.items() if v not in (None, [], "")}


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat((text or "").strip())
    except ValueError:
        return None


PERIODS = (
    "today", "tomorrow", "yesterday", "this_week", "next_week", "last_week", "this_month",
    "next_month", "last_month", "coming", "past",
)  # fmt: skip


def period(name: str, today: date) -> tuple[date, date] | None:
    """Our code turns a period into dates (the LLM points, our code reads). A week is the
    court week, Monday to Saturday; at the weekend "this week" is the coming one, as a
    lawyer means it on a Sunday."""
    monday = today - timedelta(days=today.weekday())
    if today.weekday() >= 5:
        monday += timedelta(days=7)
    first_of_month = today.replace(day=1)
    next_month = (first_of_month + timedelta(days=32)).replace(day=1)
    last_month = (first_of_month - timedelta(days=1)).replace(day=1)
    month_after = (next_month + timedelta(days=32)).replace(day=1)
    spans = {
        "today": (today, today),
        "tomorrow": (court_day(today, 0 if today.weekday() >= 5 else 1),) * 2,
        "yesterday": (court_day(today, -1),) * 2,
        "this_week": (monday, monday + timedelta(days=5)),
        "next_week": (monday + timedelta(days=7), monday + timedelta(days=12)),
        "last_week": (monday - timedelta(days=7), monday - timedelta(days=2)),
        "this_month": (first_of_month, next_month - timedelta(days=1)),
        "next_month": (next_month, month_after - timedelta(days=1)),
        "last_month": (last_month, first_of_month - timedelta(days=1)),
        "coming": (today, today + timedelta(days=365)),
        "past": (today - timedelta(days=365), today),
    }  # fmt: skip
    return spans.get(name)


def listings(
    s: Snapshot, start: str | None, end: str | None, named: str | None = None
) -> dict[str, object]:
    """Cases listed and hearings held in a period (`named`, preferred) or between dates."""
    span = period((named or "").strip().lower(), s.today)
    first = span[0] if span else _day(start) or s.today
    last = span[1] if span else _day(end) or first
    if last < first:
        first, last = last, first
    if (last - first).days > 366:
        last = first + timedelta(days=366)
    coming = sorted(
        (c for c in s.cases if c.next_date and first <= c.next_date <= last),
        key=lambda c: c.next_date or first,
    )
    past = [
        {"case": s.ref_of[c.id], "title": c.title, "date": full_date(h.hearing_date),
         "outcome": h.outcome.value}
        for c in s.cases for h in c.history if first <= h.hearing_date <= last
    ]  # fmt: skip
    return {
        "from": full_date(first),
        "to": full_date(last),
        "listed": [_brief(s, c) for c in coming[:MAX_ROWS]],
        "listed_count": len(coming),
        "hearings_held": past[:MAX_ROWS],
        "hearings_held_count": len(past),
    }


_OWNERS = {o.value for o in TaskOwner}


def tasks(
    s: Snapshot, owner: str | None, ref: str | None, text: str | None = None
) -> dict[str, object]:
    """Open tasks, by who must do them, one case, or the names in `text` (a name given as the
    owner counts as a name)."""
    if owner and owner not in _OWNERS:
        owner, text = None, " ".join(x for x in (text, owner) if x)
    picked = s.case(ref)
    want = {picked.id} if picked else None
    if want is None and text:
        want = {s.refs[str(r["ref"])].id for r in find_cases(s, text)}
    rows = [
        t
        for t in s.tasks
        if t.status is TaskStatus.open
        and (not owner or t.owner.value == owner)
        and (want is None or t.case_id in want)
    ]
    return {
        "count": len(rows),
        "tasks": [
            {
                "task": t.description,
                "owner": t.owner.value.replace("_", " "),
                "case": t.case_title,
                "due_before": full_date(t.due_before) if t.due_before else None,
            }
            for t in rows[:MAX_ROWS]
        ],
    }


def money(s: Snapshot) -> dict[str, object]:
    per: dict[str, list[CaseDetail]] = {}
    for c in s.cases:
        per.setdefault(_client(c), []).append(c)
    rows = [
        (name, sum(c.billed_paise for c in cs), sum(c.paid_paise for c in cs),
         sum(max(c.balance_paise, 0) for c in cs), cs)
        for name, cs in per.items()
    ]  # fmt: skip
    rows = [r for r in rows if r[1] or r[2]]
    return {
        "by_client_most_owed_first": [
            {
                "client": n,
                "billed": rupees(b),
                "paid": rupees(p),
                "owes": rupees(o),
                "cases": [s.ref_of[c.id] for c in cs],
            }
            for n, b, p, o, cs in sorted(rows, key=lambda r: -r[3])[:MAX_ROWS]
        ],
        "most_paid_first": [
            {"client": n, "paid": rupees(p)}
            for n, _, p, _, _ in sorted(rows, key=lambda r: -r[2])
            if p
        ][:MAX_ROWS],
        "total_billed": rupees(sum(r[1] for r in rows)),
        "total_received": rupees(sum(r[2] for r in rows)),
        "total_owed": rupees(sum(r[3] for r in rows)),
    }


def rankings(s: Snapshot) -> dict[str, object]:
    by_case = sorted(s.cases, key=lambda c: -len(c.history))
    per_client: dict[str, list[CaseDetail]] = {}
    for c in s.cases:
        per_client.setdefault(_client(c), []).append(c)
    clients = sorted(per_client.items(), key=lambda kv: -sum(len(c.history) for c in kv[1]))
    return {
        "cases_most_hearings_first": [
            {"case": s.ref_of[c.id], "title": c.title, "hearings": len(c.history)}
            for c in by_case[:MAX_ROWS]
        ],
        "clients_most_hearings_first": [
            {"client": n, "hearings": sum(len(c.history) for c in cs), "cases": len(cs)}
            for n, cs in clients[:MAX_ROWS]
        ],
        "clients_most_cases_first": [
            {"client": n, "cases": len(cs)}
            for n, cs in sorted(per_client.items(), key=lambda kv: -len(kv[1]))[:MAX_ROWS]
        ],
    }


def clients(s: Snapshot) -> dict[str, object]:
    per: dict[str, list[str]] = {}
    for c in s.cases:
        per.setdefault(_client(c), []).append(c.title)
    return {
        "count": len(per),
        "clients": [{"client": n, "cases": t} for n, t in list(per.items())[:MAX_ROWS]],
    }


ToolName = Literal["find_cases", "case_detail", "listings", "tasks", "money", "rankings", "clients"]


class Call(BaseModel):
    tool: ToolName
    text: str | None = Field(description="find_cases: names or words to look for.")
    case_ref: str | None = Field(description="case_detail, tasks: a ref like c3.")
    period: str | None = Field(description="listings: one of the named periods.")
    from_date: str | None = Field(description="listings, only when no period fits: YYYY-MM-DD.")
    to_date: str | None = Field(description="listings, only when no period fits: YYYY-MM-DD.")
    owner: str | None = Field(description="tasks: lawyer, client or opposite_party.")


class Step(BaseModel):
    action: Literal["call", "answer", "cannot"]
    calls: list[Call]
    answer: str | None
    case_refs: list[str] = Field(description="The cases the answer is about, as refs.")


def run_tool(s: Snapshot, call: Call) -> object:
    tools: dict[str, Callable[[], object]] = {
        "find_cases": lambda: find_cases(s, call.text),
        "case_detail": lambda: case_detail(s, call.case_ref),
        "listings": lambda: listings(s, call.from_date, call.to_date, call.period),
        "tasks": lambda: tasks(s, call.owner, call.case_ref, call.text),
        "money": lambda: money(s),
        "rankings": lambda: rankings(s),
        "clients": lambda: clients(s),
    }
    return tools[call.tool]()


SYSTEM = """You answer one Indian district-court lawyer's question from their own diary, as
their clerk. You are not a lawyer: never give advice, predictions or strategy.

Each turn, reply with JSON:
- action "call" with up to 3 calls to look things up, or
- action "answer" with the answer, or
- action "cannot" if the diary can't answer it.

Tools (read-only, this lawyer's diary only):
- find_cases(text): cases whose parties, client or number match the words, with their open
  tasks.
- case_detail(case_ref): one case: dates, hearings held, outcome, money, open tasks.
- listings(period): cases listed and hearings held in a period: today, tomorrow, yesterday,
  this_week, next_week, last_week, this_month, next_month, last_month, coming (from today
  on), past. Only when none fits, from_date and to_date (YYYY-MM-DD) instead.
- tasks(owner?, case_ref?, text?): open tasks; owner is lawyer, client or opposite_party;
  text narrows to the cases of the names in it.
- money(): billed, paid and owed per client, most owed first, and the totals.
- rankings(): cases and clients by number of hearings, clients by number of cases.
- clients(): every client and their cases.

The overview below has only counts, totals and the top clients: use it when it answers.
For anything about a particular case, client, task, hearing or date, look it up first and
answer only from what the look-up returned. Never answer from memory or general knowledge.

The answer:
- One or two short sentences, under 45 words, spoken aloud. Always in English, whatever
  language the question is in.
- Copy names, amounts (₹ with commas) and dates exactly as the tools give them; never
  compute, add or convert a number yourself. If a number you need isn't there, look it up.
- Say only what the tools returned. Nothing found: say so.
- A task belongs to its owner: "lawyer" is you, "client" is the client, "opposite party" is
  the other side. Never say "you" for a task the client or the other side must do.
- Never say a ref like c3 out loud: say the case title.
- case_refs: the refs of the cases the answer is about, if any.
"""
LAST = "\nThis is your last turn: answer now from what you have, or action cannot."
NEXT_IS_LAST = "\nYour next turn must answer: look up everything you still need now."


def _prompt(question: str, s: Snapshot, looked: list[str]) -> str:
    lines = [
        f"Today is {full_date(s.today)} ({s.today.isoformat()}).",
        f"Question: {question}",
        "Overview: " + json.dumps(overview(s), ensure_ascii=False),
    ]
    if looked:
        lines += ["Looked up so far:", *looked]
    return "\n".join(lines)


# --- The check: nothing in the answer that the diary didn't give ----------------------

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_NUMBER_WORDS = {
    w: str(i)
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "  # noqa: SIM905
        "fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
}
_DAYS = list(calendar.day_name)
_MONTHS = list(calendar.month_name)[1:]
_DATE = re.compile(
    rf"\b({'|'.join(_DAYS)}),?\s+(\d{{1,2}})(?:st|nd|rd|th)?\s+({'|'.join(_MONTHS)})(?:,?\s+(\d{{4}}))?"
)
_COMMON = set(
    """a about above across after again all also altogether am among an and any are as at be
    because been before being between both but by can cannot can't could couldn't currently
    did didn't do does doesn't done each either every far few for from get gets given got had
    has have having he her here hers him his how however i if in into is isn't it its just
    least less like many may me more most much must my need needs no none nor not nothing now
    of on once one only or other others our out over own please same she should so some such
    than that the their them then there these they this those though through till to too
    under until up upon very was wasn't we were what when where whether which while who whom
    whose why will with within without would yes yet you your yours
    appear appears appearing bring brings brought collect collected come comes coming due
    find found fixed follow following give given held hold kept keep list listed listing look
    looked make made mention mentioned next note noted open owe owed owes paid pay pays pending
    posted put record recorded received remain remaining says scheduled set show shows shown
    sorry take taken total totals upcoming
    advance amount balance billed case cases client clients count court date dates day days
    diary fee fees hall hearing hearings item lawyer matter matters money month months number
    opposite party payment payments record records rs inr task tasks time times today tomorrow
    week weeks year years yesterday""".split()  # noqa: SIM905
)
_COMMON |= {d.lower() for d in _DAYS} | {m.lower() for m in _MONTHS}
_COMMON |= set(_NUMBER_WORDS)
_COMMON_STEMS: set[str] = set()  # filled once `_stem` is defined, below
_ADVICE = re.compile(
    r"\b(?:i\s+(?:would\s+)?(?:advise|recommend|suggest)|you\s+should\s+(?:argue|plead|file|"
    r"claim|settle)|likely\s+to\s+(?:win|lose|succeed|fail)|chances?\s+of|strategy)\b",
    re.IGNORECASE,
)


def _numbers(text: str) -> set[str]:
    found = {n.replace(",", "").removesuffix(".00") for n in _NUMBER.findall(text)}
    found |= {_NUMBER_WORDS[w] for w in re.findall(r"[a-z]+", text.lower()) if w in _NUMBER_WORDS}
    return found


def unsupported(answer: str, evidence: str, today: date) -> str | None:
    """Why the answer can't be shown, or None when every fact in it is in the evidence."""
    if _ADVICE.search(answer):
        return "advice"
    known_numbers = _numbers(evidence) | {"0", "1"}
    if extra := _numbers(answer) - known_numbers:
        return f"{len(extra)} number(s) not in the diary"
    for day_name, day, month, year in _DATE.findall(answer):
        try:
            when = date(int(year) if year else today.year, _MONTHS.index(month) + 1, int(day))
        except ValueError:
            return "an impossible date"
        if _DAYS[when.weekday()] != day_name and not (
            not year and _DAYS[when.replace(year=today.year + 1).weekday()] == day_name
        ):
            return "a weekday that doesn't fit its date"
    known = {_stem(w) for w in re.findall(r"[a-z]+", evidence.lower())} | _COMMON_STEMS
    for word in re.findall(r"[A-Za-z]+(?:'[a-z]+)?", answer):
        if _stem(word) not in known:
            # Every word is the diary's, the question's or plain phrasing: no invented
            # task, outcome, name or detail gets through in the answer's own words.
            return "a word not in the diary" if word.islower() else "a name not in the diary"
    return None


def _stem(word: str) -> str:
    """Enough to match "hearing"/"hearings", "client's"/"client", "listed"/"list"."""
    w = word.lower().removesuffix("'s").removesuffix("'t")
    for end in ("ings", "ing", "ies", "es", "ed", "s"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            return w[: -len(end)]
    return w


# --- The loop -------------------------------------------------------------------------


async def load(session: AsyncSession, workspace_id: UUID, today: date) -> Snapshot | None:
    workspace = await queries.get_workspace(session, workspace_id)
    if workspace is None:
        return None
    diary = await queries.get_diary(session, workspace)
    return Snapshot(today=today, cases=diary.cases, tasks=diary.tasks)


async def run(
    question: str,
    snapshot: Snapshot,
    llm: LlmProvider,
    *,
    timeout_s: float,
    strict_schema: Callable[[type[BaseModel]], dict[str, object]],
) -> Answer | None:
    """The agent's answer, or None when it couldn't give one we can stand behind. A provider
    failure or the time running out raises `ProviderError` (the template answer stands)."""
    try:
        async with asyncio.timeout(timeout_s):
            return await _loop(question, snapshot, llm, strict_schema(Step))
    except TimeoutError as e:
        raise ProviderError("the diary agent took too long") from e


async def _ask(llm: LlmProvider, system: str, user: str, schema: dict[str, object]) -> str:
    """One step. Groq sometimes rejects the model's own JSON (HTTP 400): asked once more."""
    for attempt in (1, 2):
        try:
            return await llm.complete_json(
                system=system, user=user, schema=schema, name="diary_agent", strict=True
            )
        except ProviderError as e:
            if attempt == 2 or "HTTP 400" not in str(e):
                raise
    raise AssertionError("unreachable")


async def _loop(
    question: str, s: Snapshot, llm: LlmProvider, schema: dict[str, object]
) -> Answer | None:
    looked: list[str] = []
    for step in range(MAX_STEPS):
        last = step == MAX_STEPS - 1
        system = SYSTEM + (LAST if last else NEXT_IS_LAST if step == MAX_STEPS - 2 else "")
        raw = await _ask(llm, system, _prompt(question, s, looked), schema)
        try:
            got = Step.model_validate_json(raw)
        except ValidationError as e:
            raise ProviderError(f"{llm.name} returned JSON that doesn't fit the agent") from e
        if got.action == "call" and got.calls and not last:
            for call in got.calls[:MAX_CALLS_PER_STEP]:
                result = json.dumps(run_tool(s, call), ensure_ascii=False)
                args = call.model_dump(exclude_none=True, exclude={"tool"})
                looked.append(f"{call.tool}({json.dumps(args)}) -> {result}")
            continue
        if got.action != "answer" or not got.answer or not got.answer.strip():
            log.info("diary_agent_done", steps=step + 1, answered=False)
            return None
        # A ref said out loud ("c3") becomes the case's title: our words, from the diary.
        text = re.sub(
            r"\bc(\d+)\b",
            lambda m: c.title if (c := s.case(m.group())) else m.group(),
            " ".join(got.answer.split()),
        )
        evidence = _prompt(question, s, looked)
        if why := unsupported(text, evidence, s.today):
            log.warning("diary_agent_answer_dropped", steps=step + 1, reason=why)
            return None
        items = [
            AnswerItem(title=c.title, case_id=c.id, on_date=c.next_date)
            for ref in dict.fromkeys(got.case_refs)
            if (c := s.case(ref)) is not None
        ][:MAX_ROWS]
        log.info("diary_agent_done", steps=step + 1, answered=True, lookups=len(looked))
        return Answer(answer_text=text, items=items, speech_lang=Language.en)
    return None


_COMMON_STEMS.update(_stem(w) for w in _COMMON)
