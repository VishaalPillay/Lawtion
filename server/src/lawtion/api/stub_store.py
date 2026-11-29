"""In-memory stand-in for the database, for the M1 contract.

TODO(workstream C): replace with SQLAlchemy queries scoped by `workspace_id` (models in
`lawtion.db.models`) and seed from `fixtures/seed/demo.yaml`. Routers talk to `STORE` only
through the methods below, so the swap does not change the API shapes.

Sessions live in process memory: a server restart makes old cookies unknown (401) and the
client simply calls POST /api/session/demo again. Fictional data only.
"""

import re
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from lawtion.domain.schemas import (
    CaseCreate,
    CaseDetail,
    CaseSummary,
    ConfirmedHearing,
    HearingEntryOut,
    Language,
    Outcome,
    TaskOut,
    TaskOwner,
    TaskStatus,
)


def _tokens(s: str) -> list[str]:
    return re.findall(r"[^\W_]+", s.lower())


def _matches(c: CaseSummary, words: list[str]) -> bool:
    """Every query word must start a word in the case, or sit inside the case number ("os")."""
    parts = (c.petitioner, c.respondent, c.client_name, c.court_hall, c.category, c.court_name)
    tokens = _tokens(" ".join(p for p in (c.case_number, *parts) if p))
    number = "".join(_tokens(c.case_number or ""))
    return all(any(t.startswith(w) for t in tokens) or (w.isalpha() and w in number) for w in words)


class StubWorkspace(BaseModel):
    id: UUID
    name: str
    kind: str = "demo"
    ai_consent: bool = False
    cases: dict[UUID, CaseSummary] = Field(default_factory=dict)
    hearings: dict[UUID, HearingEntryOut] = Field(default_factory=dict)
    tasks: dict[UUID, TaskOut] = Field(default_factory=dict)

    # --- cases ---

    def search_cases(self, q: str | None) -> list[CaseSummary]:
        """Every word of `q` must appear in the number, parties, client, hall, court or category."""
        cases = list(self.cases.values())
        if q:
            words = _tokens(q)
            cases = [c for c in cases if _matches(c, words)]
        # Soonest hearing first, cases with no date last.
        return sorted(cases, key=lambda c: (c.next_date is None, c.next_date or date.max, c.title))

    def case_detail(self, case_id: UUID) -> CaseDetail | None:
        case = self.cases.get(case_id)
        if case is None:
            return None
        history = sorted(
            (h for h in self.hearings.values() if h.case_id == case_id),
            key=lambda h: (h.hearing_date, h.confirmed_at),
            reverse=True,
        )
        open_tasks = self.list_tasks(status=TaskStatus.open, case_id=case_id)
        return CaseDetail(**case.model_dump(), history=history, open_tasks=open_tasks)

    def add_case(self, data: CaseCreate) -> CaseDetail:
        case = CaseSummary(
            id=uuid4(),
            case_number=data.case_number.strip(),
            title=f"{data.petitioner.strip()} vs {data.respondent.strip()}",
            petitioner=data.petitioner.strip(),
            respondent=data.respondent.strip(),
            category=data.category,
            court_name=data.court_name,
            court_hall=data.court_hall,
            client_name=data.client_name,
            client_phone=data.client_phone,
            client_language=data.client_language,
            next_date=data.next_date,
        )
        self.cases[case.id] = case
        return CaseDetail(**case.model_dump())

    # --- hearings ---

    def save_hearing(self, data: ConfirmedHearing) -> HearingEntryOut | None:
        """Save one confirmed hearing and its tasks. None if the case is not in this workspace."""
        case = self.cases.get(data.case_id)
        if case is None:
            return None
        hearing_id = uuid4()
        tasks = [
            TaskOut(
                id=uuid4(),
                case_id=case.id,
                hearing_entry_id=hearing_id,
                owner=t.owner,
                description=t.description.strip(),
            )
            for t in data.tasks
        ]
        for t in tasks:
            self.tasks[t.id] = t
        # The case's next date moves first, so the new tasks sort by the new hearing.
        self.cases[case.id] = case.model_copy(
            update={
                "next_date": data.next_date,
                "next_purpose": data.next_purpose,
                "last_outcome": data.outcome,
            }
        )
        hearing = HearingEntryOut(
            id=hearing_id,
            case_id=case.id,
            hearing_date=data.hearing_date,
            outcome=data.outcome,
            next_date=data.next_date,
            next_purpose=data.next_purpose,
            directions=[d.strip() for d in data.directions if d.strip()],
            tasks=[self.decorate(t) for t in tasks],
            input_language=data.input_language,
            extraction_source=data.extraction_source,
            confirmed_at=datetime.now(UTC),
        )
        self.hearings[hearing.id] = hearing
        return hearing

    # --- tasks ---

    def decorate(self, task: TaskOut) -> TaskOut:
        """Attach the case's number, title and next date for the Tasks screen."""
        case = self.cases.get(task.case_id)
        if case is None:
            return task
        return task.model_copy(
            update={
                "case_number": case.case_number,
                "case_title": case.title,
                "case_next_date": case.next_date,
            }
        )

    def list_tasks(
        self,
        *,
        status: TaskStatus | None = None,
        owner: TaskOwner | None = None,
        case_id: UUID | None = None,
    ) -> list[TaskOut]:
        tasks = [self.decorate(t) for t in self.tasks.values()]
        tasks = [
            t
            for t in tasks
            if (status is None or t.status == status)
            and (owner is None or t.owner == owner)
            and (case_id is None or t.case_id == case_id)
        ]
        # Soonest hearing first.
        return sorted(
            tasks,
            key=lambda t: (t.case_next_date is None, t.case_next_date or date.max, t.description),
        )

    def set_task_status(self, task_id: UUID, status: TaskStatus) -> TaskOut | None:
        task = self.tasks.get(task_id)
        if task is None:
            return None
        self.tasks[task_id] = task.model_copy(update={"status": status})
        return self.decorate(self.tasks[task_id])


class StubStore:
    def __init__(self) -> None:
        self._workspaces: dict[UUID, StubWorkspace] = {}

    def get(self, workspace_id: UUID) -> StubWorkspace | None:
        return self._workspaces.get(workspace_id)

    def delete(self, workspace_id: UUID) -> bool:
        return self._workspaces.pop(workspace_id, None) is not None

    def create_demo(self, today: date | None = None) -> StubWorkspace:
        ws = _seed_demo(today or date.today())
        self._workspaces[ws.id] = ws
        return ws


STORE = StubStore()


def _seed_demo(today: date) -> StubWorkspace:
    """Fictional demo diary, mirroring fixtures/seed/demo.yaml, with dates relative to today."""
    ws = StubWorkspace(id=uuid4(), name="Demo chambers")

    def add(
        number: str,
        petitioner: str,
        respondent: str,
        *,
        category: str,
        court: str,
        hall: str,
        client: str,
        phone: str,
        lang: Language,
        days: int,
        purpose: str,
    ) -> CaseSummary:
        case = CaseSummary(
            id=uuid4(),
            case_number=number,
            title=f"{petitioner.split()[0]} vs {respondent.split()[0]}",
            petitioner=petitioner,
            respondent=respondent,
            category=category,
            court_name=court,
            court_hall=hall,
            client_name=client,
            client_phone=phone,
            client_language=lang,
            next_date=today + timedelta(days=days),
            next_purpose=purpose,
        )
        ws.cases[case.id] = case
        return case

    c412 = add(
        "O.S. No. 412 of 2025",
        "Ramesh Kumar",
        "Suresh Babu",
        category="Rental dispute",
        court="II Additional District Court, Chennai",
        hall="Hall 4",
        client="Ramesh Kumar",
        phone="+919800000001",
        lang=Language.ta,
        days=0,
        purpose="Evidence",
    )
    c156 = add(
        "H.M.O.P. No. 156 of 2025",
        "Lakshmi Narayanan",
        "Karthik Narayanan",
        category="Family",
        court="Family Court, Chennai",
        hall="Hall 1",
        client="Lakshmi Narayanan",
        phone="+919800000002",
        lang=Language.ta,
        days=1,
        purpose="Counter",
    )
    add(
        "C.C. No. 2031 of 2025",
        "Anita Sharma",
        "M/s Bright Builders",
        category="Cheque bounce (NI Act s.138)",
        court="Metropolitan Magistrate Court, Saidapet",
        hall="Court 7",
        client="Anita Sharma",
        phone="+919800000003",
        lang=Language.hi,
        days=2,
        purpose="Arguments",
    )
    add(
        "O.S. No. 88 of 2024",
        "Ramesh Kumar",
        "Saravanan",
        category="Money recovery",
        court="II Additional District Court, Chennai",
        hall="Hall 2",
        client="Ramesh Kumar",
        phone="+919800000001",
        lang=Language.ta,
        days=3,
        purpose="Orders",
    )
    add(
        "O.S. No. 977 of 2023",
        "Joseph Fernandes",
        "Chennai Metro Housing Society",
        category="Property",
        court="City Civil Court, Chennai",
        hall="Hall 4",
        client="Joseph Fernandes",
        phone="+919800000004",
        lang=Language.en,
        days=4,
        purpose="Cross-examination",
    )

    # A little history so case detail and Tasks are not empty on the first open.
    history = (
        (
            c412,
            21,
            ["Petitioner to file proof affidavit"],
            [
                (TaskOwner.lawyer, "Prepare proof affidavit"),
                (TaskOwner.client, "Bring rent receipts"),
                (TaskOwner.opposite_party, "File counter"),
            ],
        ),
        (c156, 28, ["Respondent to file counter"], [(TaskOwner.client, "Bring ID proof")]),
    )
    for case, ago, directions, tasks in history:
        hearing_id = uuid4()
        entry_tasks = [
            TaskOut(
                id=uuid4(),
                case_id=case.id,
                hearing_entry_id=hearing_id,
                owner=owner,
                description=desc,
            )
            for owner, desc in tasks
        ]
        for t in entry_tasks:
            ws.tasks[t.id] = t
        ws.cases[case.id] = case.model_copy(update={"last_outcome": Outcome.adjourned})
        ws.hearings[hearing_id] = HearingEntryOut(
            id=hearing_id,
            case_id=case.id,
            hearing_date=today - timedelta(days=ago),
            outcome=Outcome.adjourned,
            next_date=case.next_date,
            next_purpose=case.next_purpose,
            directions=directions,
            tasks=[ws.decorate(t) for t in entry_tasks],
            confirmed_at=datetime.now(UTC) - timedelta(days=ago),
            client_update_shared=True,
        )
    return ws
