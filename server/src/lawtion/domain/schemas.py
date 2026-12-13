"""The API contract shared by every workstream.

`HearingDraft` is the hand-off between Intelligence (B) and the PWA client (A).
Change it in its own small PR, regenerate the TS client (`pnpm --dir web gen:api`),
then build against it.
"""

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationInfo,
    field_serializer,
    field_validator,
    model_validator,
)

from lawtion.domain.flags import DraftField, flag_field

MAX_PAISE = 10_000_000_000  # ₹10 crore: far past any district-court fee, catches unit slips
MAX_ALLEGATIONS = 10
Allegation = Annotated[str, Field(max_length=100)]
_PHONE_CHARS = re.compile(r"\+?[\d\s().-]+")
BAD_PHONE = "a phone number is 10 digits (Indian) or +country code and number"


def e164(text: str | None) -> str | None:
    """A typed phone number as we keep it, e.g. "98410 55555" -> "+919841055555". Blank is
    None; anything that isn't clearly a number is refused, never stored as typed."""
    typed = (text or "").strip()
    if not typed:
        return None
    if not _PHONE_CHARS.fullmatch(typed):
        raise ValueError(BAD_PHONE)
    digits = re.sub(r"\D", "", typed)
    if typed.startswith("+"):
        indian = digits.startswith("91")
        if (len(digits) == 12) if indian else (8 <= len(digits) <= 15):
            return f"+{digits}"
    elif len(digits) == 10 and digits[0] in "6789":
        return f"+91{digits}"
    elif len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    elif len(digits) == 11 and digits.startswith("0"):  # a landline with its STD code
        return f"+91{digits[1:]}"
    raise ValueError(BAD_PHONE)


def blank_to_none(text: str | None) -> str | None:
    return (text or "").strip() or None


def tidy_allegations(items: list[str]) -> list[str]:
    """The lawyer's own words, spaces tidied, empty entries dropped."""
    return [tidy for item in items if (tidy := " ".join(item.split()))]


class FieldStatus(StrEnum):
    """How much we trust an extracted value. Drives the confirm-card colours."""

    ok = "ok"  # stated clearly in the transcript
    inferred = "inferred"  # derived (e.g. year assumed) - highlight for review
    ambiguous = "ambiguous"  # conflicting or unclear - lawyer must resolve
    missing = "missing"  # not mentioned


class Language(StrEnum):
    """The language of a client message (and of a hearing draft today)."""

    en = "en"
    ta = "ta"
    hi = "hi"


class InputLanguage(StrEnum):
    """What the lawyer speaks to the mic (D46). Separate from a client's `Language`."""

    en = "en"
    hi = "hi"
    ta = "ta"
    ta_en = "ta_en"  # Tanglish
    hi_en = "hi_en"  # Hinglish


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
    stt_languages: dict[InputLanguage, CapabilityStatus] = Field(
        default_factory=dict,
        description="The speech engine serving each input language. Empty: use `stt`.",
    )
    push: CapabilityStatus = Field(
        default_factory=lambda: CapabilityStatus(provider="webpush", configured=False),
        description="Web push to the lawyer's phone (the 7 pm fee reminder). Needs VAPID keys.",
    )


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
    """One case as shown in lists: enough for the shelf, the cause list and search results.

    Money is integer paise. `billed_paise` is every fee charged so far, `paid_paise` every
    payment, so what the client owes is the difference (`balance_paise`)."""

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
    our_side: "OurSide | None" = Field(default=None, description="Which party is our client.")
    case_type: "CaseType | None" = None
    opposite_party_phone: str | None = Field(
        default=None, description="The other side's own phone, E.164. Never messaged."
    )
    opposite_advocate: str | None = None
    opposite_advocate_phone: str | None = Field(default=None, description="E.164")
    allegations: list[str] = Field(
        default_factory=list, description="What the client alleges, in the lawyer's words."
    )
    advance_paise: int | None = Field(default=None, description="The advance agreed, if any.")
    advance_paid: bool | None = Field(
        default=None,
        description="Whether that advance is on record as paid. Null: no advance agreed.",
    )
    fee: "FeeAgreementOut | None" = Field(
        default=None, description="The fee agreed for this case, if one is on record."
    )
    billed_paise: int = Field(default=0, description="Fees charged so far.")
    paid_paise: int = Field(default=0, description="Payments received so far.")
    balance_paise: int = Field(
        default=0, description="What the client owes: billed minus paid (negative: in credit)."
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


class TaskCreate(BaseModel):
    """A task the lawyer adds by hand, outside a hearing update."""

    case_id: UUID
    owner: TaskOwner
    description: str = Field(min_length=1, max_length=1000)
    due_before: date | None = None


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
    appeared: bool = Field(default=True, description="Whether the lawyer appeared (fee charged).")
    fee: "HearingFee | None" = Field(
        default=None, description="The appearance fee this hearing charged, if any."
    )


class CaseDetail(CaseSummary):
    """A case with its hearing history (newest first), open tasks, other people connected
    to it and its money, newest line first."""

    history: list[HearingEntryOut] = Field(default_factory=list)
    open_tasks: list[TaskOut] = Field(default_factory=list)
    contacts: list["ContactOut"] = Field(default_factory=list)
    ledger: list["LedgerLine"] = Field(default_factory=list)


class CaseCreate(BaseModel):
    """A new case. Both parties are required; the rest, the case number included, can be filled
    later (`PATCH /api/cases/{id}`).

    An advance is recorded as a payment only when `advance_paid` is true: naming an advance
    is not paying it."""

    case_number: str | None = Field(default=None, max_length=100)
    petitioner: str = Field(min_length=1, max_length=300)
    respondent: str = Field(min_length=1, max_length=300)
    category: str | None = Field(default=None, max_length=100)
    court_name: str | None = Field(default=None, max_length=200)
    court_hall: str | None = Field(default=None, max_length=50)
    client_name: str | None = Field(default=None, max_length=200)
    client_phone: str | None = Field(default=None, max_length=24, description="E.164")
    client_language: Language = Language.en
    next_date: date | None = None
    next_item_no: int | None = Field(default=None, ge=1, le=9999)
    our_side: "OurSide | None" = None
    case_type: "CaseType | None" = None
    opposite_party_phone: str | None = Field(default=None, max_length=24, description="E.164")
    opposite_advocate: str | None = Field(default=None, max_length=200)
    opposite_advocate_phone: str | None = Field(default=None, max_length=24, description="E.164")
    allegations: list[Allegation] = Field(default_factory=list, max_length=MAX_ALLEGATIONS)
    fee: "FeeAgreementIn | None" = None
    advance_paise: int | None = Field(default=None, gt=0, le=MAX_PAISE)
    advance_paid: bool = False
    advance_method: "PaymentMethod | None" = None
    contacts: list["ContactIn"] = Field(default_factory=list, max_length=20)

    @field_validator(
        "case_number", "category", "court_name", "court_hall", "client_name", "opposite_advocate"
    )
    @classmethod
    def _blank_is_none(cls, v: str | None) -> str | None:
        return blank_to_none(v)

    @field_validator("client_phone", "opposite_party_phone", "opposite_advocate_phone")
    @classmethod
    def _phones(cls, v: str | None) -> str | None:
        return e164(v)

    @field_validator("allegations")
    @classmethod
    def _tidy(cls, v: list[str]) -> list[str]:
        return tidy_allegations(v)

    @model_validator(mode="after")
    def _paid_advance_has_amount(self) -> "CaseCreate":
        if self.advance_paid and self.advance_paise is None:
            raise ValueError("advance_paise is required when the advance is paid")
        return self


class CasePatch(BaseModel):
    """Details added or corrected after filing. Only the fields sent change; null or "" clears
    one (an empty list clears the allegations). Each change is kept in the case's history.

    The client's name, phone and language belong to the person, so a change shows on every case
    of that client; on a case with no client, sending `client_name` adds them. A party's name can
    be corrected, never cleared, and renames the case. The fee is not edited here
    (`PUT /api/cases/{id}/fee`)."""

    model_config = ConfigDict(extra="forbid")  # a misspelt field must not look like a save

    case_number: str | None = Field(default=None, max_length=100)
    petitioner: str | None = Field(default=None, max_length=300, description="Cannot be cleared.")
    respondent: str | None = Field(default=None, max_length=300, description="Cannot be cleared.")
    category: str | None = Field(default=None, max_length=100)
    court_name: str | None = Field(default=None, max_length=200)
    court_hall: str | None = Field(default=None, max_length=50)
    next_date: date | None = Field(
        default=None, description="Moving it drops the old cause-list item number."
    )
    client_name: str | None = Field(default=None, max_length=200)
    client_phone: str | None = Field(default=None, max_length=24, description="E.164")
    client_language: Language | None = Field(default=None, description="Cannot be cleared.")
    opposite_party_phone: str | None = Field(default=None, max_length=24, description="E.164")
    opposite_advocate: str | None = Field(default=None, max_length=200)
    opposite_advocate_phone: str | None = Field(default=None, max_length=24, description="E.164")
    allegations: list[Allegation] | None = Field(default=None, max_length=MAX_ALLEGATIONS)
    our_side: "OurSide | None" = None
    case_type: "CaseType | None" = None
    advance_paise: int | None = Field(
        default=None, gt=0, le=MAX_PAISE, description="The advance agreed; not a payment."
    )
    contact: "ContactPatch | None" = Field(
        default=None, description="One other person on the case, corrected."
    )

    @field_validator(
        "case_number",
        "petitioner",
        "respondent",
        "category",
        "court_name",
        "court_hall",
        "client_name",
        "opposite_advocate",
    )
    @classmethod
    def _blank_is_none(cls, v: str | None) -> str | None:
        return blank_to_none(v)

    @field_validator("client_phone", "opposite_party_phone", "opposite_advocate_phone")
    @classmethod
    def _phones(cls, v: str | None) -> str | None:
        return e164(v)

    @field_validator("allegations")
    @classmethod
    def _tidy(cls, v: list[str] | None) -> list[str]:
        return tidy_allegations(v or [])

    @model_validator(mode="after")
    def _never_cleared(self) -> "CasePatch":
        for name in ("petitioner", "respondent", "client_language", "contact"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be cleared")
        return self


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
    appeared: bool = Field(
        default=True,
        description="The lawyer appeared: the case's per-appearance fee is charged. False on "
        "a day they did not (a boycott, a proxy): nothing is charged.",
    )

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


# --------------------------------------------------------------------------------------
# The one mic (ARCHITECTURE §8, §9): POST /api/understand and the /ws/stt events.
# Everything here is unsaved. Money is integer paise. Unknown values stay `missing` or
# `ambiguous`, never guessed.
# --------------------------------------------------------------------------------------


class Intent(StrEnum):
    new_case = "new_case"
    hearing_update = "hearing_update"
    payment = "payment"
    question = "question"
    case_edit = "case_edit"  # change one detail of a case already in the diary (D62)
    unclear = "unclear"


class UnderstandSource(StrEnum):
    """What decided the intent."""

    rules = "rules"
    model = "model"
    llm = "llm"


class CaseType(StrEnum):
    criminal = "criminal"
    civil = "civil"
    family = "family"


class OurSide(StrEnum):
    petitioner = "petitioner"
    respondent = "respondent"
    complainant = "complainant"
    accused = "accused"
    other = "other"


class CaseStage(StrEnum):
    """One stage list for all case types (§13.4)."""

    pre_filing = "pre_filing"
    filed = "filed"
    notice = "notice"
    pleadings = "pleadings"
    evidence = "evidence"
    arguments = "arguments"
    orders = "orders"
    disposed = "disposed"
    execution = "execution"
    appeal = "appeal"


class FeeKind(StrEnum):
    """No contingency kind: Bar Council rules ban success fees."""

    per_appearance = "per_appearance"
    per_stage = "per_stage"
    fixed = "fixed"


class AdvanceStatus(StrEnum):
    """Whether an advance has changed hands. Naming an advance is not paying it."""

    paid = "paid"
    not_paid = "not_paid"
    not_said = "not_said"  # shown flagged; never taken as paid


class ContactRole(StrEnum):
    family = "family"
    surety = "surety"
    witness = "witness"
    other = "other"


class PaymentMethod(StrEnum):
    cash = "cash"
    upi = "upi"
    bank = "bank"
    cheque = "cheque"
    other = "other"


class FeeInstalmentDraft(BaseModel):
    due_at_stage: Extracted[CaseStage] = Field(
        default_factory=Extracted[CaseStage],
        description="The stage it falls due at. Status ok with a null value: due now, at intake.",
    )
    amount_paise: Extracted[int] = Field(default_factory=Extracted[int])


class FeeAgreementDraft(BaseModel):
    kind: Extracted[FeeKind] = Field(default_factory=Extracted[FeeKind])
    appearance_fee_paise: Extracted[int] = Field(default_factory=Extracted[int])
    total_paise: Extracted[int] = Field(default_factory=Extracted[int])
    instalments: list[FeeInstalmentDraft] = Field(default_factory=list)


class ContactDraft(BaseModel):
    """Someone else connected to the case: family, surety, witness."""

    name: Extracted[str] = Field(default_factory=Extracted[str])
    role: Extracted[ContactRole] = Field(default_factory=Extracted[ContactRole])
    relation: Extracted[str] = Field(default_factory=Extracted[str])
    phone: Extracted[str] = Field(default_factory=Extracted[str])


class NewCaseDraft(BaseModel):
    """Unsaved intake after meeting a client."""

    transcript: str
    input_language: InputLanguage = InputLanguage.en
    petitioner: Extracted[str] = Field(default_factory=Extracted[str])
    respondent: Extracted[str] = Field(default_factory=Extracted[str])
    our_side: Extracted[OurSide] = Field(default_factory=Extracted[OurSide])
    client_name: Extracted[str] = Field(default_factory=Extracted[str])
    client_phone: Extracted[str] = Field(default_factory=Extracted[str], description="E.164")
    client_language: Extracted[Language] = Field(default_factory=Extracted[Language])
    case_type: Extracted[CaseType] = Field(default_factory=Extracted[CaseType])
    category: Extracted[str] = Field(default_factory=Extracted[str])
    court_name: Extracted[str] = Field(default_factory=Extracted[str])
    court_hall: Extracted[str] = Field(default_factory=Extracted[str])
    case_number: Extracted[str] = Field(default_factory=Extracted[str])
    next_date: Extracted[date] = Field(default_factory=Extracted[date])
    opposite_party_phone: Extracted[str] = Field(
        default_factory=Extracted[str], description="The other side's own phone, E.164."
    )
    opposite_advocate: Extracted[str] = Field(default_factory=Extracted[str])
    opposite_advocate_phone: Extracted[str] = Field(
        default_factory=Extracted[str], description="E.164"
    )
    allegations: Extracted[list[str]] = Field(
        default_factory=Extracted[list[str]],
        description="What the client alleges, in the lawyer's words.",
    )
    fee: FeeAgreementDraft = Field(default_factory=FeeAgreementDraft)
    advance_paise: Extracted[int] = Field(
        default_factory=Extracted[int], description="The advance named, whether or not it is paid."
    )
    advance_status: Extracted[AdvanceStatus] = Field(
        default_factory=Extracted[AdvanceStatus],
        description="Paid only when the lawyer said so. `not_said` is ambiguous, for them to set.",
    )
    contacts: list[ContactDraft] = Field(default_factory=list)


class PaymentDraft(BaseModel):
    """Unsaved "Murugan paid 2,000 by UPI". A payment belongs to one case."""

    transcript: str
    input_language: InputLanguage = InputLanguage.en
    client_name: Extracted[str] = Field(
        default_factory=Extracted[str], description="The name as the lawyer said it."
    )
    case_match: CaseMatch = Field(default_factory=CaseMatch)
    amount_paise: Extracted[int] = Field(default_factory=Extracted[int])
    method: Extracted[PaymentMethod] = Field(default_factory=Extracted[PaymentMethod])
    occurred_on: Extracted[date] = Field(
        default_factory=Extracted[date], description="Today (inferred) unless a day was said."
    )
    note: Extracted[str] = Field(default_factory=Extracted[str])


class CaseEditField(StrEnum):
    """What the mic can change on a case: the same names as `CasePatch` (D62)."""

    client_name = "client_name"
    client_phone = "client_phone"
    petitioner = "petitioner"
    respondent = "respondent"
    opposite_party_phone = "opposite_party_phone"
    opposite_advocate = "opposite_advocate"
    opposite_advocate_phone = "opposite_advocate_phone"
    court_name = "court_name"
    court_hall = "court_hall"
    case_number = "case_number"
    # Money: saved through `PUT /api/cases/{id}/fee` (the fees) or `PATCH` (the advance).
    appearance_fee = "appearance_fee"
    total_fee = "total_fee"
    advance = "advance"


class CaseEditDraft(BaseModel):
    """Unsaved "change the other side's name in Murugan's case from Selvam to Ravi" (D62).

    Saved only by the lawyer's tap, as `PATCH /api/cases/{case_id}` with `{field: new_value}`,
    which keeps the old value in the case's history. Never saved from here."""

    transcript: str
    input_language: InputLanguage = InputLanguage.en
    case_match: CaseMatch = Field(default_factory=CaseMatch)
    field: Extracted[CaseEditField] = Field(
        default_factory=Extracted[CaseEditField],
        description="What to change. 'The other side' is resolved to petitioner or respondent "
        "from the matched case.",
    )
    new_value: Extracted[str] = Field(
        default_factory=Extracted[str], description="As said; phone numbers in E.164."
    )
    said_old_value: Extracted[str] = Field(
        default_factory=Extracted[str],
        description='What the lawyer said it was ("from Selvam"), if they did.',
    )
    new_amount_paise: Extracted[int] = Field(
        default_factory=Extracted[int],
        description="For a fee or the advance: the new amount in paise (`new_value` shows it).",
    )
    current_value: str | None = Field(
        default=None, description="The diary's value now, for the matched case."
    )


class QueryType(StrEnum):
    """The only questions the mic answers (§9). The AI never queries the database."""

    day_schedule = "day_schedule"
    next_date = "next_date"
    case_status = "case_status"
    money_owed = "money_owed"
    earnings = "earnings"
    tasks_due = "tasks_due"
    lapsed_cases = "lapsed_cases"
    unknown = "unknown"
    advice = "advice"  # refused: we are not an AI lawyer


class EarningsPeriod(StrEnum):
    today = "today"
    this_week = "this_week"
    this_month = "this_month"
    last_month = "last_month"
    this_year = "this_year"  # Indian financial year, 1 April to 31 March


class QuestionPlan(BaseModel):
    """A question mapped to a fixed query and its parameters. Nothing to confirm."""

    query_type: QueryType
    day: Extracted[date] = Field(default_factory=Extracted[date])
    name: Extracted[str] = Field(
        default_factory=Extracted[str],
        description="The person or case asked about, as said. Missing: all of them.",
    )
    case_match: CaseMatch = Field(default_factory=CaseMatch)
    period: Extracted[EarningsPeriod] = Field(default_factory=Extracted[EarningsPeriod])
    date_from: Extracted[date] = Field(default_factory=Extracted[date])
    date_to: Extracted[date] = Field(default_factory=Extracted[date])
    owner: Extracted[TaskOwner] = Field(default_factory=Extracted[TaskOwner])
    asked_about: CaseEditField | None = Field(
        default=None,
        description="For `case_status`: the one detail of the case asked about (its fee, "
        "court, hall…). Null: how the case stands.",
    )


class AnswerItem(BaseModel):
    """One diary row behind an answer."""

    title: str
    detail: str | None = None
    case_id: UUID | None = None
    on_date: date | None = None
    amount_paise: int | None = None


class Answer(BaseModel):
    """Built only from the lawyer's own diary rows. Never stored."""

    answer_text: str
    items: list[AnswerItem] = Field(default_factory=list)
    speech_lang: Language = Language.en


_DRAFT_FOR: dict[Intent, type[BaseModel]] = {
    Intent.new_case: NewCaseDraft,
    Intent.hearing_update: HearingDraft,
    Intent.payment: PaymentDraft,
}


class UnderstandChoice(BaseModel):
    """One of the two "which did you mean?" buttons, with its card ready to show."""

    intent: Intent = Field(description="new_case, hearing_update or payment.")
    label: str
    draft: NewCaseDraft | HearingDraft | PaymentDraft = Field(
        description="The draft model that goes with `intent`."
    )

    @field_validator("draft", mode="before")
    @classmethod
    def _parse_by_intent(cls, value: object, info: ValidationInfo) -> object:
        # The three drafts overlap, so the union alone could pick the wrong one.
        model = _DRAFT_FOR.get(info.data["intent"]) if "intent" in info.data else None
        return model.model_validate(value) if model and isinstance(value, dict) else value

    @model_validator(mode="after")
    def _draft_matches_intent(self) -> "UnderstandChoice":
        model = _DRAFT_FOR.get(self.intent)
        if model is None or not isinstance(self.draft, model):
            raise ValueError(f"a {self.intent.value} choice cannot carry this draft")
        return self


class UnderstandContext(BaseModel):
    case_id: UUID | None = Field(default=None, description="The case the mic was opened from.")
    screen: str | None = Field(
        default=None,
        max_length=50,
        description=(
            "The card the words were said on. `new_case` or `payment`: more details for that "
            "card (the client sends its earlier words with the new ones), read as that intent."
        ),
    )


class UnderstandRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=5000)
    input_language: InputLanguage = InputLanguage.en
    today: date | None = Field(
        default=None, description="Client's local date; today in India if unset."
    )
    context: UnderstandContext | None = None


class UnderstandResult(BaseModel):
    """What the mic understood. Only the field for `intent` is filled; never saved."""

    intent: Intent
    confidence: float = Field(ge=0, le=1)
    source: UnderstandSource = UnderstandSource.rules
    choices: list[UnderstandChoice] = Field(
        default_factory=list, description="Filled when `intent` is unclear."
    )
    new_case: NewCaseDraft | None = None
    hearing: HearingDraft | None = None
    payment: PaymentDraft | None = None
    case_edit: CaseEditDraft | None = None
    question: QuestionPlan | None = None
    answer: Answer | None = None
    flags: list[str] = Field(default_factory=list, description="Human-readable warnings.")
    ai_pending: bool = Field(
        default=False, description="An AI check is still running: a `patch` may follow."
    )
    timings_ms: dict[str, float] = Field(
        default_factory=dict, description="Duration of each engine stage."
    )


# Server events on /ws/stt after `final` (§7.2). Not part of any HTTP route: main.py adds
# them to the OpenAPI components so the web client gets their types.


class PreviewEvent(BaseModel):
    """From the text so far, before the lawyer stops. A later preview replaces it."""

    type: Literal["preview"] = "preview"
    result: UnderstandResult


class UnderstoodEvent(BaseModel):
    """Once, right after `final`: the same body as POST /api/understand."""

    type: Literal["understood"] = "understood"
    result: UnderstandResult


class PatchEvent(BaseModel):
    """At most once, when the AI check changed fields."""

    type: Literal["patch"] = "patch"
    changed: dict[str, JsonValue] = Field(
        description="The draft's changed fields by name, with their new values."
    )
    result: UnderstandResult


# --------------------------------------------------------------------------------------
# Money (ARCHITECTURE §10): your diary is your bill. Integer paise, one append-only line per
# rupee movement: charges positive, payments negative. Nothing here moves money; the lawyer
# records what happened.
# --------------------------------------------------------------------------------------


class LedgerKind(StrEnum):
    appearance_fee = "appearance_fee"
    stage_fee = "stage_fee"
    fixed_fee = "fixed_fee"
    payment = "payment"
    write_off = "write_off"
    reversal = "reversal"


class _FeeTerms(BaseModel):
    """`kind` decides what is charged; an amount said besides it ("40,000 in all, 1,500 each
    hearing") is kept but charges nothing."""

    kind: FeeKind | None = Field(
        default=None, description="Null: not clear yet how it is charged, so nothing is."
    )
    appearance_fee_paise: int | None = Field(default=None, gt=0, le=MAX_PAISE)
    total_paise: int | None = Field(default=None, gt=0, le=MAX_PAISE)


class FeeAgreementIn(_FeeTerms):
    """The fee agreed for a case. Per appearance: charged on the case's bill each time the
    lawyer appears. Fixed and per stage: recorded with the case; their bill lines come with
    stage tracking (only appearances are charged so far). An amount with no kind is kept as
    said and charges nothing.

    The new-case card offers two of the three: "Variable" is `per_appearance` with the amount
    in `appearance_fee_paise`, "Fixed" is `fixed` with the amount in `total_paise`."""

    @model_validator(mode="after")
    def _amount_for_kind(self) -> "FeeAgreementIn":
        if self.kind is FeeKind.per_appearance and self.appearance_fee_paise is None:
            raise ValueError("a per-appearance fee needs appearance_fee_paise")
        if self.kind in (FeeKind.fixed, FeeKind.per_stage) and self.total_paise is None:
            raise ValueError("a fixed or per-stage fee needs total_paise")
        if self.appearance_fee_paise is None and self.total_paise is None:
            raise ValueError("a fee needs an amount")
        return self


class FeeAgreementOut(_FeeTerms):
    advance_paise: int | None = Field(default=None, description="The advance agreed, if any.")
    effective_from: date


class HearingFee(BaseModel):
    """The appearance fee one hearing charged, and whether it has been paid."""

    amount_paise: int
    paid: bool = Field(description="A payment for this hearing is on record.")
    receipt_no: int | None = None


class _Contact(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    role: ContactRole = ContactRole.other
    relation: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=24, description="E.164")


class ContactIn(_Contact):
    """Someone else connected to the case: family, surety, witness. A phone can come before
    the name ("his brother's number is…"), but one of them is needed."""

    @field_validator("name", "relation")
    @classmethod
    def _blank_is_none(cls, v: str | None) -> str | None:
        return blank_to_none(v)

    @field_validator("phone")
    @classmethod
    def _e164(cls, v: str | None) -> str | None:
        return e164(v)

    @model_validator(mode="after")
    def _someone(self) -> "ContactIn":
        if self.name is None and self.phone is None:
            raise ValueError("a contact needs a name or a phone")
        return self


class ContactPatch(ContactIn):
    """Someone already on the case, as they should now read."""

    id: UUID


class ContactOut(_Contact):
    """Someone else connected to the case, as saved (not re-validated on the way out)."""

    id: UUID


class LedgerLine(BaseModel):
    """One line of a case's money: a fee charged (positive) or a payment (negative)."""

    id: UUID
    kind: LedgerKind
    amount_paise: int = Field(description="Signed: charges positive, payments negative.")
    occurred_on: date
    method: PaymentMethod | None = None
    receipt_no: int | None = None
    hearing_entry_id: UUID | None = None
    note: str | None = None


class PaymentCreate(BaseModel):
    """A payment the lawyer confirmed (the payment card, or "yes, paid" after a hearing).

    `action_id` is made by the phone when the card opens: a retry with the same id returns
    the payment already saved instead of saving it twice."""

    case_id: UUID
    amount_paise: int = Field(gt=0, le=MAX_PAISE)
    method: PaymentMethod = PaymentMethod.cash
    occurred_on: date | None = Field(default=None, description="Today in India if unset.")
    hearing_entry_id: UUID | None = Field(
        default=None, description="The hearing whose fee this pays, if it is for one."
    )
    note: str | None = Field(default=None, max_length=300)
    action_id: UUID | None = None


class HearingPayment(BaseModel):
    """ "Yes, paid": the client paid this hearing's appearance fee in full."""

    method: PaymentMethod = PaymentMethod.cash
    action_id: UUID | None = None


class PaymentOut(BaseModel):
    id: UUID
    case_id: UUID
    amount_paise: int = Field(description="Positive: what was received.")
    method: PaymentMethod
    occurred_on: date
    receipt_no: int
    hearing_entry_id: UUID | None = None
    note: str | None = None
    recorded_at: datetime


class FeeReminderRequest(BaseModel):
    language: Language


# --------------------------------------------------------------------------------------
# Push to the lawyer's own phone (ARCHITECTURE §12). Only the 7 pm fee reminder so far.
# --------------------------------------------------------------------------------------

# Hosts of the browsers' own push services. A subscription anywhere else is refused, so the
# server never POSTs to an address a client made up.
PUSH_HOSTS = (
    "fcm.googleapis.com",  # Chrome, Edge on Android, Samsung Internet
    "android.googleapis.com",
    "push.services.mozilla.com",  # Firefox
    "push.apple.com",  # Safari, installed iOS apps (web.push.apple.com)
    "notify.windows.com",  # Edge on Windows
)


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class PushSubscriptionIn(BaseModel):
    """`PushSubscription.toJSON()` from the browser, plus a label for Settings."""

    endpoint: str = Field(max_length=1000)
    keys: PushKeys
    device_label: str | None = Field(default=None, max_length=80)

    @field_validator("endpoint")
    @classmethod
    def _push_service_only(cls, v: str) -> str:
        url = urlsplit(v)
        host = (url.hostname or "").lower()
        if url.scheme != "https" or not any(
            host == h or host.endswith("." + h) for h in PUSH_HOSTS
        ):
            raise ValueError("not a browser push service address")
        return v


class PushSubscriptionDelete(BaseModel):
    endpoint: str = Field(max_length=1000)


class PushPublicKey(BaseModel):
    """The VAPID public key for `pushManager.subscribe`, or null when push is not set up."""

    public_key: str | None


class PushTestOut(BaseModel):
    """How many of this diary's phones the push service accepted the message for."""

    sent: int


CaseSummary.model_rebuild()
HearingEntryOut.model_rebuild()
CaseDetail.model_rebuild()
CaseCreate.model_rebuild()
