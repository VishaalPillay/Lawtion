"""LLM structured extraction (optional, key-gated). Output must pass grounding.

The model gets the transcript and today's date, and must copy evidence verbatim. Its
answer is parsed into a HearingDraft and then `grounding.ground()` flags anything that
isn't in the transcript before `merge.merge()` combines it with the rules result.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from lawtion.domain.schemas import (
    DraftTask,
    Extracted,
    ExtractionSource,
    FieldStatus,
    HearingDraft,
    Language,
    Outcome,
    TaskOwner,
)
from lawtion.providers.base import LlmProvider, ProviderError

SYSTEM = """You turn an Indian district-court lawyer's spoken hearing update into fields.
You are an administrative assistant, not a lawyer: never add advice, predictions or facts.
Rules:
- Use ONLY what the transcript says. If something is not said, return null for it.
- Every *_evidence value must be copied word for word from the transcript.
- outcome: adjourned | heard | order_reserved | disposed ("posted to", "stood over",
  "call on" mean adjourned; "part heard" means heard; "orders on <date>" means order_reserved).
- next_date: ISO yyyy-mm-dd. If no year is said, use the first such date after today and set
  year_spoken to false. Relative dates ("next Monday", "by two weeks") are counted from today.
  Never use a past date (e.g. "last hearing was on ...").
- tasks: who must do what before the next hearing. owner is lawyer ("I", "we", "need to"),
  client, or opposite_party (respondent, other side, defendant).
- The transcript may be Indian English, Tamil, Hindi, Tanglish or Hinglish. Write task
  descriptions as short English imperatives.
"""


class _Task(BaseModel):
    owner: Literal["lawyer", "client", "opposite_party"]
    description: str
    evidence: str


class _Direction(BaseModel):
    text: str
    evidence: str


class LlmExtraction(BaseModel):
    outcome: Literal["adjourned", "heard", "order_reserved", "disposed"] | None = None
    outcome_evidence: str | None = None
    next_date: date | None = None
    next_date_evidence: str | None = None
    year_spoken: bool = False
    next_purpose: str | None = None
    next_purpose_evidence: str | None = None
    directions: list[_Direction] = Field(default_factory=list)
    tasks: list[_Task] = Field(default_factory=list)


SCHEMA: dict[str, object] = LlmExtraction.model_json_schema()


def _field[T](value: T | None, evidence: str | None, *, inferred: bool = False) -> Extracted[T]:
    if value is None:
        return Extracted()
    return Extracted(
        value=value,
        status=FieldStatus.inferred if inferred else FieldStatus.ok,
        evidence=evidence,
        note="Year not said: assumed by AI." if inferred else None,
    )


def to_draft(out: LlmExtraction, transcript: str, today: date, language: Language) -> HearingDraft:
    return HearingDraft(
        transcript=transcript,
        input_language=language,
        hearing_date=today,
        outcome=_field(Outcome(out.outcome) if out.outcome else None, out.outcome_evidence),
        next_date=_field(out.next_date, out.next_date_evidence, inferred=not out.year_spoken),
        next_purpose=_field(out.next_purpose, out.next_purpose_evidence),
        directions=[_field(d.text, d.evidence) for d in out.directions],
        tasks=[
            DraftTask(
                owner=_field(TaskOwner(t.owner), t.evidence),
                description=t.description,
                evidence=t.evidence,
            )
            for t in out.tasks
        ],
        extraction_source=ExtractionSource.llm,
    )


async def extract_llm(
    transcript: str, *, today: date, language: Language, llm: LlmProvider
) -> HearingDraft:
    user = f"Today is {today:%A %d %B %Y} ({today.isoformat()}).\nTranscript:\n{transcript}"
    raw = await llm.complete_json(system=SYSTEM, user=user, schema=SCHEMA)
    try:
        out = LlmExtraction.model_validate_json(raw)
    except ValidationError as e:
        raise ProviderError(f"{llm.name} returned JSON that doesn't fit the schema") from e
    return to_draft(out, transcript, today, language)
