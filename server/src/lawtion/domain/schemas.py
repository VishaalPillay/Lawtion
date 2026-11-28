"""The API contract shared by every workstream.

`HearingDraft` is the hand-off between Intelligence (B) and the PWA client (A).
Change it in its own small PR, regenerate the TS client (`pnpm --dir web gen:api`),
then build against it.
"""

from datetime import date
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class FieldStatus(StrEnum):
    """How much we trust an extracted value. Drives the confirm-card colours."""

    ok = "ok"  # stated clearly in the transcript
    inferred = "inferred"  # derived (e.g. year assumed) - highlight for review
    ambiguous = "ambiguous"  # conflicting or unclear - lawyer must resolve
    missing = "missing"  # not mentioned


class Language(StrEnum):
    en = "en"
    ta = "ta"
    hi = "hi"


class Outcome(StrEnum):
    adjourned = "adjourned"
    heard = "heard"
    order_reserved = "order_reserved"
    disposed = "disposed"


class TaskOwner(StrEnum):
    lawyer = "lawyer"
    client = "client"
    opposite_party = "opposite_party"


class ExtractionSource(StrEnum):
    rules = "rules"
    llm = "llm"
    merged = "merged"


class Extracted[T](BaseModel):
    """One extracted value plus the honesty metadata the confirm card needs."""

    value: T | None = None
    status: FieldStatus = FieldStatus.missing
    evidence: str | None = Field(
        default=None, description="Transcript span the value came from. Required unless missing."
    )
    note: str | None = Field(default=None, description="Why it is inferred/ambiguous, for the UI.")


class DraftTask(BaseModel):
    owner: Extracted[TaskOwner]
    description: str
    evidence: str | None = None


class CaseCandidate(BaseModel):
    case_id: UUID
    case_number: str | None
    title: str
    score: float = Field(ge=0, le=1)


class CaseMatchStatus(StrEnum):
    matched = "matched"
    ambiguous = "ambiguous"
    none = "none"


class CaseMatch(BaseModel):
    status: CaseMatchStatus = CaseMatchStatus.none
    case_id: UUID | None = None
    candidates: list[CaseCandidate] = Field(default_factory=list)


class HearingDraft(BaseModel):
    """Unsaved result of understanding one spoken update. Never persisted as-is."""

    transcript: str
    input_language: Language = Language.en
    hearing_date: date
    case_match: CaseMatch = Field(default_factory=CaseMatch)
    outcome: Extracted[Outcome] = Field(default_factory=Extracted[Outcome])
    next_date: Extracted[date] = Field(default_factory=Extracted[date])
    next_purpose: Extracted[str] = Field(default_factory=Extracted[str])
    directions: list[Extracted[str]] = Field(default_factory=list)
    tasks: list[DraftTask] = Field(default_factory=list)
    extraction_source: ExtractionSource = ExtractionSource.rules
    flags: list[str] = Field(default_factory=list, description="Human-readable review warnings.")


class ExtractRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=5000)
    input_language: Language = Language.en
    today: date | None = Field(
        default=None, description="Client's local date; server date if unset."
    )
    case_id: UUID | None = Field(
        default=None, description="Set when the lawyer pre-selected a case."
    )


class CapabilityStatus(BaseModel):
    provider: str
    configured: bool
    detail: str | None = None


class Capabilities(BaseModel):
    """What works right now. Unconfigured features show "key not set" in the UI."""

    stt: CapabilityStatus
    llm: CapabilityStatus
    translate: CapabilityStatus
    tts: CapabilityStatus
