"""Demo workspaces: a fresh, sandboxed workspace seeded from `fixtures/seed/demo.yaml`.

Fictional data only. Dates in the seed are relative to the day the session starts, counted
in court days (no weekends).
"""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import anyio.to_thread
import structlog
import yaml
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.db.models import Case, Client, ClientMessage, HearingEntry, Task, Workspace
from lawtion.db.queries import purge_old_demos
from lawtion.domain.schemas import (
    CaseType,
    ExtractionSource,
    Language,
    OurSide,
    Outcome,
    TaskOwner,
)
from lawtion.matching import normalise_case_number

log = structlog.get_logger()

DEMO_NAME = "Demo chambers"


def court_day(today: date, days: int) -> date:
    """A weekday `days` court days from `today`; courts don't sit on weekends.

    0 is today when court sits, else the next Monday; later days skip weekends. Past days
    (negative) step back to the Friday before a weekend. Same rule as the web demo diary.
    """
    if days < 0:
        d = today + timedelta(days=days)
        while d.weekday() >= 5:
            d -= timedelta(days=1)
        return d
    d = today
    while d.weekday() >= 5:
        d += timedelta(days=1)
    left = days
    while left > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d


def _load(path: Path) -> dict[str, Any] | None:
    """Blocking: call through a thread. None when the seed file is missing."""
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


async def create_demo_workspace(
    session: AsyncSession, seed_path: Path, today: date | None = None
) -> Workspace:
    """Create a demo workspace and seed it. One transaction; also sweeps stale demos."""
    today = today or date.today()
    await purge_old_demos(session)
    # The demo diary is fictional, so AI starts on: live voice, the AI check and translation
    # work from the first tap. A real workspace starts with AI off until the lawyer agrees.
    workspace = Workspace(kind="demo", name=DEMO_NAME, ai_consent=True)
    session.add(workspace)
    await session.flush()

    seed = await anyio.to_thread.run_sync(_load, seed_path)
    if seed is None:
        # Never crash the zero-config path: an empty diary still lets the lawyer add cases.
        log.warning("demo_seed_missing", path=str(seed_path))
        await session.commit()
        return workspace

    clients: dict[str, Client] = {}
    for c in seed.get("clients", []):
        clients[c["key"]] = Client(
            workspace_id=workspace.id,
            name=c["name"],
            phone_e164=c.get("phone_e164"),
            preferred_language=Language(c.get("preferred_language", "en")),
        )
    session.add_all(clients.values())
    await session.flush()

    now = datetime.now(UTC)
    for c in seed.get("cases", []):
        client = clients.get(c.get("client", ""))
        case = Case(
            workspace_id=workspace.id,
            case_number=c.get("case_number"),
            case_number_norm=normalise_case_number(c.get("case_number")),
            petitioner=c["petitioner"],
            respondent=c["respondent"],
            title=c["title"],
            category=c.get("category"),
            court_name=c.get("court_name"),
            court_hall=c.get("court_hall"),
            client_id=client.id if client else None,
            next_date=court_day(today, c["next_in_days"]) if "next_in_days" in c else None,
            next_purpose=c.get("purpose"),
            next_item_no=c.get("item_no"),
            our_side=OurSide(c["our_side"]) if "our_side" in c else None,
            case_type=CaseType(c["case_type"]) if "case_type" in c else None,
            opposite_party_phone=c.get("opposite_party_phone"),
            opposite_advocate=c.get("opposite_advocate"),
            opposite_advocate_phone=c.get("opposite_advocate_phone"),
            allegations=c.get("allegations", []),
        )
        history = c.get("history", [])
        if history:
            case.last_outcome = Outcome(history[0]["outcome"])
        session.add(case)
        await session.flush()
        for h in history:
            heard_on = court_day(today, -h["days_ago"])
            ago = today - heard_on
            entry = HearingEntry(
                workspace_id=workspace.id,
                case_id=case.id,
                hearing_date=heard_on,
                outcome=Outcome(h["outcome"]),
                next_date=case.next_date,
                next_purpose=h.get("purpose"),
                directions=list(h.get("directions", [])),
                raw_transcript=h.get("transcript", "Demo entry."),
                input_language=Language.en,
                extraction_source=ExtractionSource.rules,
                corrections=[],
                confirmed_at=now - ago,
                tasks=[
                    Task(
                        workspace_id=workspace.id,
                        case_id=case.id,
                        owner=TaskOwner(t["owner"]),
                        description=t["description"],
                    )
                    for t in h.get("tasks", [])
                ],
            )
            session.add(entry)
            await session.flush()
            if h.get("shared"):
                session.add(
                    ClientMessage(
                        workspace_id=workspace.id,
                        hearing_entry_id=entry.id,
                        language=client.preferred_language if client else Language.en,
                        body="Demo message.",
                        source="template",
                        shared_at=now - ago,
                    )
                )
    await session.commit()
    return workspace
