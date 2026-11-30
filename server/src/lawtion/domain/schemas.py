"""The API contract shared by every workstream.

`HearingDraft` is the hand-off between Intelligence (B) and the PWA client (A).
Change it in its own small PR, regenerate the TS client (`pnpm --dir web gen:api`),
then build against it.
"""

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_serializer, model_validator

from lawtion.domain.flags import DraftField, flag_field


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


class DraftFlag(BaseModel):
    """One review warning and the field it is about (null: the whole entry)."""

    field: DraftField | None
    text: str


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

    warnings: list[DraftFlag] = Field(
        default_factory=list,
        description="`flags` with the field each one is about. Filled by the server from "
        "`flags` when sending; ignored when sent back.",
    )

    @field_serializer("warnings")
    def _warnings_from_flags(self, _sent: list[DraftFlag]) -> list[DraftFlag]:
        return [DraftFlag(field=flag_field(f), text=f) for f in self.flags]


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


# --------------------------------------------------------------------------------------
# P0 contract (M1): session, cases, hearings, messages, tasks, briefing.
# Everything below is workspace-scoped on the server; the client never sends a workspace id.
# --------------------------------------------------------------------------------------


class TaskStatus(StrEnum):
    open = "open"
    done = "done"


class MessageSource(StrEnum):
    template = "template"
    translated = "translated"


class DemoSession(BaseModel):
    """Returned by POST /api/session/demo; the workspace itself travels in an httpOnly cookie."""

    workspace_id: UUID
    kind: str = Field(description="demo | real")
    name: str
    case_count: int


class CaseSummary(BaseModel):
    """One case as shown in lists: enough for the shelf, the cause list and search results."""

    id: UUID
    case_number: str | None
    title: str
    petitioner: str
    respondent: str
    category: str | None = None
    court_name: str | None = None
    court_hall: str | None = None
    client_name: str | None = None
    client_phone: str | None = Field(default=None, description="E.164")
    client_language: Language = Language.en
    status: str = "active"
    next_date: date | None = Field(
        default=None, description="Date of the next listed hearing, if any."
    )
    next_purpose: str | None = None
    next_item_no: int | None = Field(
        default=None, description="Item number on the cause list for the next hearing."
    )
    last_outcome: Outcome | None = Field(
        default=None, description="Outcome of the most recent saved hearing."
    )


class TaskOut(BaseModel):
    id: UUID
    case_id: UUID
    hearing_entry_id: UUID | None = None
    owner: TaskOwner
    description: str
    due_before: date | None = None
    status: TaskStatus = TaskStatus.open
    case_number: str | None = None
    case_title: str | None = None
    case_next_date: date | None = Field(
        default=None, description="Next hearing of the task's case, for soonest-first ordering."
    )


class TaskPatch(BaseModel):
    status: TaskStatus


class HearingEntryOut(BaseModel):
    """A confirmed hearing as stored."""

    id: UUID
    case_id: UUID
    hearing_date: date
    outcome: Outcome
    next_date: date | None = None
    next_purpose: str | None = None
    directions: list[str] = Field(default_factory=list)
    tasks: list[TaskOut] = Field(default_factory=list)
    input_language: Language = Language.en
    extraction_source: ExtractionSource = ExtractionSource.rules
    confirmed_at: datetime
    client_update_shared: bool = False


class CaseDetail(CaseSummary):
    """A case with its hearing history (newest first) and open tasks."""

    history: list[HearingEntryOut] = Field(default_factory=list)
    open_tasks: list[TaskOut] = Field(default_factory=list)


class CaseCreate(BaseModel):
    """Quick-add. Case number and both parties are required; the rest can be filled later."""

    case_number: str = Field(min_length=1, max_length=100)
    petitioner: str = Field(min_length=1, max_length=300)
    respondent: str = Field(min_length=1, max_length=300)
    category: str | None = Field(default=None, max_length=100)
    court_name: str | None = Field(default=None, max_length=200)
    court_hall: str | None = Field(default=None, max_length=50)
    client_name: str | None = Field(default=None, max_length=200)
    client_phone: str | None = Field(default=None, max_length=20, description="E.164")
    client_language: Language = Language.en
    next_date: date | None = None
    next_item_no: int | None = Field(default=None, ge=1, le=9999)


class Correction(BaseModel):
    """One edit the lawyer made on the confirm card, kept for audit (never shown to clients)."""

    model_config = ConfigDict(populate_by_name=True)

    field: str
    from_: JsonValue = Field(default=None, alias="from")
    to: JsonValue = None
    at: datetime


class ConfirmedTask(BaseModel):
    owner: TaskOwner
    description: str = Field(min_length=1, max_length=1000)


class ConfirmedHearing(BaseModel):
    """What the lawyer confirmed. Mirrors `toConfirmed()` in web/src/features/confirm/draft.ts.

    This is the only payload that ever causes a write in the core flow. `next_date` may be
    omitted only when the case is disposed or the order is reserved.
    """

    case_id: UUID
    hearing_date: date
    outcome: Outcome
    next_date: date | None = None
    next_purpose: str | None = Field(default=None, max_length=300)
    next_item_no: int | None = Field(
        default=None, ge=1, le=9999, description="Cause-list item number, if known."
    )
    directions: list[str] = Field(default_factory=list)
    tasks: list[ConfirmedTask] = Field(default_factory=list)
    raw_transcript: str = Field(min_length=1, max_length=5000)
    input_language: Language = Language.en
    extraction_source: ExtractionSource = ExtractionSource.rules
    corrections: list[Correction] = Field(default_factory=list)

    @model_validator(mode="after")
    def _next_date_unless_closed(self) -> "ConfirmedHearing":
        closed = self.outcome in (Outcome.disposed, Outcome.order_reserved)
        if self.next_date is None and not closed:
            raise ValueError("next_date is required unless the outcome is disposed or reserved")
        return self


class MessageRequest(BaseModel):
    language: Language


class ClientMessageOut(BaseModel):
    """A client update built only from the hearing's confirmed fields. Never sent by us."""

    language: Language
    body: str
    gloss_en: str | None = Field(
        default=None, description="English reading for the lawyer; null when body is English."
    )
    flags: list[str] = Field(default_factory=list)
    source: MessageSource = MessageSource.template


class SharedRequest(BaseModel):
    """The lawyer tapped Share on WhatsApp: the message as it was shared, for the record."""

    language: Language
    body: str = Field(min_length=1, max_length=4000)
    gloss_en: str | None = Field(default=None, max_length=4000)
    source: MessageSource = MessageSource.template


class BriefingItem(BaseModel):
    case_id: UUID
    case_number: str | None
    title: str
    item_no: int | None = Field(default=None, description="Cause-list item number.")
    purpose: str | None = None
    client_name: str | None = None
    open_task_count: int = 0


class BriefingHall(BaseModel):
    court_hall: str | None = Field(description="Null groups cases with no hall on record.")
    court_name: str | None = None
    hearings: list[BriefingItem]


class SpeechRequest(BaseModel):
    """Text to read aloud with the server's voice (one line of the briefing)."""

    text: str = Field(min_length=1, max_length=600)
    language: Language = Language.en


class Briefing(BaseModel):
    """What is listed on a given day, grouped by court hall. Read-only, no advice."""

    for_date: date
    total: int
    halls: list[BriefingHall]


class CorrectRequest(BaseModel):
    """A spoken or typed correction to a draft the lawyer is reviewing. Stateless."""

    draft: HearingDraft
    utterance: str = Field(min_length=1, max_length=1000)
    today: date | None = Field(
        default=None, description="Client's local date; server date if unset."
    )


class SttResult(BaseModel):
    """Batch speech-to-text result for POST /api/stt."""

    text: str
    provider: str


class WorkspaceOut(BaseModel):
    id: UUID
    kind: str = Field(description="demo | real")
    name: str
    ai_consent: bool = Field(
        description="Whether the lawyer allows data to reach AI providers (DPDP consent)."
    )


class WorkspacePatch(BaseModel):
    ai_consent: bool


class Diary(BaseModel):
    """The whole diary in one call: the workspace, every case with its history and open
    tasks (as GET /api/cases/{id} gives them), and every task. Cases soonest first."""

    workspace: WorkspaceOut
    cases: list[CaseDetail]
    tasks: list[TaskOut]
