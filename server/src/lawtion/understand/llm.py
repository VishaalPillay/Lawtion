"""Stage 6 (§8.7): the one structured LLM call, only when rules are unsure. D47, "the LLM
points, our code parses": for dates, amounts, phone numbers, case numbers and names it
returns only the words it found (or a candidate's number). `normalise` turns them into
values. A span that was not said, or doesn't parse, leaves the field `ambiguous` and empty.

The caller checks the workspace's consent before calling anything here. The words sent are
the transcript and at most five candidate case titles, never the diary.

Sent in strict mode where the vendor supports it (`openai_compat`).

TODO: the fee instalments and other contacts of a new case.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from lawtion.domain.schemas import (
    CaseCandidate,
    CaseType,
    DraftTask,
    Extracted,
    ExtractionSource,
    FeeKind,
    FieldStatus,
    HearingDraft,
    InputLanguage,
    Language,
    NewCaseDraft,
    OurSide,
    Outcome,
    PaymentDraft,
    PaymentMethod,
    QueryType,
    QuestionPlan,
    TaskOwner,
)
from lawtion.extraction.merge import merge_field
from lawtion.providers.base import LlmProvider, ProviderError
from lawtion.understand.extract.hearing import DRAFT_LANGUAGE
from lawtion.understand.normalise import (
    AnalysisView,
    parse_amount,
    parse_date,
    parse_phone,
)

MAX_CANDIDATES = 5
NOT_SAID = "The AI pointed at words that weren't said: check it."
UNREADABLE = "Couldn't read a value from these words: type it."
GUESSED = "Read by AI from these words: check it."

# --- What the model returns -------------------------------------------------------------


class SpanTask(BaseModel):
    owner: TaskOwner
    description: str
    evidence: str


class SpanDirection(BaseModel):
    text: str
    evidence: str


class SpanHearing(BaseModel):
    outcome: Outcome | None = None
    outcome_evidence: str | None = None
    next_date_span: str | None = None
    next_purpose: str | None = None
    next_purpose_evidence: str | None = None
    directions: list[SpanDirection] = []
    tasks: list[SpanTask] = []


class SpanNewCase(BaseModel):
    petitioner_span: str | None = None
    respondent_span: str | None = None
    our_side: OurSide | None = None
    our_side_evidence: str | None = None
    client_name_span: str | None = None
    client_phone_span: str | None = None
    client_language: Language | None = None
    client_language_evidence: str | None = None
    case_type: CaseType | None = None
    case_type_evidence: str | None = None
    category_span: str | None = None
    court_name_span: str | None = None
    court_hall_span: str | None = None
    case_number_span: str | None = None
    next_date_span: str | None = None
    fee_kind: FeeKind | None = None
    fee_kind_evidence: str | None = None
    appearance_fee_span: str | None = None
    total_fee_span: str | None = None
    advance_span: str | None = None


class SpanPayment(BaseModel):
    client_name_span: str | None = None
    candidate_index: int | None = None
    amount_span: str | None = None
    method: PaymentMethod | None = None
    method_evidence: str | None = None
    date_span: str | None = None
    note_span: str | None = None


class SpanQuestion(BaseModel):
    query_type: QueryType = QueryType.unknown
    name_span: str | None = None
    date_span: str | None = None


class LlmUnderstanding(BaseModel):
    """The call made when the router is unsure: only the branch for `intent` is filled."""

    intent: Literal["new_case", "hearing_update", "payment", "question", "unclear"]
    intent_evidence: str | None = None
    confidence: Literal["high", "medium", "low"] = "low"
    hearing: SpanHearing | None = None
    new_case: SpanNewCase | None = None
    payment: SpanPayment | None = None
    question: SpanQuestion | None = None


def strict_schema(model: type[BaseModel]) -> dict[str, object]:
    """The model's JSON schema as strict mode wants it (Groq, OpenAI): every property
    required (optional ones are nullable) and no other properties."""

    def tighten(node: Any) -> Any:
        if isinstance(node, list):
            return [tighten(v) for v in node]
        if not isinstance(node, dict):
            return node
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key in {"properties", "$defs"}:  # keys here are names, not schema words
                out[key] = {name: tighten(v) for name, v in value.items()}
            elif key not in {"default", "title"}:
                out[key] = tighten(value)
        if "properties" in out:
            out["required"] = list(out["properties"])
            out["additionalProperties"] = False
        return out

    return tighten(model.model_json_schema())


# --- The call ---------------------------------------------------------------------------

SYSTEM = """You help one Indian district-court lawyer keep a diary. You are an administrative
assistant, never a lawyer: give no advice, predictions or strategy.

Decide what was meant and fill the fields for it:
- new_case: a new client or matter to open a file for.
- hearing_update: what happened in court, the next date, who must do what.
- payment: money received from a client.
- question: something asked about the lawyer's own diary. Classify it; never answer it.
  A request for legal advice is query_type "advice".
- unclear: you cannot tell.

Rules:
- Every *_span and *evidence field: copy the words exactly as they appear in the transcript,
  in their original script. Never compute, convert, translate or tidy a date, amount, phone
  number, case number or name.
- Null when it was not said. Never write a name that is not in the transcript.
- If one of the numbered candidate cases is the one meant, give its number as candidate_index.
- Task descriptions are short English imperatives.

Examples (what to decide, and a span to copy):
- "Murugan paid 2,000 by UPI" -> payment, amount_span "2,000", method upi
- "Selvi case adjourned to 14th January" -> hearing_update, next_date_span "14th January"
- "Pudhu client Kumar, divorce case, advance aayiram rupees" -> new_case, advance_span "aayiram"
- "Kal mere kaunse cases hain" -> question, day_schedule, date_span "Kal"
- "ராமு பணம் பற்றி" -> unclear
- "What should I argue tomorrow?" -> question, advice
"""


def _prompt(view: AnalysisView, today: date, candidates: Sequence[CaseCandidate]) -> str:
    lines = [f"Today is {today:%A %d %B %Y} ({today.isoformat()}).", "Transcript:", view.original]
    if view.latin != view.original:
        lines += ["Latin reading of it:", view.latin]
    if candidates:
        lines.append("Candidate cases:")
        lines += [f"{i}. {c.title}" for i, c in enumerate(candidates[:MAX_CANDIDATES])]
    return "\n".join(lines)


async def ask[T: BaseModel](
    model: type[T],
    view: AnalysisView,
    *,
    today: date,
    llm: LlmProvider,
    candidates: Sequence[CaseCandidate] = (),
) -> T:
    """One call. `LlmUnderstanding` to decide the intent, or one branch's smaller model when
    the router is sure and only fields are missing."""
    system = SYSTEM
    if model is not LlmUnderstanding:
        kind = model.__name__.removeprefix("Span").lower()
        system += f"\nThe intent is already decided: fill only the {kind} fields."
    raw = await llm.complete_json(
        system=system,
        user=_prompt(view, today, candidates),
        schema=strict_schema(model),
        name="understanding",
        strict=True,
    )
    try:
        return model.model_validate_json(raw)
    except ValidationError as e:
        raise ProviderError(f"{llm.name} returned JSON that doesn't fit the schema") from e


# --- Spans -> values (our code parses) --------------------------------------------------


def _nothing(note: str, evidence: str | None = None) -> Extracted[Any]:
    return Extracted(status=FieldStatus.ambiguous, evidence=evidence, note=note)


def _parsed[T](view: AnalysisView, span: str | None, value: T | None) -> Extracted[T]:
    if not span:
        return Extracted()
    if not view.said(span):
        return _nothing(NOT_SAID)
    if value is None:
        return _nothing(UNREADABLE, span)
    return Extracted(value=value, status=FieldStatus.ok, evidence=span)


def text_field(view: AnalysisView, span: str | None) -> Extracted[str]:
    return _parsed(view, span, span.strip(" .,") if span else None)


def amount_field(view: AnalysisView, span: str | None) -> Extracted[int]:
    return _parsed(view, span, parse_amount(span) if span else None)


def phone_field(view: AnalysisView, span: str | None) -> Extracted[str]:
    return _parsed(view, span, parse_phone(span) if span else None)


def date_field(view: AnalysisView, span: str | None, today: date) -> Extracted[date]:
    found = parse_date(span, today) if span else None
    field = _parsed(view, span, found.value if found else None)
    if found and field.value and found.clash:  # two dates offered: the lawyer picks
        field.status, field.note = FieldStatus.ambiguous, " ".join(found.notes) or None
    elif found and field.value and found.inferred:
        field.status, field.note = FieldStatus.inferred, " ".join(found.notes) or None
    return field


def choice_field[T](view: AnalysisView, value: T | None, evidence: str | None) -> Extracted[T]:
    """A category the model chose (a method, a case type): always the lawyer's to check."""
    if value is None:
        return Extracted()
    if not evidence or not view.said(evidence):
        return _nothing(NOT_SAID)
    return Extracted(value=value, status=FieldStatus.inferred, evidence=evidence, note=GUESSED)


# --- Merging into the rules draft -------------------------------------------------------


def _fill(current: BaseModel, found: dict[str, Extracted[Any]], flags: list[str]) -> None:
    """Field by field: rules first; a disagreement is flagged, never silently replaced."""
    for name, ai in found.items():
        mine: Extracted[Any] = getattr(current, name)
        if mine.value is None and ai.status is not FieldStatus.missing:
            setattr(current, name, ai)
        elif ai.value is not None:
            setattr(current, name, merge_field(mine, ai, name, flags))


def apply_payment(
    draft: PaymentDraft, out: SpanPayment, view: AnalysisView, today: date, flags: list[str]
) -> PaymentDraft:
    new = draft.model_copy(deep=True)
    _fill(
        new,
        {
            "client_name": text_field(view, out.client_name_span),
            "amount_paise": amount_field(view, out.amount_span),
            "method": choice_field(view, out.method, out.method_evidence),
            "occurred_on": date_field(view, out.date_span, today),
            "note": text_field(view, out.note_span),
        },
        flags,
    )
    # The model's pick goes to the top; the lawyer still chooses (never auto-attached).
    index, found = out.candidate_index, new.case_match.candidates
    if index is not None and 0 <= index < len(found):
        found.insert(0, found.pop(index))
    return new


def apply_new_case(
    draft: NewCaseDraft, out: SpanNewCase, view: AnalysisView, today: date, flags: list[str]
) -> NewCaseDraft:
    new = draft.model_copy(deep=True)
    _fill(
        new,
        {
            "petitioner": text_field(view, out.petitioner_span),
            "respondent": text_field(view, out.respondent_span),
            "our_side": choice_field(view, out.our_side, out.our_side_evidence),
            "client_name": text_field(view, out.client_name_span),
            "client_phone": phone_field(view, out.client_phone_span),
            "client_language": choice_field(
                view, out.client_language, out.client_language_evidence
            ),
            "case_type": choice_field(view, out.case_type, out.case_type_evidence),
            "category": text_field(view, out.category_span),
            "court_name": text_field(view, out.court_name_span),
            "court_hall": text_field(view, out.court_hall_span),
            "case_number": text_field(view, out.case_number_span),
            "next_date": date_field(view, out.next_date_span, today),
            "advance_paid_paise": amount_field(view, out.advance_span),
        },
        flags,
    )
    _fill(
        new.fee,
        {
            "kind": choice_field(view, out.fee_kind, out.fee_kind_evidence),
            "appearance_fee_paise": amount_field(view, out.appearance_fee_span),
            "total_paise": amount_field(view, out.total_fee_span),
        },
        flags,
    )
    return new


def hearing_from(
    out: SpanHearing, view: AnalysisView, today: date, language: InputLanguage
) -> HearingDraft:
    """The model's reading as a draft, to be grounded and merged by `combine_ai`."""

    def said[T](value: T | None, evidence: str | None) -> Extracted[T]:
        if value is None:
            return Extracted()
        return Extracted(value=value, status=FieldStatus.ok, evidence=evidence)

    return HearingDraft(
        transcript=view.original,
        input_language=DRAFT_LANGUAGE[language],
        hearing_date=today,
        outcome=said(out.outcome, out.outcome_evidence),
        next_date=date_field(view, out.next_date_span, today),
        next_purpose=said(out.next_purpose, out.next_purpose_evidence),
        directions=[said(d.text, d.evidence) for d in out.directions],
        tasks=[
            DraftTask(
                owner=said(t.owner, t.evidence), description=t.description, evidence=t.evidence
            )
            for t in out.tasks
        ],
        extraction_source=ExtractionSource.llm,
    )


def apply_question(
    plan: QuestionPlan, out: SpanQuestion, view: AnalysisView, today: date
) -> QuestionPlan:
    if plan.query_type is QueryType.advice:  # refused by rules: the AI can't overturn it
        return plan
    new = plan.model_copy(deep=True)
    if new.query_type is QueryType.unknown:
        new.query_type = out.query_type
    if new.name.value is None:
        new.name = text_field(view, out.name_span)
    if out.date_span:
        new.day = date_field(view, out.date_span, today)
    elif new.query_type is QueryType.day_schedule and new.day.value is None:
        new.day = Extracted(value=today, status=FieldStatus.inferred, note="No day said: today.")
    return new
