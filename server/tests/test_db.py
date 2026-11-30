"""What only a real database shows: persistence, cascade delete, pg_trgm, the audit trail."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from lawtion.config import Settings

Json = dict[str, Any]


def rows(engine: AsyncEngine, sql: str, **params: Any) -> list[Any]:
    async def run() -> list[Any]:
        async with engine.begin() as conn:
            result = await conn.execute(text(sql), params)
            return list(result.all()) if result.returns_rows else []

    return asyncio.run(run())


@pytest.fixture
def demo(client: TestClient) -> TestClient:
    assert client.post("/api/session/demo").status_code == 200
    return client


def hearing_payload(case_id: str) -> Json:
    return {
        "case_id": case_id,
        "hearing_date": "2026-11-29",
        "outcome": "adjourned",
        "next_date": "2027-01-15",
        "next_purpose": "Evidence",
        "directions": ["Respondent to file counter"],
        "tasks": [{"owner": "client", "description": "Bring ID proof"}],
        "raw_transcript": "Ramesh versus Suresh adjourned to 15 January.",
        "input_language": "en",
        "extraction_source": "rules",
        "corrections": [
            {
                "field": "next_date",
                "from": "2026-01-15",
                "to": "2027-01-15",
                "at": "2026-11-29T10:00:00Z",
            }
        ],
    }


def test_saved_hearing_keeps_transcript_and_correction_audit(
    demo: TestClient, test_engine: AsyncEngine
) -> None:
    case = demo.get("/api/cases", params={"q": "412"}).json()[0]
    hearing = demo.post("/api/hearings", json=hearing_payload(case["id"])).json()
    (row,) = rows(
        test_engine,
        "SELECT raw_transcript, corrections, directions FROM hearing_entry WHERE id = :id",
        id=hearing["id"],
    )
    assert row.raw_transcript == "Ramesh versus Suresh adjourned to 15 January."
    assert row.corrections == [
        {
            "field": "next_date",
            "from": "2026-01-15",
            "to": "2027-01-15",
            "at": "2026-11-29T10:00:00Z",
        }
    ]
    assert row.directions == ["Respondent to file counter"]


def test_drafts_never_write(demo: TestClient, test_engine: AsyncEngine) -> None:
    def counts() -> tuple[Any, ...]:
        return tuple(
            rows(
                test_engine,
                "SELECT (SELECT count(*) FROM hearing_entry), (SELECT count(*) FROM task)",
            )[0]
        )

    before = counts()
    body = {"transcript": "Ramesh versus Suresh adjourned to 14th January", "today": "2026-11-28"}
    demo.post("/api/drafts/extract", json=body)
    demo.post(
        "/api/drafts/correct",
        json={
            "draft": demo.post("/api/drafts/extract", json=body).json(),
            "utterance": "make it 15 January",
        },
    )
    assert counts() == before


def test_seeded_history_is_marked_shared_but_a_new_hearing_is_not(demo: TestClient) -> None:
    case = demo.get("/api/cases", params={"q": "412"}).json()[0]
    history = demo.get(f"/api/cases/{case['id']}").json()["history"]
    assert [h["client_update_shared"] for h in history] == [True]
    saved = demo.post("/api/hearings", json=hearing_payload(case["id"])).json()
    assert saved["client_update_shared"] is False
    history = demo.get(f"/api/cases/{case['id']}").json()["history"]
    assert [h["client_update_shared"] for h in history] == [False, True]


def test_sharing_a_client_update_is_recorded(demo: TestClient, test_engine: AsyncEngine) -> None:
    case = demo.get("/api/cases", params={"q": "412"}).json()[0]
    saved = demo.post("/api/hearings", json=hearing_payload(case["id"])).json()
    shared = demo.post(
        f"/api/hearings/{saved['id']}/shared",
        json={"language": "ta", "body": "வணக்கம்", "gloss_en": "Hello", "source": "template"},
    )
    assert shared.status_code == 200
    assert shared.json()["client_update_shared"] is True
    history = demo.get(f"/api/cases/{case['id']}").json()["history"]
    assert [h["client_update_shared"] for h in history] == [True, True]
    (row,) = rows(
        test_engine,
        "SELECT language, body, shared_at FROM client_message WHERE hearing_entry_id = :h",
        h=saved["id"],
    )
    assert row.language == "ta"
    assert row.body == "வணக்கம்"
    assert row.shared_at is not None


def test_sharing_needs_a_hearing_in_this_workspace(demo: TestClient) -> None:
    r = demo.post(
        "/api/hearings/00000000-0000-0000-0000-000000000000/shared",
        json={"language": "en", "body": "Hi"},
    )
    assert r.status_code == 404


def test_task_status_persists(demo: TestClient, test_engine: AsyncEngine) -> None:
    task = demo.get("/api/tasks", params={"status": "open"}).json()[0]
    demo.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
    (row,) = rows(test_engine, "SELECT status FROM task WHERE id = :id", id=task["id"])
    assert row.status == "done"


def has_rows(engine: AsyncEngine, table: str, ws_id: str) -> bool:
    sql = f"SELECT 1 FROM {table} WHERE workspace_id = :w"  # noqa: S608  (fixed table names)
    return bool(rows(engine, sql, w=ws_id))


def test_delete_workspace_cascades_through_every_table(
    demo: TestClient, test_engine: AsyncEngine
) -> None:
    ws_id = demo.get("/api/workspace").json()["id"]
    case = demo.get("/api/cases").json()[0]
    demo.post("/api/hearings", json=hearing_payload(case["id"]))
    tables = ("client", "cases", "hearing_entry", "task", "client_message")
    for table in tables:
        assert has_rows(test_engine, table, ws_id), table
    assert demo.delete("/api/workspace").status_code == 204
    for table in tables:
        assert not has_rows(test_engine, table, ws_id), table
    assert not rows(test_engine, "SELECT 1 FROM workspace WHERE id = :w", w=ws_id)


def test_fuzzy_search_forgives_typos_but_not_nonsense(demo: TestClient) -> None:
    typo = demo.get("/api/cases", params={"q": "rameshh"}).json()
    assert {c["petitioner"] for c in typo} == {"Ramesh Kumar"}
    assert demo.get("/api/cases", params={"q": "zzzqqq"}).json() == []


def test_search_needs_every_word(demo: TestClient) -> None:
    assert (
        demo.get("/api/cases", params={"q": "ramesh hall 4"}).json()[0]["case_number"]
        == "O.S. No. 412 of 2025"
    )
    assert demo.get("/api/cases", params={"q": "ramesh joseph"}).json() == []


def test_added_case_stores_a_normalised_number_and_client(
    demo: TestClient, test_engine: AsyncEngine
) -> None:
    created = demo.post(
        "/api/cases",
        json={
            "case_number": "C.S. No. 7 of 2026",
            "petitioner": "Meena",
            "respondent": "Kumar",
            "client_name": "Meena Iyer",
            "client_phone": "+919800000099",
            "client_language": "ta",
        },
    ).json()
    assert created["client_language"] == "ta"
    assert created["client_phone"] == "+919800000099"
    (row,) = rows(
        test_engine, "SELECT case_number_norm FROM cases WHERE id = :id", id=created["id"]
    )
    assert row.case_number_norm == "CS/7/2026"


def test_demo_sessions_sweep_expired_demos(
    settings: Settings, new_client: Callable[[Settings], TestClient], test_engine: AsyncEngine
) -> None:
    old = new_client(settings)
    old_id = old.post("/api/session/demo").json()["workspace_id"]
    rows(
        test_engine,
        "UPDATE workspace SET created_at = now() - interval '8 days' WHERE id = :id",
        id=old_id,
    )
    new_client(settings).post("/api/session/demo")
    assert not rows(test_engine, "SELECT 1 FROM workspace WHERE id = :id", id=old_id)


def test_missing_seed_file_gives_an_empty_working_workspace(
    settings: Settings, new_client: Callable[[Settings], TestClient], tmp_path: Path
) -> None:
    c = new_client(settings.model_copy(update={"seed_path": tmp_path / "nope.yaml"}))
    res = c.post("/api/session/demo")
    assert res.status_code == 200
    assert res.json()["case_count"] == 0
    assert c.get("/api/cases").json() == []
    assert (
        c.post(
            "/api/cases", json={"case_number": "1/2026", "petitioner": "A", "respondent": "B"}
        ).status_code
        == 201
    )
