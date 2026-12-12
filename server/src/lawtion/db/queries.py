"""Workspace-scoped data access. Every query here filters by `workspace_id`.

Routes never touch models directly: they call these functions with the workspace they
resolved from the session cookie. Writes commit once at the end, so each is one transaction.
`POST /api/hearings` (`save_hearing`) is the only write in the core flow.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from pydantic_core import to_jsonable_python
from sqlalchemy import ColumnElement, Select, and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from lawtion.db.models import (
    Case,
    CaseContact,
    Client,
    ClientMessage,
    FeeAgreement,
    HearingEntry,
    LedgerEntry,
    Task,
    Workspace,
)
from lawtion.domain.schemas import (
    CaseCreate,
    CaseDetail,
    CasePatch,
    CaseSummary,
    ConfirmedHearing,
    ContactOut,
    Diary,
    FeeAgreementIn,
    FeeAgreementOut,
    FeeKind,
    HearingEntryOut,
    HearingFee,
    HearingPayment,
    Language,
    LedgerKind,
    LedgerLine,
    PaymentCreate,
    PaymentMethod,
    PaymentOut,
    SharedRequest,
    TaskCreate,
    TaskOut,
    TaskOwner,
    TaskStatus,
    WorkspaceOut,
)
from lawtion.matching import CaseRecord, normalise_case_number

DEMO_TTL_DAYS = 7

# The lawyers are in India (no daylight saving): "today" is the date in IST, whatever
# timezone the server runs in.
IST = timezone(timedelta(hours=5, minutes=30))
CHARGES = (LedgerKind.appearance_fee, LedgerKind.stage_fee, LedgerKind.fixed_fee)
ADVANCE_NOTE = "Advance"  # the payment that says an agreed advance has been paid


def today_ist() -> date:
    return datetime.now(UTC).astimezone(IST).date()


class NoFeeError(Exception):
    """The hearing charged no fee, so there is nothing to pay for it."""


class WrongCaseError(Exception):
    """A payment names a hearing of another case."""


@dataclass
class CaseExtras:
    """What a case shows beyond its own row: its fee, money, contacts and hearing fees."""

    fee: FeeAgreementOut | None = None
    billed_paise: int = 0
    paid_paise: int = 0
    balance_paise: int = 0
    advance_paid: bool = False
    contacts: list[ContactOut] = field(default_factory=list)
    ledger: list[LedgerLine] = field(default_factory=list)
    hearing_fees: dict[UUID, HearingFee] = field(default_factory=dict)


# --- row -> schema -----------------------------------------------------------------------


def case_summary(c: Case, extras: CaseExtras | None = None) -> CaseSummary:
    client = c.client
    x = extras or CaseExtras()
    return CaseSummary(
        id=c.id,
        case_number=c.case_number,
        title=c.title,
        petitioner=c.petitioner,
        respondent=c.respondent,
        category=c.category,
        court_name=c.court_name,
        court_hall=c.court_hall,
        client_name=client.name if client else None,
        client_phone=client.phone_e164 if client else None,
        client_language=client.preferred_language if client else Language.en,
        status=c.status,
        next_date=c.next_date,
        next_purpose=c.next_purpose,
        next_item_no=c.next_item_no,
        last_outcome=c.last_outcome,
        our_side=c.our_side,
        case_type=c.case_type,
        opposite_party_phone=c.opposite_party_phone,
        opposite_advocate=c.opposite_advocate,
        opposite_advocate_phone=c.opposite_advocate_phone,
        allegations=list(c.allegations),
        advance_paise=c.advance_paise,
        advance_paid=None if c.advance_paise is None else x.advance_paid,
        fee=x.fee,
        billed_paise=x.billed_paise,
        paid_paise=x.paid_paise,
        balance_paise=x.balance_paise,
    )


def task_out(t: Task, c: Case) -> TaskOut:
    return TaskOut(
        id=t.id,
        case_id=t.case_id,
        hearing_entry_id=t.hearing_entry_id,
        owner=t.owner,
        description=t.description,
        due_before=t.due_before,
        status=TaskStatus(t.status),
        case_number=c.case_number,
        case_title=c.title,
        case_next_date=c.next_date,
    )


def hearing_out(
    h: HearingEntry, case: Case, *, shared: bool, fee: HearingFee | None = None
) -> HearingEntryOut:
    return HearingEntryOut(
        id=h.id,
        case_id=h.case_id,
        hearing_date=h.hearing_date,
        outcome=h.outcome,
        next_date=h.next_date,
        next_purpose=h.next_purpose,
        directions=list(h.directions),
        tasks=[task_out(t, case) for t in h.tasks],
        input_language=h.input_language,
        extraction_source=h.extraction_source,
        confirmed_at=h.confirmed_at,
        client_update_shared=shared,
        appeared=h.appeared,
        fee=fee,
    )


def fee_out(f: FeeAgreement) -> FeeAgreementOut:
    return FeeAgreementOut(
        kind=f.kind,
        appearance_fee_paise=f.appearance_fee_paise,
        total_paise=f.total_paise,
        advance_paise=f.advance_paise,
        effective_from=f.effective_from,
    )


def ledger_line(e: LedgerEntry) -> LedgerLine:
    return LedgerLine(
        id=e.id,
        kind=e.kind,
        amount_paise=e.amount_paise,
        occurred_on=e.occurred_on,
        method=e.method,
        receipt_no=e.receipt_no,
        hearing_entry_id=e.hearing_entry_id,
        note=e.note,
    )


def payment_out(e: LedgerEntry) -> PaymentOut:
    assert e.receipt_no is not None
    assert e.method is not None
    return PaymentOut(
        id=e.id,
        case_id=e.case_id,
        amount_paise=-e.amount_paise,
        method=e.method,
        occurred_on=e.occurred_on,
        receipt_no=e.receipt_no,
        hearing_entry_id=e.hearing_entry_id,
        note=e.note,
        recorded_at=e.recorded_at,
    )


async def case_extras(
    session: AsyncSession, workspace_id: UUID, case_ids: Iterable[UUID]
) -> dict[UUID, CaseExtras]:
    """Fees, money, contacts and per-hearing fees for these cases: three queries in all."""
    ids = list(case_ids)
    out = {i: CaseExtras() for i in ids}
    if not ids:
        return out
    fees = await session.execute(
        select(FeeAgreement).where(
            FeeAgreement.workspace_id == workspace_id,
            FeeAgreement.case_id.in_(ids),
            FeeAgreement.superseded_at.is_(None),
        )
    )
    for f in fees.scalars():
        out[f.case_id].fee = fee_out(f)
    lines = await session.execute(
        select(LedgerEntry)
        .where(LedgerEntry.workspace_id == workspace_id, LedgerEntry.case_id.in_(ids))
        .order_by(LedgerEntry.occurred_on.desc(), LedgerEntry.recorded_at.desc())
    )
    paid_for: dict[UUID, tuple[int, int | None]] = {}  # hearing -> (paid so far, last receipt)
    charged: dict[UUID, tuple[UUID, int]] = {}  # hearing -> (case, fee)
    for e in lines.scalars():
        x = out[e.case_id]
        x.ledger.append(ledger_line(e))
        x.balance_paise += e.amount_paise
        if e.kind in CHARGES:
            x.billed_paise += e.amount_paise
        elif e.kind is LedgerKind.payment:
            x.paid_paise -= e.amount_paise
            x.advance_paid = x.advance_paid or e.note == ADVANCE_NOTE
        if e.hearing_entry_id is None:
            continue
        if e.kind is LedgerKind.appearance_fee:
            charged[e.hearing_entry_id] = (e.case_id, e.amount_paise)
        elif e.kind is LedgerKind.payment:
            paid, receipt = paid_for.get(e.hearing_entry_id, (0, None))
            # Newest first: the first receipt seen is the latest one.
            paid_for[e.hearing_entry_id] = (paid - e.amount_paise, receipt or e.receipt_no)
    for hearing_id, (case_id, amount) in charged.items():
        paid, receipt = paid_for.get(hearing_id, (0, None))
        out[case_id].hearing_fees[hearing_id] = HearingFee(
            amount_paise=amount, paid=paid >= amount, receipt_no=receipt
        )
    contacts = await session.execute(
        select(CaseContact)
        .where(CaseContact.workspace_id == workspace_id, CaseContact.case_id.in_(ids))
        .options(joinedload(CaseContact.client))
        .order_by(CaseContact.created_at)
    )
    for c in contacts.scalars():
        out[c.case_id].contacts.append(
            ContactOut(
                id=c.id,
                name=c.client.name,
                role=c.role,
                relation=c.relation,
                phone=c.client.phone_e164,
            )
        )
    return out


# --- workspace ---------------------------------------------------------------------------


async def get_workspace(session: AsyncSession, workspace_id: UUID) -> Workspace | None:
    return await session.get(Workspace, workspace_id)


async def delete_workspace(session: AsyncSession, workspace_id: UUID) -> None:
    """Delete the workspace; every table's FK cascades, so all of its data goes with it."""
    await session.execute(delete(Workspace).where(Workspace.id == workspace_id))
    await session.commit()


async def purge_old_demos(session: AsyncSession) -> None:
    """Demo workspaces are throwaway: drop the ones older than their cookie lives."""
    cutoff = func.now() - func.make_interval(0, 0, 0, DEMO_TTL_DAYS)
    await session.execute(
        delete(Workspace).where(Workspace.kind == "demo", Workspace.created_at < cutoff)
    )


# --- cases -------------------------------------------------------------------------------

_SEARCH_FIELDS = (
    Case.case_number,
    Case.petitioner,
    Case.respondent,
    Client.name,
    Case.court_hall,
    Case.category,
    Case.court_name,
)
_WORD = re.compile(r"[^\W_]+")
_ORDER = (Case.next_date.asc().nulls_last(), Case.title.asc())


def _cases(workspace_id: UUID) -> Select[Any]:
    return (
        select(Case)
        .outerjoin(Client, Case.client_id == Client.id)
        .options(joinedload(Case.client))
        .where(Case.workspace_id == workspace_id)
    )


def _word_match(word: str) -> ColumnElement[bool]:
    """A query word starts a word in the case, or ("os") sits inside the case number."""
    starts = func.concat_ws(" ", *_SEARCH_FIELDS).op("~*")(r"\m" + word)
    if not word.isalpha():
        return starts
    number = func.regexp_replace(func.lower(Case.case_number), "[^a-z0-9]", "", "g")
    return or_(starts, number.contains(word, autoescape=True))


async def search_cases(
    session: AsyncSession, workspace_id: UUID, q: str | None
) -> list[CaseSummary]:
    """Soonest next hearing first. `q` narrows by number, parties, client, hall, category.

    Typed the way lawyers type ("412/2025", "os 412", "hall 4"); when nothing matches
    exactly, pg_trgm word similarity forgives typos ("rameshh").
    """
    stmt = _cases(workspace_id)
    words = _WORD.findall(q.lower()) if q else []
    if words:
        strict = await session.execute(
            stmt.where(and_(*[_word_match(w) for w in words])).order_by(*_ORDER)
        )
        found = list(strict.unique().scalars())
        if found or not q:
            return await _summaries(session, workspace_id, found)
        # Every word must be close to something in the parties, title or client name.
        names = func.lower(
            func.concat_ws(" ", Case.title, Case.petitioner, Case.respondent, Client.name)
        )
        scores = [func.word_similarity(w, names) for w in words]
        total = scores[0]
        for sc in scores[1:]:
            total = total + sc
        fuzzy = await session.execute(
            stmt.where(and_(*[sc >= 0.5 for sc in scores])).order_by(total.desc(), *_ORDER)
        )
        return await _summaries(session, workspace_id, list(fuzzy.unique().scalars()))
    result = await session.execute(stmt.order_by(*_ORDER))
    return await _summaries(session, workspace_id, list(result.unique().scalars()))


async def _summaries(
    session: AsyncSession, workspace_id: UUID, cases: list[Case]
) -> list[CaseSummary]:
    extras = await case_extras(session, workspace_id, [c.id for c in cases])
    return [case_summary(c, extras[c.id]) for c in cases]


async def case_records(session: AsyncSession, workspace_id: UUID) -> list[CaseRecord]:
    """What case matching needs, for `/api/drafts/extract`."""
    rows = await session.execute(
        select(Case.id, Case.title, Case.petitioner, Case.respondent, Case.case_number).where(
            Case.workspace_id == workspace_id
        )
    )
    return [
        CaseRecord(id=i, title=t, petitioner=p, respondent=r, case_number=n)
        for i, t, p, r, n in rows.all()
    ]


async def _shared_hearing_ids(session: AsyncSession, workspace_id: UUID) -> set[UUID]:
    rows = await session.execute(
        select(ClientMessage.hearing_entry_id).where(
            ClientMessage.workspace_id == workspace_id, ClientMessage.shared_at.is_not(None)
        )
    )
    return set(rows.scalars())


async def get_case_detail(
    session: AsyncSession, workspace_id: UUID, case_id: UUID
) -> CaseDetail | None:
    result = await session.execute(_cases(workspace_id).where(Case.id == case_id))
    case = result.unique().scalar_one_or_none()
    if case is None:
        return None
    hearings = await session.execute(
        select(HearingEntry)
        .where(HearingEntry.workspace_id == workspace_id, HearingEntry.case_id == case_id)
        .options(selectinload(HearingEntry.tasks))
        .order_by(HearingEntry.hearing_date.desc(), HearingEntry.confirmed_at.desc())
    )
    shared = await _shared_hearing_ids(session, workspace_id)
    open_tasks = await list_tasks(session, workspace_id, status=TaskStatus.open, case_id=case_id)
    x = (await case_extras(session, workspace_id, [case.id]))[case.id]
    return _detail(case, x, list(hearings.scalars()), shared, open_tasks)


def _detail(
    case: Case,
    x: CaseExtras,
    hearings: list[HearingEntry],
    shared: set[UUID],
    open_tasks: list[TaskOut],
) -> CaseDetail:
    return CaseDetail(
        **case_summary(case, x).model_dump(),
        history=[
            hearing_out(h, case, shared=h.id in shared, fee=x.hearing_fees.get(h.id))
            for h in hearings
        ],
        open_tasks=open_tasks,
        contacts=x.contacts,
        ledger=x.ledger,
    )


async def get_diary(session: AsyncSession, workspace: Workspace) -> Diary:
    """Every case with its history, open tasks, contacts and money, and every task: a fixed
    number of queries however many cases (GET /api/cases/{id} per case was one round trip
    each)."""
    ws = workspace.id
    cases = (await session.execute(_cases(ws).order_by(*_ORDER))).unique().scalars().all()
    hearings = await session.execute(
        select(HearingEntry)
        .where(HearingEntry.workspace_id == ws)
        .options(selectinload(HearingEntry.tasks))
        .order_by(HearingEntry.hearing_date.desc(), HearingEntry.confirmed_at.desc())
    )
    by_case: dict[UUID, list[HearingEntry]] = {}
    for h in hearings.scalars():
        by_case.setdefault(h.case_id, []).append(h)
    shared = await _shared_hearing_ids(session, ws)
    tasks = await list_tasks(session, ws)
    extras = await case_extras(session, ws, [c.id for c in cases])
    details = [
        _detail(
            c,
            extras[c.id],
            by_case.get(c.id, []),
            shared,
            [t for t in tasks if t.case_id == c.id and t.status is TaskStatus.open],
        )
        for c in cases
    ]
    return Diary(
        workspace=WorkspaceOut(
            id=workspace.id,
            kind=workspace.kind,
            name=workspace.name,
            ai_consent=workspace.ai_consent,
        ),
        cases=details,
        tasks=tasks,
    )


async def add_case(session: AsyncSession, workspace_id: UUID, data: CaseCreate) -> CaseDetail:
    """A new case, its client and contacts, its fee, and a paid advance as a payment with a
    receipt: one transaction."""
    client_id: UUID | None = None
    if data.client_name or data.client_phone:
        client = Client(
            workspace_id=workspace_id,
            name=data.client_name,
            phone_e164=data.client_phone,
            preferred_language=data.client_language,
        )
        session.add(client)
        await session.flush()
        client_id = client.id
    petitioner, respondent = data.petitioner.strip(), data.respondent.strip()
    case = Case(
        workspace_id=workspace_id,
        case_number=data.case_number,
        case_number_norm=normalise_case_number(data.case_number),
        petitioner=petitioner,
        respondent=respondent,
        title=_title(petitioner, respondent),
        category=data.category,
        court_name=data.court_name,
        court_hall=data.court_hall,
        client_id=client_id,
        next_date=data.next_date,
        next_item_no=data.next_item_no,
        our_side=data.our_side,
        case_type=data.case_type,
        opposite_party_phone=data.opposite_party_phone,
        opposite_advocate=data.opposite_advocate,
        opposite_advocate_phone=data.opposite_advocate_phone,
        allegations=data.allegations,
        advance_paise=data.advance_paise,
    )
    session.add(case)
    await session.flush()
    for contact in data.contacts:
        person = Client(
            workspace_id=workspace_id,
            name=contact.name,
            phone_e164=contact.phone,
            preferred_language=data.client_language,
        )
        session.add(person)
        await session.flush()
        session.add(
            CaseContact(
                workspace_id=workspace_id,
                case_id=case.id,
                client_id=person.id,
                role=contact.role,
                relation=contact.relation,
            )
        )
    if data.fee is not None:
        session.add(_agreement(workspace_id, case.id, data.fee, data.advance_paise))
    if data.advance_paid and data.advance_paise:
        receipt = await _next_receipt_no(session, workspace_id)
        session.add(
            LedgerEntry(
                workspace_id=workspace_id,
                case_id=case.id,
                client_id=client_id,
                kind=LedgerKind.payment,
                amount_paise=-data.advance_paise,
                occurred_on=today_ist(),
                method=data.advance_method or PaymentMethod.cash,
                receipt_no=receipt,
                note=ADVANCE_NOTE,
            )
        )
    await session.commit()
    detail = await get_case_detail(session, workspace_id, case.id)
    assert detail is not None  # just inserted in this workspace
    return detail


def _clean(text: str | None) -> str | None:
    return text.strip() or None if text else None


def _title(petitioner: str, respondent: str) -> str:
    return f"{petitioner} vs {respondent}"


def _agreement(
    workspace_id: UUID, case_id: UUID, fee: FeeAgreementIn, advance_paise: int | None = None
) -> FeeAgreement:
    return FeeAgreement(
        workspace_id=workspace_id,
        case_id=case_id,
        kind=fee.kind,
        appearance_fee_paise=fee.appearance_fee_paise,
        total_paise=fee.total_paise,
        advance_paise=advance_paise,
        effective_from=today_ist(),
    )


async def _current_fee(
    session: AsyncSession, workspace_id: UUID, case_id: UUID
) -> FeeAgreement | None:
    result = await session.execute(
        select(FeeAgreement).where(
            FeeAgreement.workspace_id == workspace_id,
            FeeAgreement.case_id == case_id,
            FeeAgreement.superseded_at.is_(None),
        )
    )
    return result.scalar_one_or_none()


async def set_fee(
    session: AsyncSession, workspace_id: UUID, case_id: UUID, fee: FeeAgreementIn
) -> CaseDetail | None:
    """Agree a new fee for a case. The current agreement is closed, not changed, so fees
    already charged keep the amount they were charged at; the advance carries over."""
    case = await session.scalar(
        select(Case).where(Case.workspace_id == workspace_id, Case.id == case_id)
    )
    if case is None:
        return None
    current = await _current_fee(session, workspace_id, case_id)
    if current is not None:
        current.superseded_at = datetime.now(UTC)
        await session.flush()  # the partial unique index allows one current row
    session.add(_agreement(workspace_id, case_id, fee, case.advance_paise))
    await session.commit()
    return await get_case_detail(session, workspace_id, case_id)


class NoClientError(Exception):
    """A client detail was sent for a case with no client on record."""


# Patch field -> where it lives on the client (every other field is the case's own).
_CLIENT_FIELDS = {
    "client_name": "name",
    "client_phone": "phone_e164",
    "client_language": "preferred_language",
}


async def _case_contact(
    session: AsyncSession, workspace_id: UUID, case_id: UUID, contact_id: UUID
) -> CaseContact | None:
    result = await session.execute(
        select(CaseContact)
        .where(
            CaseContact.workspace_id == workspace_id,
            CaseContact.case_id == case_id,
            CaseContact.id == contact_id,
        )
        .options(joinedload(CaseContact.client))
    )
    return result.scalar_one_or_none()


async def patch_case(
    session: AsyncSession, workspace_id: UUID, case_id: UUID, patch: CasePatch
) -> CaseDetail | None:
    """Only the fields sent change. Each real change is kept on the case, with what it was.
    None if the case (or the contact named) is not in this workspace."""
    case = await session.scalar(
        select(Case)
        .where(Case.workspace_id == workspace_id, Case.id == case_id)
        .with_for_update()  # two edits at once must not lose a line of history
    )
    if case is None:
        return None
    sent = patch.model_dump(exclude_unset=True, exclude={"contact"})
    contact: CaseContact | None = None
    if patch.contact is not None:
        contact = await _case_contact(session, workspace_id, case_id, patch.contact.id)
        if contact is None:
            return None
    client: Client | None = None
    if sent.keys() & _CLIENT_FIELDS.keys():
        client = await session.scalar(
            select(Client).where(Client.workspace_id == workspace_id, Client.id == case.client_id)
        )
        if client is None:
            if "client_name" not in sent or not (patch.client_name or patch.client_phone):
                raise NoClientError
            client = Client(workspace_id=workspace_id, preferred_language=Language.en)
            session.add(client)
            await session.flush()
            case.client_id = client.id
    at = datetime.now(UTC).isoformat()
    changes: list[dict[str, object]] = []

    def change(target: Case | Client | CaseContact, attr: str, name: str, value: object) -> None:
        old = getattr(target, attr)
        if old == value:
            return
        setattr(target, attr, value)
        changes.append(
            {
                "field": name,
                "from": to_jsonable_python(old),
                "to": to_jsonable_python(value),
                "at": at,
            }
        )

    for name, value in sent.items():
        if name in _CLIENT_FIELDS:
            assert client is not None  # checked above
            change(client, _CLIENT_FIELDS[name], name, value)
            continue
        moved = name == "next_date" and value != case.next_date
        change(case, name, name, value)
        if moved:  # a new date has a new cause list
            change(case, "next_item_no", "next_item_no", None)
        if name == "case_number":
            case.case_number_norm = normalise_case_number(case.case_number)
    if any(c["field"] in ("petitioner", "respondent") for c in changes):
        case.title = _title(case.petitioner, case.respondent)
    if "advance_paise" in sent:
        fee = await _current_fee(session, workspace_id, case_id)
        if fee is not None:  # the fee on record names the same advance
            fee.advance_paise = patch.advance_paise
    if patch.contact is not None and contact is not None:
        change(contact.client, "name", "contact_name", patch.contact.name)
        change(contact.client, "phone_e164", "contact_phone", patch.contact.phone)
        change(contact, "role", "contact_role", patch.contact.role)
        change(contact, "relation", "contact_relation", patch.contact.relation)
    if changes:
        case.corrections = [*case.corrections, *changes]
        await session.commit()
    return await get_case_detail(session, workspace_id, case_id)


# --- hearings ----------------------------------------------------------------------------


async def save_hearing(
    session: AsyncSession, workspace_id: UUID, data: ConfirmedHearing
) -> HearingEntryOut | None:
    """Save one confirmed hearing, its tasks, its appearance fee and the correction audit in
    one transaction.

    Returns None if the case is not in this workspace. Moves the case's next hearing forward.
    The case's per-appearance fee is charged only when the lawyer appeared.
    """
    result = await session.execute(_cases(workspace_id).where(Case.id == data.case_id))
    case = result.unique().scalar_one_or_none()
    if case is None:
        return None
    hearing = HearingEntry(
        workspace_id=workspace_id,
        case_id=case.id,
        hearing_date=data.hearing_date,
        outcome=data.outcome,
        next_date=data.next_date,
        next_purpose=data.next_purpose,
        directions=[d.strip() for d in data.directions if d.strip()],
        raw_transcript=data.raw_transcript,
        input_language=data.input_language,
        extraction_source=data.extraction_source,
        corrections=[c.model_dump(mode="json", by_alias=True) for c in data.corrections],
        confirmed_at=datetime.now(UTC),
        appeared=data.appeared,
        tasks=[
            Task(
                workspace_id=workspace_id,
                case_id=case.id,
                owner=t.owner,
                description=t.description.strip(),
            )
            for t in data.tasks
        ],
    )
    session.add(hearing)
    case.next_date = data.next_date
    case.next_purpose = data.next_purpose
    case.next_item_no = data.next_item_no
    case.last_outcome = data.outcome
    fee: HearingFee | None = None
    agreement = await _current_fee(session, workspace_id, case.id)
    if data.appeared and agreement and agreement.kind is FeeKind.per_appearance:
        amount = agreement.appearance_fee_paise
        assert amount  # the CHECK constraint guarantees it for this kind
        await session.flush()  # the hearing's id, for the fee line
        session.add(
            LedgerEntry(
                workspace_id=workspace_id,
                case_id=case.id,
                client_id=case.client_id,
                kind=LedgerKind.appearance_fee,
                amount_paise=amount,
                occurred_on=data.hearing_date,
                hearing_entry_id=hearing.id,
            )
        )
        fee = HearingFee(amount_paise=amount, paid=False)
    await session.commit()
    return hearing_out(hearing, case, shared=False, fee=fee)


async def get_hearing(
    session: AsyncSession, workspace_id: UUID, hearing_id: UUID
) -> tuple[HearingEntryOut, CaseSummary] | None:
    result = await session.execute(
        select(HearingEntry)
        .where(HearingEntry.workspace_id == workspace_id, HearingEntry.id == hearing_id)
        .options(selectinload(HearingEntry.tasks))
    )
    hearing = result.scalar_one_or_none()
    if hearing is None:
        return None
    case_result = await session.execute(_cases(workspace_id).where(Case.id == hearing.case_id))
    case = case_result.unique().scalar_one()
    shared = hearing.id in await _shared_hearing_ids(session, workspace_id)
    x = (await case_extras(session, workspace_id, [case.id]))[case.id]
    return (
        hearing_out(hearing, case, shared=shared, fee=x.hearing_fees.get(hearing.id)),
        case_summary(case, x),
    )


async def mark_shared(
    session: AsyncSession, workspace_id: UUID, hearing_id: UUID, data: SharedRequest
) -> HearingEntryOut | None:
    """Record that the lawyer shared this hearing's client update (they send it, not us)."""
    found = await get_hearing(session, workspace_id, hearing_id)
    if found is None:
        return None
    session.add(
        ClientMessage(
            workspace_id=workspace_id,
            hearing_entry_id=hearing_id,
            language=data.language,
            body=data.body,
            gloss_en=data.gloss_en,
            source=data.source.value,
            shared_at=datetime.now(UTC),
        )
    )
    await session.commit()
    return found[0].model_copy(update={"client_update_shared": True})


# --- tasks -------------------------------------------------------------------------------


async def list_tasks(
    session: AsyncSession,
    workspace_id: UUID,
    *,
    status: TaskStatus | None = None,
    owner: TaskOwner | None = None,
    case_id: UUID | None = None,
) -> list[TaskOut]:
    """Tasks, soonest hearing first."""
    stmt = (
        select(Task, Case)
        .join(Case, Task.case_id == Case.id)
        .where(Task.workspace_id == workspace_id, Case.workspace_id == workspace_id)
        .order_by(Case.next_date.asc().nulls_last(), Task.description)
    )
    if status is not None:
        stmt = stmt.where(Task.status == status.value)
    if owner is not None:
        stmt = stmt.where(Task.owner == owner)
    if case_id is not None:
        stmt = stmt.where(Task.case_id == case_id)
    rows = await session.execute(stmt)
    return [task_out(t, c) for t, c in rows.all()]


async def set_task_status(
    session: AsyncSession, workspace_id: UUID, task_id: UUID, status: TaskStatus
) -> TaskOut | None:
    row = (
        await session.execute(
            select(Task, Case)
            .join(Case, Task.case_id == Case.id)
            .where(Task.workspace_id == workspace_id, Task.id == task_id)
        )
    ).one_or_none()
    if row is None:
        return None
    task, case = row
    task.status = status.value
    await session.commit()
    return task_out(task, case)


async def add_task(session: AsyncSession, workspace_id: UUID, data: TaskCreate) -> TaskOut | None:
    """A task added by hand, outside a hearing update. None if the case isn't here."""
    case = await session.scalar(
        select(Case).where(Case.workspace_id == workspace_id, Case.id == data.case_id)
    )
    if case is None:
        return None
    task = Task(
        workspace_id=workspace_id,
        case_id=case.id,
        owner=data.owner,
        description=data.description.strip(),
        due_before=data.due_before,
    )
    session.add(task)
    await session.commit()
    return task_out(task, case)


# --- money -------------------------------------------------------------------------------


async def _next_receipt_no(session: AsyncSession, workspace_id: UUID) -> int:
    """Take the workspace's next receipt number. The row stays locked until the
    transaction ends, so receipts are gap-free and never shared."""
    taken = await session.scalar(
        update(Workspace)
        .where(Workspace.id == workspace_id)
        .values(next_receipt_no=Workspace.next_receipt_no + 1)
        .returning(Workspace.next_receipt_no - 1)
        .execution_options(synchronize_session=False)
    )
    assert taken is not None  # the workspace resolved from the session exists
    return taken


async def _by_action(
    session: AsyncSession, workspace_id: UUID, action_id: UUID | None
) -> LedgerEntry | None:
    if action_id is None:
        return None
    return await session.scalar(
        select(LedgerEntry).where(
            LedgerEntry.workspace_id == workspace_id, LedgerEntry.action_id == action_id
        )
    )


async def record_payment(
    session: AsyncSession, workspace_id: UUID, data: PaymentCreate
) -> PaymentOut | None:
    """Record a payment the lawyer confirmed, with the next receipt number.

    None if the case isn't in this workspace. A retry with the same `action_id` returns the
    payment already saved. Raises WrongCaseError if `hearing_entry_id` is another case's.
    """
    if (saved := await _by_action(session, workspace_id, data.action_id)) is not None:
        return payment_out(saved)
    case = await session.scalar(
        select(Case).where(Case.workspace_id == workspace_id, Case.id == data.case_id)
    )
    if case is None:
        return None
    if data.hearing_entry_id is not None:
        hearing_case = await session.scalar(
            select(HearingEntry.case_id).where(
                HearingEntry.workspace_id == workspace_id,
                HearingEntry.id == data.hearing_entry_id,
            )
        )
        if hearing_case != case.id:
            raise WrongCaseError
    return await _insert_payment(
        session,
        workspace_id,
        LedgerEntry(
            workspace_id=workspace_id,
            case_id=case.id,
            client_id=case.client_id,
            kind=LedgerKind.payment,
            amount_paise=-data.amount_paise,
            occurred_on=data.occurred_on or today_ist(),
            method=data.method,
            hearing_entry_id=data.hearing_entry_id,
            note=_clean(data.note),
            action_id=data.action_id,
        ),
    )


async def _insert_payment(
    session: AsyncSession, workspace_id: UUID, row: LedgerEntry
) -> PaymentOut:
    row.receipt_no = await _next_receipt_no(session, workspace_id)
    session.add(row)
    try:
        await session.commit()
    except IntegrityError:
        # Two retries of one action raced: the other one saved it. Return that.
        await session.rollback()
        saved = await _by_action(session, workspace_id, row.action_id)
        if saved is None:
            raise
        return payment_out(saved)
    await session.refresh(row)
    return payment_out(row)


async def pay_hearing_fee(
    session: AsyncSession, workspace_id: UUID, hearing_id: UUID, data: HearingPayment
) -> PaymentOut | None:
    """ "Yes, paid": record what is still owed for this hearing's appearance fee.

    None if the hearing isn't here; NoFeeError if it charged no fee. Already paid in full:
    returns the latest payment for it rather than recording another.
    """
    if (saved := await _by_action(session, workspace_id, data.action_id)) is not None:
        return payment_out(saved)
    hearing = await session.scalar(
        select(HearingEntry).where(
            HearingEntry.workspace_id == workspace_id, HearingEntry.id == hearing_id
        )
    )
    if hearing is None:
        return None
    lines = (
        await session.execute(
            select(LedgerEntry)
            .where(
                LedgerEntry.workspace_id == workspace_id,
                LedgerEntry.hearing_entry_id == hearing_id,
            )
            .order_by(LedgerEntry.recorded_at.desc())
        )
    ).scalars()
    fee = 0
    paid = 0
    latest: LedgerEntry | None = None
    for e in lines:
        if e.kind is LedgerKind.appearance_fee:
            fee = e.amount_paise
        elif e.kind is LedgerKind.payment:
            paid -= e.amount_paise
            latest = latest or e
    if fee == 0:
        raise NoFeeError
    if paid >= fee and latest is not None:
        return payment_out(latest)
    case = await session.get(Case, hearing.case_id)
    assert case is not None
    return await _insert_payment(
        session,
        workspace_id,
        LedgerEntry(
            workspace_id=workspace_id,
            case_id=hearing.case_id,
            client_id=case.client_id,
            kind=LedgerKind.payment,
            amount_paise=-(fee - paid),
            occurred_on=today_ist(),
            method=data.method,
            hearing_entry_id=hearing_id,
            action_id=data.action_id,
        ),
    )


# --- briefing ----------------------------------------------------------------------------


async def briefing_cases(
    session: AsyncSession, workspace_id: UUID, day: date
) -> list[tuple[CaseSummary, int]]:
    """Cases listed on `day`, each with its count of open tasks."""
    open_counts = (
        select(Task.case_id, func.count().label("n"))
        .where(Task.workspace_id == workspace_id, Task.status == TaskStatus.open.value)
        .group_by(Task.case_id)
        .subquery()
    )
    rows = await session.execute(
        _cases(workspace_id)
        .add_columns(func.coalesce(open_counts.c.n, 0))
        .outerjoin(open_counts, open_counts.c.case_id == Case.id)
        .where(Case.next_date == day)
        .order_by(*_ORDER)
    )
    return [(case_summary(c), n) for c, n in rows.unique().all()]
