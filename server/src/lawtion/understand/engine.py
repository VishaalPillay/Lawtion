"""Runs the stages of §8.7 for one transcript. Reads only: nothing is ever saved here.

`first_pass` is the answer without any AI, in milliseconds, plus what the AI could still
improve (`refine`). `/ws/stt` sends the first as `understood` and the second as `patch`;
`POST /api/understand` waits for both and returns once.

Each stage's duration is recorded and logged: durations and counts only, never words.
"""

import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

import structlog
from pydantic import BaseModel, JsonValue
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.domain.schemas import (
    Answer,
    CaseCandidate,
    CaseEditDraft,
    CaseMatch,
    CaseMatchStatus,
    CaseSummary,
    FieldStatus,
    HearingDraft,
    Intent,
    NewCaseDraft,
    PaymentDraft,
    QueryType,
    QuestionPlan,
    UnderstandChoice,
    UnderstandRequest,
    UnderstandResult,
    UnderstandSource,
)
from lawtion.extraction.pipeline import AI_UNAVAILABLE, combine_ai
from lawtion.providers.base import LlmProvider, ProviderError
from lawtion.understand import agent
from lawtion.understand import llm as ai
from lawtion.understand.answer import answer
from lawtion.understand.context import ContextCache, cache
from lawtion.understand.extract import case_edit, hearing, new_case, payment, question
from lawtion.understand.match import match_workspace
from lawtion.understand.normalise import AnalysisView, analysis_view
from lawtion.understand.route import IntentClassifier, Route, Thresholds, route

log = structlog.get_logger()

IST = timezone(timedelta(hours=5, minutes=30))  # the lawyers are in India


def today_in_india() -> date:
    return datetime.now(UTC).astimezone(IST).date()


@dataclass(frozen=True)
class Env:
    """What one request may use. `llm` is only ever reached through `ai`, which is the one
    place consent is checked (D15)."""

    session: AsyncSession | None = None
    workspace_id: UUID | None = None
    ai_consent: bool = False
    llm: LlmProvider | None = None
    model: IntentClassifier | None = None
    thresholds: Thresholds = field(default_factory=Thresholds)
    contexts: ContextCache = cache
    agent_timeout_s: float = 4.5  # the question agent, all its steps together (D61)
    agent_llm: LlmProvider | None = None  # its own time per step; `llm` when unset

    @property
    def agent_ai(self) -> LlmProvider | None:
        return (self.agent_llm or self.llm) if self.ai_consent else None

    @property
    def ai(self) -> LlmProvider | None:
        return self.llm if self.ai_consent else None


@dataclass
class FirstPass:
    result: UnderstandResult
    refine: Callable[[], Awaitable[UnderstandResult]] | None = None  # None: nothing to add


Draft = HearingDraft | NewCaseDraft | PaymentDraft | CaseEditDraft


class _Run:
    def __init__(self, req: UnderstandRequest, env: Env) -> None:
        self.req, self.env = req, env
        self.today = req.today or today_in_india()
        self.case_id = req.context.case_id if req.context else None
        self.timings: dict[str, float] = {}
        self.unsure_hearing = False
        with self.timed("normalise"):
            self.view: AnalysisView = analysis_view(req.transcript)

    @contextmanager
    def timed(self, stage: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            spent = (time.perf_counter() - start) * 1000
            self.timings[stage] = round(self.timings.get(stage, 0.0) + spent, 2)

    async def match(self, preselected: UUID | None, text: str | None = None) -> CaseMatch:
        with self.timed("match"):
            return await match_workspace(
                self.req.transcript if text is None else text,
                session=self.env.session,
                workspace_id=self.env.workspace_id,
                preselected=preselected,
                contexts=self.env.contexts,
            )

    async def match_asked(self) -> CaseMatch:
        """For a question: a case named in it wins over the one on screen."""
        named = await self.match(None)
        if named.status is CaseMatchStatus.none and self.case_id is not None:
            return await self.match(self.case_id)
        return named

    # --- one draft per intent -----------------------------------------------------------

    async def draft(self, intent: Intent) -> Draft:
        language = self.req.input_language
        if intent is Intent.new_case:
            return new_case.draft(self.req.transcript, language, self.today)
        has_diary = self.env.workspace_id is not None or self.case_id is not None
        if intent is Intent.case_edit:
            return await self.case_edit(has_diary)
        if intent is Intent.payment:
            paid = payment.draft(self.req.transcript, language, self.today)
            if has_diary:
                paid.case_match = await self.match(self.case_id)
            return paid
        with self.timed("extract"):
            heard, self.unsure_hearing = hearing.draft(self.req.transcript, language, self.today)
        if has_diary:
            heard.case_match = await self.match(self.case_id)
        return heard

    async def case_edit(self, has_diary: bool) -> CaseEditDraft:
        with self.timed("extract"):
            card = case_edit.draft(self.req.transcript, self.req.input_language)
        if not has_diary:
            return card
        # The new value is not a name to find the case by ("…from Selvam to Ravi").
        said = self.req.transcript
        if card.new_value.evidence:
            said = said.replace(card.new_value.evidence, " ")
        card.case_match = await self.match(self.case_id, said)
        return case_edit.resolve_side(card, await self.case_summary(card.case_match.case_id))

    async def case_summary(self, case_id: UUID | None) -> CaseSummary | None:
        session, workspace_id = self.env.session, self.env.workspace_id
        if case_id is None or session is None or workspace_id is None:
            return None
        found, _ = await self.env.contexts.get(session, workspace_id)
        return next((c for c in found.cases if c.id == case_id), None)

    async def question_plan(self) -> QuestionPlan:
        with self.timed("extract"):
            plan = question.plan(self.view, self.today)
        if plan.query_type in _ASKS_A_CASE:
            plan.case_match = await self.match_asked()
        return plan

    async def answer(self, plan: QuestionPlan) -> Answer:
        with self.timed("answer"):
            return await answer(
                plan,
                session=self.env.session,
                workspace_id=self.env.workspace_id,
                today=self.today,
            )

    async def result(self, intent: Intent, found: Route) -> UnderstandResult:
        """The rules-only result for `intent`."""
        out = UnderstandResult(
            intent=intent,
            confidence=found.confidence,
            source=found.source,
            flags=list(found.flags),
        )
        if intent is Intent.question:
            out.question = await self.question_plan()
            out.answer = await self.answer(out.question)
        elif intent is Intent.unclear:
            out.choices = await self.choices(found.buttons)
        else:
            _put(out, await self.draft(intent))
        return out

    async def choices(self, intents: tuple[Intent, ...]) -> list[UnderstandChoice]:
        made: list[UnderstandChoice] = []
        for intent in intents:
            draft = await self.draft(intent)
            if isinstance(draft, CaseEditDraft):  # never a button: the rule decides it
                continue
            made.append(UnderstandChoice(intent=intent, label=_label(draft), draft=draft))
        return made

    # --- the AI pass --------------------------------------------------------------------

    def refine_for(
        self, found: Route, first: UnderstandResult
    ) -> Callable[[], Awaitable[UnderstandResult]] | None:
        """What the AI could still do for this result, if anything."""
        llm = self.env.ai
        if llm is None:
            return None
        if not found.sure or _overruled(found):
            # Unsure, or sure only by overruling a rule ("Read as new case: change if not"):
            # the readings most likely to be confidently wrong get the one check.
            return lambda: self.guarded(first, llm, self.decide(found, first, llm))
        if first.hearing is not None:
            if not self.unsure_hearing:
                return None
            return lambda: self.guarded(first, llm, self.refine_hearing(first, llm))
        paid, opened, asked = first.payment, first.new_case, first.question
        if asked is not None and self.agent_may(asked, first.answer):
            return lambda: self.guarded(first, llm, self.ask_agent(first, llm))
        incomplete = (
            (paid is not None and _weak(paid.amount_paise.status, paid.client_name.status))
            or (paid is not None and paid.case_match.status is CaseMatchStatus.ambiguous)
            or (opened is not None and _weak(opened.client_name.status))
            or (asked is not None and asked.query_type is QueryType.unknown)
        )
        if not incomplete:
            return None
        return lambda: self.guarded(first, llm, self.fill_fields(first, llm))

    def agent_may(self, plan: QuestionPlan, answered: Answer | None) -> bool:
        """The diary agent can run (a diary to read) and should (`agent.needed`)."""
        has_diary = self.env.session is not None and self.env.workspace_id is not None
        return has_diary and agent.needed(self.view, plan, answered)

    async def agent_answer(self, llm: LlmProvider) -> Answer | None:
        llm = self.env.agent_ai or llm
        assert self.env.session is not None
        assert self.env.workspace_id is not None
        with self.timed("agent"):
            snapshot = await agent.load(self.env.session, self.env.workspace_id, self.today)
            if snapshot is None:
                return None
            return await agent.run(
                self.req.transcript,
                snapshot,
                llm,
                timeout_s=self.env.agent_timeout_s,
                strict_schema=ai.strict_schema,
            )

    async def ask_agent(self, first: UnderstandResult, llm: LlmProvider) -> UnderstandResult:
        """A question the templates can't answer well: the agent looks it up. Its answer
        replaces the template's only when every fact in it checks out."""
        out = first.model_copy(update={"ai_pending": False})
        if (got := await self.agent_answer(llm)) is not None:
            out.answer = got
        return out

    async def guarded(
        self,
        first: UnderstandResult,
        llm: LlmProvider,
        work: Awaitable[UnderstandResult],
    ) -> UnderstandResult:
        try:
            with self.timed("llm"):
                out = await work
        except ProviderError as e:
            log.warning("understand_llm_failed", provider=llm.name, error=str(e))  # no PII
            out = first.model_copy(
                update={"ai_pending": False, "flags": [*first.flags, AI_UNAVAILABLE]}
            )
        out.timings_ms = dict(self.timings)
        return out

    async def refine_hearing(self, first: UnderstandResult, llm: LlmProvider) -> UnderstandResult:
        """Today's hearing LLM call, as `/api/drafts/extract` makes it."""
        assert first.hearing is not None
        refined = await hearing.refine(first.hearing, self.req.input_language, self.today, llm)
        return first.model_copy(update={"hearing": refined, "ai_pending": False})

    async def fill_fields(self, first: UnderstandResult, llm: LlmProvider) -> UnderstandResult:
        """The router is sure: ask only for this intent's fields."""
        out = first.model_copy(update={"ai_pending": False, "flags": list(first.flags)})
        if out.payment is not None:
            spans = await ai.ask(
                ai.SpanPayment,
                self.view,
                today=self.today,
                llm=llm,
                candidates=out.payment.case_match.candidates,
            )
            out.payment = ai.apply_payment(out.payment, spans, self.view, self.today, out.flags)
        elif out.new_case is not None:
            intake = await ai.ask(ai.SpanNewCase, self.view, today=self.today, llm=llm)
            out.new_case = ai.apply_new_case(out.new_case, intake, self.view, self.today, out.flags)
        elif out.question is not None:
            asked = await ai.ask(ai.SpanQuestion, self.view, today=self.today, llm=llm)
            await self.use_question(
                out, ai.apply_question(out.question, asked, self.view, self.today)
            )
        return out

    async def use_question(self, out: UnderstandResult, plan: QuestionPlan) -> None:
        if plan.query_type in _ASKS_A_CASE:
            plan.case_match = await self.match_asked()
        out.question, out.answer = plan, await self.answer(plan)

    async def decide(
        self, found: Route, first: UnderstandResult, llm: LlmProvider
    ) -> UnderstandResult:
        """The router is unsure: one call decides the intent and points at the fields. It
        wins only if it doesn't contradict what rules and model suggested (§8.1)."""
        out = await ai.ask(
            ai.LlmUnderstanding,
            self.view,
            today=self.today,
            llm=llm,
            candidates=_candidates(first),
        )
        unchanged = first.model_copy(update={"ai_pending": False})
        if out.intent == "unclear" or out.confidence == "low":
            return unchanged
        intent = Intent(out.intent)
        confidence = 0.9 if out.confidence == "high" else 0.7
        agrees = not found.candidates or intent in found.candidates
        if intent is not Intent.question and not agrees:
            offer = tuple(dict.fromkeys([found.candidates[0], intent]))
            if Intent.question not in offer and len(offer) == 2:
                unchanged.choices = await self.choices(offer)
            return unchanged

        result = UnderstandResult(
            intent=intent,
            confidence=confidence,
            source=UnderstandSource.llm,
            flags=list(first.flags),
        )
        if intent is Intent.question:
            plan = await self.question_plan()
            asked = out.question or ai.SpanQuestion()
            await self.use_question(result, ai.apply_question(plan, asked, self.view, self.today))
            if result.question and self.agent_may(result.question, result.answer):
                try:
                    if (got := await self.agent_answer(llm)) is not None:
                        result.answer = got
                except ProviderError as e:  # the decision stands; the template answers
                    log.warning("diary_agent_failed", provider=llm.name, error=str(e))
            return result
        draft = await self.draft(intent)
        if isinstance(draft, HearingDraft) and out.hearing:
            read = ai.hearing_from(out.hearing, self.view, self.today, self.req.input_language)
            draft = combine_ai(draft, read, today=self.today)
        elif isinstance(draft, PaymentDraft) and out.payment:
            draft = ai.apply_payment(draft, out.payment, self.view, self.today, result.flags)
        elif isinstance(draft, NewCaseDraft) and out.new_case:
            draft = ai.apply_new_case(draft, out.new_case, self.view, self.today, result.flags)
        _put(result, draft)
        return result


_ASKS_A_CASE = (QueryType.next_date, QueryType.case_status, QueryType.tasks_due)


def _overruled(found: Route) -> bool:
    """The router decided against what a rule said; its card says "Read as ...: change if
    not." (`route.route`)."""
    return any(f.startswith("Read as ") for f in found.flags)


def _weak(*statuses: FieldStatus) -> bool:
    return any(s in (FieldStatus.missing, FieldStatus.ambiguous) for s in statuses)


def _put(result: UnderstandResult, draft: Draft) -> None:
    if isinstance(draft, HearingDraft):
        result.hearing = draft
    elif isinstance(draft, PaymentDraft):
        result.payment = draft
    elif isinstance(draft, CaseEditDraft):
        result.case_edit = draft
    else:
        result.new_case = draft


def _candidates(result: UnderstandResult) -> list[CaseCandidate]:
    for choice in result.choices:
        if isinstance(choice.draft, HearingDraft | PaymentDraft):
            return choice.draft.case_match.candidates
    return []


def _label(draft: Draft) -> str:
    """What the button's card would hold."""
    if isinstance(draft, NewCaseDraft):
        return "New case"
    if isinstance(draft, CaseEditDraft):
        return "Change a detail"
    title = next(
        (c.title for c in draft.case_match.candidates if c.case_id == draft.case_match.case_id),
        None,
    )
    if isinstance(draft, HearingDraft):
        return f"Update to {title}" if title else "Hearing update"
    return f"Payment on {title}" if title else "Payment"


# Words said on a card's own screen ("Add by voice") belong to that card: the screen, not
# the router, decides the intent. The client sends the card's earlier words with the new ones.
SCREEN_INTENTS = {"new_case": Intent.new_case, "payment": Intent.payment}


def on_screen(req: UnderstandRequest) -> Route | None:
    """The route a card's screen implies, or None when the words came from the open mic."""
    intent = SCREEN_INTENTS.get(req.context.screen or "") if req.context else None
    if intent is None:
        return None
    return _sure(intent)


def changes_a_case(view: AnalysisView) -> Route | None:
    """ "Change the other side's name in X's case to Y" (D62): a fixed rule, ahead of the
    router and its model, which was trained on the four other intents only."""
    return _sure(Intent.case_edit) if case_edit.asks_to_change(view) else None


def _sure(intent: Intent) -> Route:
    return Route(
        intent=intent,
        sure=True,
        confidence=1.0,
        source=UnderstandSource.rules,
        candidates=(intent,),
        buttons=(),
    )


async def first_pass(req: UnderstandRequest, env: Env) -> FirstPass:
    run = _Run(req, env)
    with run.timed("route"):
        found = (
            on_screen(req)
            or changes_a_case(run.view)
            or route(
                run.view,
                case_id=run.case_id,
                model=env.model,
                thresholds=env.thresholds,
                ai_available=env.ai is not None,
            )
        )
    result = await run.result(found.intent, found)
    refine = run.refine_for(found, result)
    result.ai_pending = refine is not None
    result.timings_ms = dict(run.timings)
    log.info(
        "understood",
        intent=result.intent.value,
        source=result.source.value,
        ai_pending=result.ai_pending,
        timings_ms=run.timings,
    )
    return FirstPass(result, refine)


async def understand(req: UnderstandRequest, env: Env) -> UnderstandResult:
    first = await first_pass(req, env)
    return await first.refine() if first.refine else first.result


_DRAFT_FIELDS = ("hearing", "new_case", "payment", "case_edit", "answer")


def changed_fields(before: UnderstandResult, after: UnderstandResult) -> dict[str, JsonValue]:
    """The fields of the card that the AI pass changed, for the `patch` event."""
    if before.intent is not after.intent:
        return {"intent": after.intent.value}
    changed: dict[str, JsonValue] = {}
    if before.choices != after.choices:
        changed["choices"] = [c.model_dump(mode="json") for c in after.choices]
    for name in _DRAFT_FIELDS:
        old: BaseModel | None = getattr(before, name)
        new: BaseModel | None = getattr(after, name)
        if new is None or old == new:
            continue
        was = old.model_dump(mode="json") if old else {}
        now = new.model_dump(mode="json")
        changed |= {key: value for key, value in now.items() if was.get(key) != value}
    if before.flags != after.flags:
        changed["flags"] = list(after.flags)
    return changed
