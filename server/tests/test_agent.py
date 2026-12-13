"""The question agent (D61): tools over a fixed fictional diary, the fact check, the loop,
and when it runs at all."""

import json
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from lawtion.domain.schemas import (
    Answer,
    CaseDetail,
    Extracted,
    FieldStatus,
    HearingEntryOut,
    Outcome,
    QueryType,
    QuestionPlan,
    TaskOut,
    TaskOwner,
    UnderstandResult,
)
from lawtion.providers.base import ProviderError, RateLimitedError
from lawtion.understand import agent
from lawtion.understand.answer import rupees
from lawtion.understand.llm import strict_schema
from lawtion.understand.normalise import analysis_view

TODAY = date(2026, 12, 13)  # a Sunday


def _case(title: str, client: str, *, hearings: int = 0, billed: int = 0, paid: int = 0,
          next_date: date | None = None) -> CaseDetail:  # fmt: skip
    cid = uuid4()
    history = [
        HearingEntryOut(
            id=uuid4(),
            case_id=cid,
            hearing_date=date(2026, 11, 1 + i),
            outcome=Outcome.adjourned,
            confirmed_at=datetime(2026, 11, 1 + i, tzinfo=UTC),
        )
        for i in range(hearings)
    ]
    left, right = title.split(" vs ")
    return CaseDetail(
        id=cid,
        case_number=None,
        title=title,
        petitioner=left,
        respondent=right,
        client_name=client,
        client_phone="+919800000001",
        next_date=next_date,
        history=history,
        billed_paise=billed,
        paid_paise=paid,
        balance_paise=billed - paid,
    )


def diary() -> agent.Snapshot:
    cases = [
        _case(
            "Ramesh vs Suresh",
            "Ramesh Kumar",
            hearings=4,
            billed=600_000,
            paid=200_000,
            next_date=date(2026, 12, 14),
        ),
        _case("Ramesh vs Saravanan", "Ramesh Kumar", hearings=1, billed=150_000, paid=150_000),
        _case(
            "Lakshmi vs Karthik",
            "Lakshmi Narayanan",
            hearings=2,
            billed=1_000_000,
            paid=500_000,
            next_date=date(2026, 12, 15),
        ),
        _case("Farida vs Salim", "Farida Begum"),
    ]
    task = TaskOut(
        id=uuid4(),
        case_id=cases[0].id,
        owner=TaskOwner.client,
        description="Bring the original sale deed",
        case_title=cases[0].title,
    )
    return agent.Snapshot(today=TODAY, cases=cases, tasks=[task])


# --- Tools: our code counts and adds -------------------------------------------------


def test_the_overview_counts_clients_not_cases() -> None:
    o = agent.overview(diary())
    assert o["cases"] == 4
    assert o["clients"] == 3
    assert o["hearings_recorded"] == 7
    assert o["received"] == rupees(850_000)
    assert o["owed_to_you"] == rupees(900_000)


def test_money_ranks_clients() -> None:
    m = agent.money(diary())
    owed = m["by_client_most_owed_first"]
    assert isinstance(owed, list)
    assert [r["client"] for r in owed] == ["Lakshmi Narayanan", "Ramesh Kumar"]
    assert owed[1]["paid"] == "₹3,500"  # both of Ramesh's cases together
    paid = m["most_paid_first"]
    assert isinstance(paid, list)
    assert paid[0] == {"client": "Lakshmi Narayanan", "paid": "₹5,000"}


def test_rankings_by_hearings() -> None:
    r = agent.rankings(diary())
    first = r["clients_most_hearings_first"]
    assert isinstance(first, list)
    assert first[0] == {"client": "Ramesh Kumar", "hearings": 5, "cases": 2}


def test_find_cases_forgives_a_typo_and_never_hands_over_a_phone() -> None:
    s = diary()
    found = agent.find_cases(s, "Lakshmy")
    assert [f["title"] for f in found] == ["Lakshmi vs Karthik"]
    detail = agent.case_detail(s, str(found[0]["ref"]))
    assert "+91" not in json.dumps(detail)
    assert agent.case_detail(s, "c99") == {"error": "no such case ref; use find_cases first"}


def test_listings_between_two_dates() -> None:
    got = agent.listings(diary(), "2026-12-14", "2026-12-20")
    assert got["listed_count"] == 2
    assert agent.listings(diary(), "not a date", None)["from"] == "Sunday 13 December 2026"


def test_tasks_by_owner() -> None:
    assert agent.tasks(diary(), "client", None)["count"] == 1
    assert agent.tasks(diary(), "lawyer", None)["count"] == 0


# --- The fact check ------------------------------------------------------------------

EVIDENCE = 'Today is Sunday 13 December 2026. {"client": "Lakshmi Narayanan", "paid": "₹5,000"}'


@pytest.mark.parametrize(
    "answer",
    [
        "Lakshmi Narayanan paid you the most: ₹5,000.",
        "You have three clients.",  # "three" must be in the evidence
        "Lakshmi Narayanan paid ₹6,000.",
        "Rajesh paid you the most.",
        "Ramesh is next on Tuesday 14 December 2026.",
        "I would advise you to settle with Lakshmi Narayanan.",
    ],
)
def test_the_fact_check(answer: str) -> None:
    evidence = EVIDENCE + " Ramesh vs Suresh: Monday 14 December 2026"
    ok = answer.startswith("Lakshmi Narayanan paid you the most")
    assert (agent.unsupported(answer, evidence, TODAY) is None) == ok, answer


def test_a_count_in_words_passes_when_the_diary_gave_it() -> None:
    assert agent.unsupported("You have 3 clients.", '{"clients": 3}', TODAY) is None
    assert agent.unsupported("You have three clients.", '{"clients": 3}', TODAY) is None


# --- The loop ------------------------------------------------------------------------


class Scripted:
    name = "fake"
    model = "fake-1"

    def __init__(self, *replies: dict[str, Any] | Exception) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    async def complete_json(self, *, system: str, user: str, **_: object) -> str:
        self.prompts.append(user)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return json.dumps(reply)


def step(action: str = "answer", answer: str | None = None, refs: list[str] | None = None,
         calls: list[dict[str, Any]] | None = None) -> dict[str, Any]:  # fmt: skip
    blank = {"text": None, "case_ref": None, "period": None, "from_date": None, "to_date": None,
             "owner": None}  # fmt: skip
    return {
        "action": action,
        "calls": [blank | c for c in calls or []],
        "answer": answer,
        "case_refs": refs or [],
    }


async def ask(llm: Scripted, question: str = "Who paid me the most?") -> Answer | None:
    return await agent.run(question, diary(), llm, timeout_s=2, strict_schema=strict_schema)


async def test_it_looks_up_then_answers_from_what_it_found() -> None:
    llm = Scripted(
        step("call", calls=[{"tool": "money"}]),
        step(answer="Lakshmi Narayanan has paid you the most, ₹5,000.", refs=["c3"]),
    )
    got = await ask(llm)
    assert got is not None
    assert got.answer_text == "Lakshmi Narayanan has paid you the most, ₹5,000."
    assert [i.title for i in got.items] == ["Lakshmi vs Karthik"]
    assert "money({}) ->" in llm.prompts[1]


async def test_an_answer_from_the_overview_needs_one_call() -> None:
    llm = Scripted(step(answer="You have 3 clients and 4 cases."))
    got = await ask(llm, "How many clients do I have?")
    assert got is not None
    assert got.answer_text == "You have 3 clients and 4 cases."
    assert len(llm.prompts) == 1


async def test_an_invented_number_is_dropped() -> None:
    llm = Scripted(step(answer="You have 11 clients."))
    assert await ask(llm, "How many clients do I have?") is None


async def test_it_stops_after_three_steps() -> None:
    llm = Scripted(*[step("call", calls=[{"tool": "clients"}])] * 3)
    assert await ask(llm) is None
    assert len(llm.prompts) == agent.MAX_STEPS


async def test_it_may_say_it_cannot() -> None:
    assert await ask(Scripted(step("cannot"))) is None


async def test_bad_json_or_a_rate_limit_is_a_provider_error() -> None:
    with pytest.raises(ProviderError):
        await ask(Scripted(RateLimitedError("groq rate-limited")))

    class Junk(Scripted):
        async def complete_json(self, **_: object) -> str:
            return "{not json"

    with pytest.raises(ProviderError):
        await ask(Junk())


async def test_it_gives_up_when_time_runs_out() -> None:
    import asyncio

    class Slow(Scripted):
        async def complete_json(self, **_: object) -> str:
            await asyncio.sleep(1)
            return "{}"

    with pytest.raises(ProviderError, match="too long"):
        await agent.run("Who?", diary(), Slow(), timeout_s=0.05, strict_schema=strict_schema)


def test_the_step_schema_is_strict() -> None:
    schema = strict_schema(agent.Step)
    assert schema["additionalProperties"] is False


# --- When it runs ---------------------------------------------------------------------


def plan(kind: QueryType, said_day: bool = True) -> QuestionPlan:
    p = QuestionPlan(query_type=kind)
    if kind is QueryType.day_schedule:
        p.day = Extracted(
            value=TODAY,
            status=FieldStatus.ok if said_day else FieldStatus.inferred,
            evidence="tomorrow" if said_day else None,
        )
    return p


SOME = Answer(answer_text="Ramesh vs Suresh is next on Monday 14 December 2026.")


@pytest.mark.parametrize(
    ("text", "kind", "answered", "runs"),
    [
        ("How many clients do I have?", QueryType.day_schedule, SOME, True),
        ("Who paid me the most?", QueryType.earnings, SOME, True),
        ("Kitne cases hain mere paas?", QueryType.day_schedule, SOME, True),
        ("Ennoda ellam case evlo?", QueryType.day_schedule, SOME, True),
        ("What is pending in the Lakshmi case?", QueryType.case_status, SOME, True),
        ("Something odd", QueryType.unknown, None, True),
        ("Should I settle the Ramesh case?", QueryType.advice, None, False),
    ],
)
def test_when_the_agent_runs(
    text: str, kind: QueryType, answered: Answer | None, runs: bool
) -> None:
    assert agent.needed(analysis_view(text), plan(kind), answered) is runs


def test_a_sure_built_question_stays_template_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent, "_model_sure", lambda _v: True)
    view = analysis_view("What is the next date for Ramesh and Suresh?")
    assert not agent.needed(view, plan(QueryType.next_date), SOME)


def test_nothing_found_on_no_day_said_asks_the_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent, "_model_sure", lambda _v: True)
    view = analysis_view("Do I have Murugan's file?")
    empty = Answer(answer_text="Nothing is listed on Sunday 13 December 2026.")
    assert agent.needed(view, plan(QueryType.day_schedule, said_day=False), empty)
    assert not agent.needed(view, plan(QueryType.day_schedule, said_day=True), empty)


# --- Through the API, on the demo diary ----------------------------------------------


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Scripted:
    llm = Scripted()
    monkeypatch.setattr("lawtion.api.understand.get_live_llm", lambda _s: llm)
    return llm


def understood(client: TestClient, transcript: str) -> UnderstandResult:
    assert client.post("/api/session/demo").status_code == 200
    assert client.patch("/api/workspace", json={"ai_consent": True}).status_code == 200
    res = client.post(
        "/api/understand", json={"transcript": transcript, "today": TODAY.isoformat()}
    )
    assert res.status_code == 200, res.text
    return UnderstandResult.model_validate(res.json())


def test_api_how_many_clients(client: TestClient, fake: Scripted) -> None:
    fake.replies.extend([step(answer="You have 5 clients and 6 cases.")])
    got = understood(client, "How many clients do I have?")
    assert got.answer is not None
    assert got.answer.answer_text == "You have 5 clients and 6 cases."
    assert '"clients": 5' in fake.prompts[0]


def test_api_rate_limit_keeps_the_template(client: TestClient, fake: Scripted) -> None:
    fake.replies.extend([RateLimitedError("groq rate-limited")] * 2)
    got = understood(client, "How many clients do I have?")
    assert got.answer is not None
    assert got.answer.answer_text


def test_api_a_sure_next_date_question_makes_no_call(
    client: TestClient, fake: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent, "_model_sure", lambda _v: True)
    got = understood(client, "What is the next date for Ramesh and Suresh?")
    assert got.answer is not None
    assert "Ramesh vs Suresh" in got.answer.answer_text
    assert fake.prompts == []


# --- Periods: our code turns words into dates -----------------------------------------


def test_this_week_on_a_sunday_is_the_coming_court_week() -> None:
    assert agent.period("this_week", TODAY) == (date(2026, 12, 14), date(2026, 12, 19))
    assert agent.period("tomorrow", TODAY) == (date(2026, 12, 14), date(2026, 12, 14))
    wednesday = date(2026, 12, 16)
    assert agent.period("this_week", wednesday) == (date(2026, 12, 14), date(2026, 12, 19))
    assert agent.period("last_week", wednesday) == (date(2026, 12, 7), date(2026, 12, 12))
    assert agent.period("next_month", wednesday) == (date(2027, 1, 1), date(2027, 1, 31))
    assert agent.period("someday", wednesday) is None


def test_listings_take_a_period_over_dates() -> None:
    got = agent.listings(diary(), "2026-12-01", "2026-12-05", "this_week")
    assert got["from"] == "Monday 14 December 2026"
    assert got["listed_count"] == 2


async def test_groq_rejecting_its_own_json_is_asked_once_more() -> None:
    llm = Scripted(
        ProviderError("groq chat call failed: HTTP 400"), step(answer="You have 3 clients.")
    )
    got = await ask(llm, "How many clients do I have?")
    assert got is not None
    assert got.answer_text == "You have 3 clients."


def test_task_owners_read_as_words() -> None:
    got = agent.tasks(diary(), None, None, "Ramesh")
    assert got["count"] == 1
    assert agent.tasks(diary(), "Ramesh", None)["count"] == 1  # a name given as the owner
    rows = got["tasks"]
    assert isinstance(rows, list)
    assert rows[0]["owner"] == "client"


def test_a_week_or_a_month_goes_to_the_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent, "_model_sure", lambda _v: True)
    some = Answer(answer_text="Nothing is listed on Sunday 20 December 2026.")
    for text in ("Show me everything listed next week", "Is mahine kitni hearings hain?"):
        assert agent.needed(analysis_view(text), plan(QueryType.day_schedule), some), text


# --- The tasks template: who must do what, never guessed -------------------------------


def test_api_tasks_say_who_must_do_each(client: TestClient, fake: Scripted) -> None:
    got = understood(client, "What does Lakshmi have to bring?")
    assert got.answer is not None
    assert got.answer.answer_text == "1 open task. Lakshmi vs Karthik: the client: Bring ID proof."
    every = understood(client, "What tasks do I have to do?")
    assert every.answer is not None
    assert "you: Prepare proof affidavit" in every.answer.answer_text
    assert "the client: Bring rent receipts" in every.answer.answer_text
    assert fake.prompts == []  # built and sure: no AI call
