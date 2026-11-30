"""Workspace-scoped data access. Every query here filters by `workspace_id`.

Routes never touch models directly: they call these functions with the workspace they
resolved from the session cookie. Writes commit once at the end, so each is one transaction.
`POST /api/hearings` (`save_hearing`) is the only write in the core flow.
"""

import re
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from lawtion.db.models import Case, Client, ClientMessage, HearingEntry, Task, Workspace
from lawtion.domain.schemas import (
    CaseCreate,
    CaseDetail,
    CaseSummary,
    ConfirmedHearing,
    Diary,
    HearingEntryOut,
    Language,
    SharedRequest,
    TaskOut,
    TaskOwner,
    TaskStatus,
    WorkspaceOut,
)
from lawtion.matching import CaseRecord, normalise_case_number

DEMO_TTL_DAYS = 7

# --- row -> schema -----------------------------------------------------------------------


def case_summary(c: Case) -> CaseSummary:
    client = c.client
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


def hearing_out(h: HearingEntry, case: Case, *, shared: bool) -> HearingEntryOut:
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
    )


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
            return [case_summary(c) for c in found]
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
        return [case_summary(c) for c in fuzzy.unique().scalars()]
    result = await session.execute(stmt.order_by(*_ORDER))
    return [case_summary(c) for c in result.unique().scalars()]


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
    return CaseDetail(
        **case_summary(case).model_dump(),
        history=[hearing_out(h, case, shared=h.id in shared) for h in hearings.scalars()],
        open_tasks=open_tasks,
    )


async def get_diary(session: AsyncSession, workspace: Workspace) -> Diary:
    """Every case with its history and open tasks, and every task: four queries in all,
    however many cases (GET /api/cases/{id} per case was one round trip each)."""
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
    details = [
        CaseDetail(
            **case_summary(c).model_dump(),
            history=[hearing_out(h, c, shared=h.id in shared) for h in by_case.get(c.id, [])],
            open_tasks=[t for t in tasks if t.case_id == c.id and t.status is TaskStatus.open],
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
    client_id: UUID | None = None
    if data.client_name:
        client = Client(
            workspace_id=workspace_id,
            name=data.client_name.strip(),
            phone_e164=data.client_phone,
            preferred_language=data.client_language,
        )
        session.add(client)
        await session.flush()
        client_id = client.id
    petitioner, respondent = data.petitioner.strip(), data.respondent.strip()
    case = Case(
        workspace_id=workspace_id,
        case_number=data.case_number.strip(),
        case_number_norm=normalise_case_number(data.case_number),
        petitioner=petitioner,
        respondent=respondent,
        title=f"{petitioner} vs {respondent}",
        category=data.category,
        court_name=data.court_name,
        court_hall=data.court_hall,
        client_id=client_id,
        next_date=data.next_date,
        next_item_no=data.next_item_no,
    )
    session.add(case)
    await session.commit()
    detail = await get_case_detail(session, workspace_id, case.id)
    assert detail is not None  # just inserted in this workspace
    return detail


# --- hearings ----------------------------------------------------------------------------


async def save_hearing(
    session: AsyncSession, workspace_id: UUID, data: ConfirmedHearing
) -> HearingEntryOut | None:
    """Save one confirmed hearing, its tasks and the correction audit in one transaction.

    Returns None if the case is not in this workspace. Moves the case's next hearing forward.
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
    await session.commit()
    return hearing_out(hearing, case, shared=False)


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
    return hearing_out(hearing, case, shared=shared), case_summary(case)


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
