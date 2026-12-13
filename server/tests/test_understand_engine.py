"""The engine behind the one mic: parsers, router, cache, grounding, the API and the socket.
All providers are fakes; every name and number is made up."""

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
import yaml
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine

from lawtion.config import Settings
from lawtion.domain.schemas import (
    CaseEditField,
    CaseSummary,
    CaseType,
    ExtractRequest,
    FieldStatus,
    InputLanguage,
    Intent,
    Language,
    PaymentMethod,
    QueryType,
    UnderstandRequest,
    UnderstandResult,
    UnderstandSource,
)
from lawtion.extraction.pipeline import AI_UNAVAILABLE, extract
from lawtion.providers.base import ProviderError, RateLimitedError
from lawtion.understand import answer, context, engine, llm
from lawtion.understand.context import ContextCache
from lawtion.understand.extract import question
from lawtion.understand.match import match_workspace
from lawtion.understand.normalise import (
    analysis_view,
    find_amounts,
    find_phones,
    parse_amount,
)
from lawtion.understand.route import LABELS, PAYMENT_ALSO, Thresholds, route

TODAY = date(2026, 12, 10)  # a Thursday
FIXTURES = sorted((Path(__file__).parents[2] / "fixtures" / "eval").glob("*.yaml"))


class FakeLlm:
    name = "fake"
    model = "fake-1"

    def __init__(self, *replies: str | Exception) -> None:
        self.replies = list(replies) or ["{}"]
        self.schemas: list[dict[str, object]] = []

    async def complete_json(
        self, *, system: str, user: str, schema: dict[str, object], **_: object
    ) -> str:
        self.schemas.append(schema)
        reply = self.replies[0] if len(self.replies) == 1 else self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture(autouse=True)
def _no_real_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("lawtion.api.understand.get_live_llm", lambda _s: None)
    monkeypatch.setattr("lawtion.api.drafts.get_llm", lambda _s: None)


def use_llm(monkeypatch: pytest.MonkeyPatch, fake: FakeLlm) -> FakeLlm:
    monkeypatch.setattr("lawtion.api.understand.get_live_llm", lambda _s: fake)
    return fake


def demo(client: TestClient) -> TestClient:
    assert client.post("/api/session/demo").status_code == 200
    return client


def understood(client: TestClient, transcript: str, **extra: Any) -> UnderstandResult:
    body = {"transcript": transcript, "today": TODAY.isoformat(), **extra}
    res = client.post("/api/understand", json=body)
    assert res.status_code == 200, res.text
    return UnderstandResult.model_validate(res.json())


# --- The hearing path is the same as /api/drafts/extract --------------------------------


def _fixture(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


async def _both(path: Path, fake: FakeLlm | None) -> None:
    case = _fixture(path)
    language = case.get("input_language", "en")
    expected = await extract(
        ExtractRequest(
            transcript=case["transcript"], input_language=Language(language), today=case["today"]
        ),
        llm=fake,
        ai_consent=fake is not None,
    )
    result = await engine.understand(
        UnderstandRequest(
            transcript=case["transcript"],
            input_language=InputLanguage(language),
            today=case["today"],
        ),
        engine.Env(llm=fake, ai_consent=fake is not None),
    )
    assert result.intent is Intent.hearing_update
    assert result.hearing == expected


def test_the_eval_set_is_there() -> None:
    assert len(FIXTURES) >= 25


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
async def test_hearing_draft_matches_extract_without_ai(path: Path) -> None:
    await _both(path, None)


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
async def test_hearing_draft_matches_extract_with_ai(path: Path) -> None:
    await _both(path, FakeLlm('{"outcome": "heard", "outcome_evidence": "heard"}'))


def test_api_hearing_matches_extract_with_case_matching(client: TestClient) -> None:
    demo(client)
    for path in FIXTURES:
        case = _fixture(path)
        body = {
            "transcript": case["transcript"],
            "input_language": case.get("input_language", "en"),
            "today": str(case["today"]),
        }
        extracted = client.post("/api/drafts/extract", json=body).json()
        result = client.post("/api/understand", json=body).json()
        assert result["hearing"] == extracted, path.stem


# --- Parsers ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "rupees"),
    [
        ("Murugan paid 2,000 by UPI", [2000]),
        ("fee is one and a half lakh rupees", [150000]),
        ("half a lakh", [50000]),
        ("two thousand and fifty", [2050]),
        ("advance Rs 5000", [5000]),
        ("₹1,50,000", [150000]),
        ("15k", [15000]),
        ("O.S. No. 412 of 2025 in hall 4 item 12", []),
        ("adjourned to 14th January 2027", []),
        ("call 9876543210", []),
    ],
)
def test_amounts(text: str, rupees: list[int]) -> None:
    assert [a.paise // 100 for a in find_amounts(analysis_view(text).latin)] == rupees


def test_an_amount_span_with_two_numbers_is_not_guessed() -> None:
    assert parse_amount("2000 or 3000") is None


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("98765 43210", ["+919876543210"]),
        ("double nine eight four zero nine five zero nine five", ["+919984095095"]),
        ("phone +91 98400 12345", ["+919840012345"]),
        ("12345 67890", [None]),  # said, but not a mobile number: never fixed up
        ("hall 4 item 12", []),
    ],
)
def test_phones(text: str, numbers: list[str | None]) -> None:
    assert [p.number for p in find_phones(text)] == numbers


def test_latin_view_points_back_to_the_original_words() -> None:
    view = analysis_view("um ராமு எதிர் சீனு")
    assert view.latin == "raamu etir siinu"
    assert view.original_span(0, 5) == "ராமு"
    assert view.said("ராமு")
    assert view.said("raamu")
    assert not view.said("ramesh")
    assert analysis_view("कल १४").latin == "kal 14"


# --- Router -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Murugan paid 2,000 by UPI", Intent.payment),
        ("What do I have tomorrow?", Intent.question),
        ("Who owes me money?", Intent.question),
        ("Did Murugan pay?", Intent.question),
        ("क्या कल कोई तारीख है", Intent.question),
        ("New client Kavitha, divorce case, advance 5,000", Intent.new_case),
        ("Did cross examination of PW1, posted to 3rd March", Intent.hearing_update),
        ("Tell client to bring the ration card, next date 12 January", Intent.hearing_update),
        ("Adjourned to 14th January, client paid 2000", Intent.hearing_update),
        ("Respondent directed to pay 5,000 maintenance", Intent.hearing_update),
        ("Client to bring 2,000 for the clerk", Intent.hearing_update),
        ("Murugan 2000", Intent.unclear),  # an amount with no money cue
        ("The client paid", Intent.unclear),  # a money cue with no amount
        ("New case. Matter adjourned to 3rd January", Intent.unclear),
    ],
)
def test_rule_routing(text: str, intent: Intent) -> None:
    assert route(analysis_view(text)).intent is intent


def test_a_payment_mentioned_with_a_hearing_is_flagged() -> None:
    assert route(analysis_view("Adjourned, client paid 2000")).flags
    assert not route(analysis_view("Client to bring 2,000 rupees for the clerk")).flags


class FakeModel:
    def __init__(self, **proba: float) -> None:
        self.proba = {label: proba.get(label, 0.0) for label in LABELS}

    def predict_proba(self, text: str) -> dict[str, float]:
        return self.proba


def test_a_trained_model_must_agree_and_clear_the_thresholds() -> None:
    view = analysis_view("Murugan paid 2,000")
    sure = route(view, model=FakeModel(payment=0.95), ai_available=True)
    assert (sure.intent, sure.source) == (Intent.payment, UnderstandSource.model)
    unsure = route(view, model=FakeModel(payment=0.7, other=0.3), ai_available=True)
    assert unsure.intent is Intent.unclear
    accepted = route(view, model=FakeModel(payment=0.7, other=0.3))
    assert accepted.intent is Intent.payment
    assert accepted.flags
    # Without a key, a sure model wins over one conflicting rule, and says so on the card.
    disagree = route(view, model=FakeModel(new_case=0.95))
    assert disagree.intent is Intent.new_case
    assert disagree.flags
    unsure_disagree = route(view, model=FakeModel(new_case=0.7, other=0.3))
    assert unsure_disagree.intent is Intent.unclear
    with_ai = route(view, model=FakeModel(new_case=0.95), ai_available=True)
    assert with_ai.intent is Intent.unclear
    strict = route(view, model=FakeModel(payment=0.7), thresholds=Thresholds(accept_p=0.9))
    assert strict.intent is Intent.unclear


# --- Questions --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["What should I argue tomorrow?", "Will we win the Ramesh case?", "Any strategy for bail?"],
)
def test_advice_is_refused(text: str) -> None:
    assert question.query_type(analysis_view(text)) is QueryType.advice


async def test_advice_never_reaches_the_ai() -> None:
    fake = FakeLlm()
    result = await engine.understand(
        UnderstandRequest(transcript="Will we win the case?", today=TODAY),
        engine.Env(llm=fake, ai_consent=True),
    )
    assert result.answer is not None
    assert result.answer.answer_text == answer.REFUSE_ADVICE
    assert fake.schemas == []


def test_tomorrow_is_the_next_court_day() -> None:
    friday = date(2026, 12, 11)
    day = question.plan(analysis_view("What do I have tomorrow?"), friday).day
    assert (day.value, day.status) == (date(2026, 12, 14), FieldStatus.inferred)


def test_tomorrow_at_the_weekend_is_monday() -> None:
    sunday, saturday = date(2026, 12, 13), date(2026, 12, 12)
    on_sunday = question.plan(analysis_view("What do I have tomorrow?"), sunday).day
    assert (on_sunday.value, on_sunday.status) == (date(2026, 12, 14), FieldStatus.ok)
    on_saturday = question.plan(analysis_view("What do I have tomorrow?"), saturday).day
    assert (on_saturday.value, on_saturday.status) == (date(2026, 12, 14), FieldStatus.inferred)


def test_answers_come_from_the_diary(client: TestClient) -> None:
    today = date.today()
    demo(client)
    listed = understood(client, "What do I have today?", today=today.isoformat())
    assert listed.answer is not None
    assert str(today.year) in listed.answer.answer_text

    case = client.get("/api/cases", params={"q": "412"}).json()[0]
    asked = understood(client, "When is the next date for Ramesh vs Suresh?")
    assert asked.answer is not None
    assert asked.answer.items[0].case_id == UUID(case["id"])

    owed = understood(client, "Who owes me money?")
    assert owed.answer is not None
    assert owed.answer.answer_text == answer.NO_OWED


def test_a_case_named_in_a_question_wins_over_the_one_on_screen(client: TestClient) -> None:
    demo(client)
    on_screen = client.get("/api/cases", params={"q": "412"}).json()[0]
    named = client.get("/api/cases", params={"q": "156"}).json()[0]
    context = {"case_id": on_screen["id"]}
    asked = understood(client, "When is the next date for Lakshmi vs Karthik?", context=context)
    assert asked.answer is not None
    assert asked.answer.items[0].case_id == UUID(named["id"])
    vague = understood(client, "When is the next date?", context=context)
    assert vague.answer is not None
    assert vague.answer.items[0].case_id == UUID(on_screen["id"])


def test_without_a_session_there_is_no_diary_to_answer_from(client: TestClient) -> None:
    result = understood(client, "What do I have today?")
    assert result.answer is not None
    assert result.answer.answer_text == answer.NO_DIARY


# --- The AI points, our code parses -----------------------------------------------------


def _payment(**spans: Any) -> str:
    return json.dumps(spans)


async def test_ai_spans_are_parsed_by_our_code() -> None:
    # The rules read the amount and the method here, but not the name (no "from", no "paid").
    fake = FakeLlm(
        _payment(amount_span="2,000", client_name_span="Murugan", method="upi",
                 method_evidence="UPI")
    )  # fmt: skip
    result = await engine.understand(
        UnderstandRequest(transcript="2,000 came by UPI, it was Murugan", today=TODAY),
        engine.Env(llm=fake, ai_consent=True),
    )
    assert result.payment is not None
    assert result.payment.amount_paise.value == 200_000
    assert result.payment.client_name.value == "Murugan"
    assert result.payment.method.value is PaymentMethod.upi


async def test_words_that_were_not_said_become_ambiguous_not_values() -> None:
    spans = {"amount_span": "5,000", "client_name_span": "Selvi"}
    fake = FakeLlm(json.dumps({"intent": "payment", "confidence": "high", "payment": spans}))
    result = await engine.understand(
        UnderstandRequest(transcript="Murugan paid by UPI", today=TODAY),
        engine.Env(llm=fake, ai_consent=True),
    )
    assert result.payment is not None
    amount = result.payment.amount_paise
    assert (amount.value, amount.status) == (None, FieldStatus.ambiguous)
    # The rules heard Murugan; the AI's "Selvi" was never said, so it changes nothing.
    assert result.payment.client_name.value == "Murugan"


async def test_no_consent_means_no_ai_call() -> None:
    fake = FakeLlm()
    result = await engine.understand(
        UnderstandRequest(transcript="Murugan 2000", today=TODAY),
        engine.Env(llm=fake, ai_consent=False),
    )
    assert fake.schemas == []
    assert result.intent is Intent.unclear
    assert not result.ai_pending
    assert [c.intent for c in result.choices] == [Intent.hearing_update, Intent.payment]


async def test_the_ai_decides_when_rules_cannot() -> None:
    fake = FakeLlm(
        json.dumps({"intent": "payment", "confidence": "high", "payment": {"amount_span": "2000"}})
    )
    result = await engine.understand(
        UnderstandRequest(transcript="Murugan 2000", today=TODAY),
        engine.Env(llm=fake, ai_consent=True),
    )
    assert (result.intent, result.source) == (Intent.payment, UnderstandSource.llm)
    assert result.payment is not None
    assert result.payment.amount_paise.value == 200_000
    assert len(fake.schemas) == 1


async def test_the_ai_cannot_overrule_conflicting_rules_with_a_third_intent() -> None:
    fake = FakeLlm('{"intent": "payment", "confidence": "high"}')
    result = await engine.understand(
        UnderstandRequest(transcript="New case. Matter adjourned to 3rd January", today=TODAY),
        engine.Env(llm=fake, ai_consent=True),
    )
    assert result.intent is Intent.unclear
    assert len(result.choices) == 2


async def test_an_ai_failure_keeps_the_rules_result() -> None:
    env = engine.Env(llm=FakeLlm(ProviderError("down")), ai_consent=True)
    # The rules read the amount but no name, so the AI is asked (and fails).
    req = UnderstandRequest(transcript="2,000 came by UPI, it was Murugan", today=TODAY)
    first = await engine.first_pass(req, env)
    assert first.result.ai_pending
    assert first.refine is not None
    refined = await first.refine()
    assert refined.intent is Intent.payment
    assert not refined.ai_pending
    assert AI_UNAVAILABLE in refined.flags
    assert engine.changed_fields(first.result, refined) == {"flags": refined.flags}


async def test_a_rate_limit_keeps_the_rules_result() -> None:
    env = engine.Env(llm=FakeLlm(RateLimitedError("groq rate-limited")), ai_consent=True)
    req = UnderstandRequest(transcript="2,000 came by UPI, it was Murugan", today=TODAY)
    first = await engine.first_pass(req, env)
    assert first.refine is not None
    refined = await first.refine()
    assert refined.intent is Intent.payment
    assert refined.payment is not None
    assert refined.payment.amount_paise.value == 200_000
    assert AI_UNAVAILABLE in refined.flags


def test_the_schema_is_strict() -> None:
    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if "properties" in node:
                assert node["required"] == list(node["properties"])
                assert node["additionalProperties"] is False
            assert "default" not in node
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(llm.strict_schema(llm.LlmUnderstanding))


# --- Cache ------------------------------------------------------------------------------


def _case(title: str, petitioner: str, respondent: str) -> CaseSummary:
    return CaseSummary(
        id=uuid4(),
        case_number="O.S. No. 1 of 2026",
        title=title,
        petitioner=petitioner,
        respondent=respondent,
        status="active",
    )


@pytest.fixture
def diary(monkeypatch: pytest.MonkeyPatch) -> list[CaseSummary]:
    """The rows the cache loads, in place of the database."""
    rows: list[CaseSummary] = []

    async def search(_session: object, _workspace: UUID, _q: str | None) -> list[CaseSummary]:
        return list(rows)

    monkeypatch.setattr(context.queries, "search_cases", search)
    return rows


async def test_cache_holds_until_the_ttl_or_a_write(diary: list[CaseSummary]) -> None:
    now = [0.0]
    cache = ContextCache(ttl_s=600, clock=lambda: now[0])
    workspace, session = uuid4(), object()
    assert (await cache.get(session, workspace))[1] is False  # pyright: ignore[reportArgumentType]
    diary.append(_case("Murugan vs Selvam", "Murugan", "Selvam"))
    stale, cached = await cache.get(session, workspace)  # pyright: ignore[reportArgumentType]
    assert cached
    assert stale.cases == ()
    cache.invalidate(workspace)
    assert len((await cache.get(session, workspace))[0].cases) == 1  # pyright: ignore[reportArgumentType]
    diary.clear()
    now[0] = 601
    assert (await cache.get(session, workspace))[0].cases == ()  # pyright: ignore[reportArgumentType]


async def test_a_case_saved_elsewhere_is_found_by_one_reload(diary: list[CaseSummary]) -> None:
    cache = ContextCache()
    workspace, session = uuid4(), object()
    await cache.get(session, workspace)  # pyright: ignore[reportArgumentType]
    diary.append(_case("Murugan vs Selvam", "Murugan", "Selvam"))  # no invalidate
    found = await match_workspace(
        "Murugan versus Selvam adjourned",
        session=session,  # pyright: ignore[reportArgumentType]
        workspace_id=workspace,
        contexts=cache,
    )
    assert found.case_id == diary[0].id


def test_a_new_case_is_matched_straight_after_it_is_saved(client: TestClient) -> None:
    demo(client)
    said = "Velu versus Ponni adjourned to 14th January"
    assert understood(client, said).hearing.case_match.case_id is None  # pyright: ignore[reportOptionalMemberAccess]
    created = client.post(
        "/api/cases",
        json={"case_number": "O.S. No. 9 of 2026", "petitioner": "Velu", "respondent": "Ponni"},
    )
    assert created.status_code == 201, created.text
    assert str(understood(client, said).hearing.case_match.case_id) == created.json()["id"]  # pyright: ignore[reportOptionalMemberAccess]


# --- Nothing is written -----------------------------------------------------------------


def test_understand_only_reads(client: TestClient, test_engine: AsyncEngine) -> None:
    demo(client)
    statements: list[str] = []

    def record(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement.lstrip().split()[0].upper())

    event.listen(test_engine.sync_engine, "before_cursor_execute", record)
    try:
        for said in (
            "Ramesh versus Suresh adjourned to 14th January",
            "Murugan paid 2,000 by UPI",
            "New client Kavitha, divorce case",
            "What do I have tomorrow?",
            "When is the next date for Ramesh vs Suresh?",
            "Selvi case",
        ):
            understood(client, said)
    finally:
        event.remove(test_engine.sync_engine, "before_cursor_execute", record)
    assert statements
    assert set(statements) == {"SELECT"}


# --- The socket -------------------------------------------------------------------------


@pytest.fixture
def voiced(
    new_client: Callable[[Settings], TestClient],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    """A demo session whose speech relay is a fake that hears one fixed sentence."""

    async def fake_relay(_incoming: object, send: Any, **_: Any) -> str:
        await send({"type": "partial", "text": "Murugan paid"})
        await send({"type": "final", "text": "2,000 came by UPI, it was Murugan"})
        return "2,000 came by UPI, it was Murugan"

    monkeypatch.setattr("lawtion.api.stt.relay", fake_relay)
    keyed = settings.model_copy(
        update={"stt_provider": "sarvam", "sarvam_api_key": SecretStr("test-key")}
    )
    return demo(new_client(keyed))


def _events(client: TestClient, lang: str) -> list[dict[str, Any]]:
    from starlette.websockets import WebSocketDisconnect

    events: list[dict[str, Any]] = []
    with client.websocket_connect(f"/ws/stt?lang={lang}") as ws:
        try:
            while True:
                events.append(ws.receive_json())
        except WebSocketDisconnect:
            return events


@pytest.mark.parametrize("lang", ["en", "ta_en", "hi_en"])
def test_socket_sends_understood_after_final(voiced: TestClient, lang: str) -> None:
    events = _events(voiced, lang)
    assert [e["type"] for e in events] == ["partial", "final", "understood"]
    result = UnderstandResult.model_validate(events[-1]["result"])
    assert result.intent is Intent.payment
    assert result.payment is not None
    assert result.payment.input_language == lang


def test_socket_sends_patch_when_the_ai_changes_fields(
    voiced: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_llm(monkeypatch, FakeLlm(_payment(client_name_span="Murugan")))
    events = _events(voiced, "en")
    assert [e["type"] for e in events] == ["partial", "final", "understood", "patch"]
    assert events[2]["result"]["ai_pending"] is True
    assert events[3]["changed"]["client_name"]["value"] == "Murugan"
    assert events[3]["result"]["ai_pending"] is False


@pytest.mark.parametrize("lang", ["en-IN", "ta-IN", "codemix"])
def test_the_old_language_values_get_transcripts_only(voiced: TestClient, lang: str) -> None:
    assert [e["type"] for e in _events(voiced, lang)] == ["partial", "final"]


def test_a_sure_model_never_overrules_a_court_duty() -> None:
    """ "Directed to pay" is a hearing duty, not money received (D50 rules outrank money)."""
    view = analysis_view("client directed to pay 2,000 to the clerk by Friday")
    routed = route(view, model=FakeModel(payment=0.95))
    assert routed.intent is not Intent.payment


def test_payment_also_is_only_on_an_update_card() -> None:
    view = analysis_view("Murugan paid 2,000")
    routed = route(view, model=FakeModel(new_case=0.95))
    assert routed.intent is Intent.new_case
    assert PAYMENT_ALSO not in routed.flags


# --- Sure but possibly wrong: the AI still checks (plan step 3) ------------------------


async def test_a_reading_that_overruled_a_rule_gets_the_ai_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lawtion.understand.route import Route

    overruled = Route(
        Intent.new_case,
        True,
        0.9,
        UnderstandSource.rules,
        (Intent.new_case,),
        (Intent.new_case, Intent.payment),
        ("Read as new case: change if not.",),
    )
    monkeypatch.setattr(engine, "route", lambda *_a, **_k: overruled)
    req = UnderstandRequest(transcript="Kumar came about his divorce, gave 5000", today=TODAY)
    fake = FakeLlm(json.dumps({"intent": "unclear", "confidence": "low"}))
    first = await engine.first_pass(req, engine.Env(llm=fake, ai_consent=True))
    assert first.refine is not None

    sure = Route(Intent.new_case, True, 0.9, UnderstandSource.rules, (Intent.new_case,), (), ())
    assert not engine._overruled(sure)
    assert engine._overruled(overruled)


# --- Words added on a card ("Add by voice") -------------------------------------------


def test_words_added_on_the_new_case_card_stay_a_new_case(client: TestClient) -> None:
    # Alone, a phone number could belong to anything: the card's screen decides, no buttons.
    added = understood(
        client,
        "My client's phone number is 98400 12345.",
        context={"screen": "new_case"},
    )
    assert added.intent is Intent.new_case
    assert added.choices == []
    assert added.new_case is not None
    assert added.new_case.client_phone.value == "+919840012345"


def test_the_card_words_and_the_added_ones_are_read_together(client: TestClient) -> None:
    # The web sends the card's earlier words with the new ones: nothing said before is lost.
    together = understood(
        client,
        "Murugan versus Selvam. My client is Murugan. A criminal case against Selvam. "
        "My client's phone number is 98400 12345.",
        context={"screen": "new_case"},
    )
    card = together.new_case
    assert together.intent is Intent.new_case
    assert card is not None
    assert card.client_name.value == "Murugan"
    assert card.client_phone.value == "+919840012345"
    assert card.case_type.value is CaseType.criminal


def test_words_added_on_the_payment_card_stay_a_payment(client: TestClient) -> None:
    added = understood(client, "It was 2,000 by UPI.", context={"screen": "payment"})
    assert added.intent is Intent.payment
    assert added.payment is not None
    assert added.payment.amount_paise.value == 200_000


def test_any_other_screen_leaves_the_intent_to_the_router(client: TestClient) -> None:
    asked = understood(client, "What do I have today?", context={"screen": "today"})
    assert asked.intent is Intent.question


# --- Changing a detail of a case (D62) -----------------------------------------------------


def test_the_other_sides_name_is_changed_on_the_case_it_names(client: TestClient) -> None:
    demo(client)
    case = client.get("/api/cases", params={"q": "Lakshmi"}).json()[0]
    said = "Change the opposing party's name in Lakshmi versus Karthik from Karthik to Kumar."
    result = understood(client, said)
    assert result.intent is Intent.case_edit
    assert result.choices == []  # no "which did you mean?"
    edit = result.case_edit
    assert edit is not None
    assert edit.case_match.case_id == UUID(case["id"])
    assert edit.field.value is CaseEditField.respondent  # Karthik is the respondent
    assert edit.new_value.value == "Kumar"
    assert edit.said_old_value.value == "Karthik"
    assert edit.current_value == "Karthik Narayanan"


def test_a_phone_change_is_read_as_a_number(client: TestClient) -> None:
    demo(client)
    result = understood(client, "Change the client's phone in the Farida case to 98400 12345")
    assert result.intent is Intent.case_edit
    assert result.case_edit is not None
    assert result.case_edit.field.value is CaseEditField.client_phone
    assert result.case_edit.new_value.value == "+919840012345"


@pytest.mark.parametrize(
    "said",
    [
        "Next date changed to 5th January in the Lakshmi case",
        "Lakshmi case adjourned, client to change his address",
        "What is the advocate's name in the Lakshmi case?",
    ],
)
def test_a_hearing_or_a_question_is_not_a_change(client: TestClient, said: str) -> None:
    demo(client)
    assert understood(client, said).intent is not Intent.case_edit


def test_a_change_said_on_the_new_case_card_stays_on_that_card(client: TestClient) -> None:
    said = "Murugan versus Selvam. Change the client's phone to 98400 12345"
    result = understood(client, said, context={"screen": "new_case"})
    assert result.intent is Intent.new_case


def test_a_hall_said_alone_is_a_change_not_a_payment(client: TestClient) -> None:
    demo(client)
    result = understood(client, "Court hall is 4")
    assert result.intent is Intent.case_edit
    assert result.choices == []
    assert result.case_edit is not None
    assert result.case_edit.new_value.value == "Hall 4"


def test_a_case_number_added_on_the_new_case_card_lands_on_it(client: TestClient) -> None:
    said = "Murugan versus Selvam. My client is Murugan. Case number is OS 123 of 2026"
    result = understood(client, said, context={"screen": "new_case"})
    assert result.intent is Intent.new_case
    assert result.new_case is not None
    assert result.new_case.case_number.value == "OS 123 of 2026"


# --- One case's details, asked and changed by voice (D62) ---------------------------------


@pytest.mark.parametrize(
    ("asked", "says"),
    [
        ("Which court is the Ramesh versus Suresh case in?", "District Court"),
        ("What is the case number of Lakshmi versus Karthik?", "156"),
        ("Which hall is the Ramesh versus Suresh case in?", "Hall"),
    ],
)
def test_a_detail_of_one_case_is_answered_from_its_file(
    client: TestClient, asked: str, says: str
) -> None:
    demo(client)
    result = understood(client, asked)
    assert result.intent is Intent.question
    assert result.answer is not None
    assert answer.NOT_YET not in result.answer.answer_text
    assert says in result.answer.answer_text


def test_the_fee_is_changed_on_a_card_not_read_as_a_payment(client: TestClient) -> None:
    demo(client)
    said = "Change the fee amount in Ramesh versus Suresh case from 1500 to 2000 per appearance."
    result = understood(client, said)
    assert result.intent is Intent.case_edit
    assert result.payment is None
    edit = result.case_edit
    assert edit is not None
    assert edit.field.value is CaseEditField.appearance_fee
    assert edit.new_amount_paise.value == 200_000
    assert edit.new_value.value == "₹2,000"


def test_the_fee_asked_about_is_the_one_on_record(client: TestClient) -> None:
    demo(client)
    case = client.get("/api/cases", params={"q": "412"}).json()[0]
    asked = "What is the fee amount for Ramesh versus Suresh case?"
    before = understood(client, asked)
    assert before.answer is not None
    assert before.answer.answer_text == "No fee is recorded for Ramesh vs Suresh."  # not guessed
    fee = {"kind": "per_appearance", "appearance_fee_paise": 150_000}
    assert client.put(f"/api/cases/{case['id']}/fee", json=fee).status_code == 200
    after = understood(client, asked)
    assert after.answer is not None
    assert after.answer.answer_text.startswith(
        "The fee for Ramesh vs Suresh is ₹1,500 per appearance"
    )
