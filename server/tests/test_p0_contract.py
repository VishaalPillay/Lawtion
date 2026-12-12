"""The P0 contract (M1): session, cases, hearings, message, tasks, briefing.

These run against the in-memory stub store, so they need no database. The shapes are what the
web app and workstream B build against; keep them stable.
"""

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from lawtion.config import Settings
from lawtion.db.seed import court_day
from lawtion.domain.schemas import CasePatch, e164

Json = dict[str, Any]


@pytest.fixture
def demo(client: TestClient) -> TestClient:
    """A client holding a demo-session cookie."""
    res = client.post("/api/session/demo")
    assert res.status_code == 200
    return client


def first_case(c: TestClient, q: str = "412") -> Json:
    cases = c.get("/api/cases", params={"q": q}).json()
    assert cases, f"no case matches {q!r}"
    return cases[0]


def confirmed(case_id: str | None, /, **over: Any) -> Json:
    """The payload web/src/features/confirm/draft.ts `toConfirmed()` builds."""
    body: Json = {
        "case_id": case_id,
        "hearing_date": "2026-11-29",
        "outcome": "adjourned",
        "next_date": "2027-01-15",
        "next_purpose": "Evidence",
        "directions": ["Respondent to file counter"],
        "tasks": [
            {"owner": "client", "description": "Bring the original sale deed"},
            {"owner": "lawyer", "description": "Draft the proof affidavit"},
        ],
        "raw_transcript": "Ramesh versus Suresh adjourned to 15 January for evidence.",
        "input_language": "en",
        "extraction_source": "rules",
        "corrections": [
            {
                "field": "next_date",
                "from": "2026-01-15",
                "to": "2027-01-15",
                "at": "2026-11-29T10:15:00.000Z",
            }
        ],
    }
    body.update(over)
    return body


# --- session ---


def test_demo_session_sets_httponly_cookie(client: TestClient) -> None:
    res = client.post("/api/session/demo")
    assert res.status_code == 200
    body = res.json()
    assert body["kind"] == "demo"
    assert body["case_count"] == 6
    set_cookie = res.headers["set-cookie"].lower()
    assert "lawtion_session=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/cases"),
        ("get", "/api/tasks"),
        ("get", "/api/briefing"),
        ("post", "/api/hearings"),
    ],
)
def test_data_routes_need_a_session(client: TestClient, method: str, path: str) -> None:
    assert getattr(client, method)(path).status_code == 401


def test_garbage_cookie_is_401(client: TestClient) -> None:
    client.cookies.set("lawtion_session", "not-a-uuid")
    assert client.get("/api/cases").status_code == 401


def test_workspaces_are_isolated(
    settings: Settings, demo: TestClient, new_client: Callable[[Settings], TestClient]
) -> None:
    case = first_case(demo)
    other = new_client(settings)
    other.post("/api/session/demo")

    assert demo.get(f"/api/cases/{case['id']}").status_code == 200
    assert other.get(f"/api/cases/{case['id']}").status_code == 404
    assert other.post("/api/hearings", json=confirmed(case["id"])).status_code == 404
    assert case["id"] not in {c["id"] for c in other.get("/api/cases").json()}


# --- cases ---


def test_cases_sorted_soonest_first(demo: TestClient) -> None:
    cases = demo.get("/api/cases").json()
    assert len(cases) == 6
    *dates, undated = [c["next_date"] for c in cases]
    assert undated is None  # a case with no date yet comes last
    assert dates == sorted(dates)
    assert cases[0]["next_date"] == court_day(date.today(), 0).isoformat()


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("412/2025", {"O.S. No. 412 of 2025"}),
        ("os 412", {"O.S. No. 412 of 2025"}),
        ("ramesh", {"O.S. No. 412 of 2025", "O.S. No. 88 of 2024"}),
        ("hall 4", {"O.S. No. 412 of 2025", "O.S. No. 977 of 2023"}),
        ("nobody", set()),
    ],
)
def test_case_search(demo: TestClient, q: str, expected: set[str]) -> None:
    found = {c["case_number"] for c in demo.get("/api/cases", params={"q": q}).json()}
    assert found == expected


def test_case_detail_has_history_and_open_tasks(demo: TestClient) -> None:
    case = first_case(demo)
    detail = demo.get(f"/api/cases/{case['id']}").json()
    assert detail["title"] == "Ramesh vs Suresh"
    assert detail["history"], "the demo case has a past hearing"
    assert all(t["status"] == "open" for t in detail["open_tasks"])
    dates = [h["hearing_date"] for h in detail["history"]]
    assert dates == sorted(dates, reverse=True)


def test_unknown_case_is_404(demo: TestClient) -> None:
    assert demo.get("/api/cases/00000000-0000-4000-8000-00000000dead").status_code == 404


def test_create_case(demo: TestClient) -> None:
    res = demo.post(
        "/api/cases",
        json={
            "case_number": "C.S. No. 7 of 2026",
            "petitioner": "Meena",
            "respondent": "Kumar",
            "client_name": "Meena Iyer",
            "client_language": "ta",
        },
    )
    assert res.status_code == 201
    created = res.json()
    assert created["title"] == "Meena vs Kumar"
    assert created["history"] == []
    assert created["id"] in {c["id"] for c in demo.get("/api/cases", params={"q": "meena"}).json()}


def test_create_case_requires_both_parties(demo: TestClient) -> None:
    res = demo.post("/api/cases", json={"case_number": "1/2026", "petitioner": "A"})
    assert res.status_code == 422


@pytest.mark.parametrize("number", [{}, {"case_number": ""}, {"case_number": "  "}])
def test_a_case_can_be_filed_before_it_has_a_number(
    demo: TestClient, number: dict[str, str]
) -> None:
    res = demo.post("/api/cases", json={**number, "petitioner": "A", "respondent": "B"})
    assert res.status_code == 201
    assert (res.json()["case_number"], res.json()["title"]) == (None, "A vs B")


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("98000 00031", "+919800000031"),
        ("+91 98000-00031", "+919800000031"),
        ("919800000031", "+919800000031"),
        ("044 2534 5678", "+914425345678"),
        ("+971 50 123 4567", "+971501234567"),
        ("  ", None),
    ],
)
def test_typed_phone_numbers_are_kept_as_e164(typed: str, kept: str | None) -> None:
    assert e164(typed) == kept


@pytest.mark.parametrize("typed", ["12345", "98000", "+91 98000", "call Kumar", "1234567890"])
def test_something_that_is_not_a_phone_number_is_refused(typed: str) -> None:
    with pytest.raises(ValueError, match="phone number"):
        e164(typed)


def test_a_patch_only_carries_what_was_sent() -> None:
    patch = CasePatch.model_validate({"court_hall": "", "allegations": ["  cheating ", ""]})
    assert patch.model_dump(exclude_unset=True) == {
        "court_hall": None,
        "allegations": ["cheating"],
    }
    with pytest.raises(ValidationError):
        CasePatch.model_validate({"client_language": None})
    with pytest.raises(ValidationError):
        CasePatch.model_validate({"courthall": "Hall 2"})
    with pytest.raises(ValidationError):
        CasePatch.model_validate({"allegations": ["x"] * 11})


# --- hearings ---


def test_confirm_saves_hearing_tasks_and_moves_the_case(demo: TestClient) -> None:
    case = first_case(demo)
    res = demo.post("/api/hearings", json=confirmed(case["id"]))
    assert res.status_code == 201
    hearing = res.json()
    assert hearing["case_id"] == case["id"]
    assert hearing["next_date"] == "2027-01-15"
    assert hearing["client_update_shared"] is False
    assert {t["owner"] for t in hearing["tasks"]} == {"client", "lawyer"}

    detail = demo.get(f"/api/cases/{case['id']}").json()
    assert detail["history"][0]["id"] == hearing["id"]
    assert detail["next_date"] == "2027-01-15"
    assert detail["next_purpose"] == "Evidence"
    assert detail["last_outcome"] == "adjourned"
    assert "Bring the original sale deed" in {t["description"] for t in detail["open_tasks"]}


def test_confirm_accepts_what_the_web_app_builds(demo: TestClient) -> None:
    """`corrections[].from` is a JS-friendly key; `at` is a JS ISO string; extras are tolerated."""
    case = first_case(demo)
    res = demo.post("/api/hearings", json=confirmed(case["id"], corrections=[]))
    assert res.status_code == 201
    res = demo.post(
        "/api/hearings",
        json=confirmed(
            case["id"],
            corrections=[
                {
                    "field": "tasks",
                    "from": None,
                    "to": {"owner": "client", "description": "x"},
                    "at": "2026-11-29T10:15:00.000Z",
                }
            ],
        ),
    )
    assert res.status_code == 201


@pytest.mark.parametrize("outcome", ["disposed", "order_reserved"])
def test_closed_outcomes_need_no_next_date(demo: TestClient, outcome: str) -> None:
    case = first_case(demo)
    res = demo.post("/api/hearings", json=confirmed(case["id"], outcome=outcome, next_date=None))
    assert res.status_code == 201
    assert res.json()["next_date"] is None


@pytest.mark.parametrize("outcome", ["adjourned", "heard"])
def test_open_outcomes_need_a_next_date(demo: TestClient, outcome: str) -> None:
    case = first_case(demo)
    res = demo.post("/api/hearings", json=confirmed(case["id"], outcome=outcome, next_date=None))
    assert res.status_code == 422


@pytest.mark.parametrize(
    "override",
    [
        {"case_id": None},
        {"outcome": None},
        {"outcome": "won"},
        {"raw_transcript": ""},
        {"tasks": [{"owner": None, "description": "x"}]},
        {"tasks": [{"owner": "client", "description": ""}]},
    ],
)
def test_confirm_rejects_unconfirmed_fields(demo: TestClient, override: Json) -> None:
    case = first_case(demo)
    assert demo.post("/api/hearings", json=confirmed(case["id"], **override)).status_code == 422


def test_message_built_from_confirmed_fields_only(demo: TestClient) -> None:
    case = first_case(demo)
    hearing = demo.post("/api/hearings", json=confirmed(case["id"])).json()
    res = demo.post(f"/api/hearings/{hearing['id']}/message", json={"language": "en"})
    assert res.status_code == 200
    msg = res.json()
    assert msg["language"] == "en"
    assert msg["source"] == "template"
    assert msg["gloss_en"] is None
    # Full date with weekday and year, the confirmed purpose, only the client's own task.
    assert "Friday, 15 January 2027" in msg["body"]
    assert "evidence" in msg["body"].lower()
    assert "Bring the original sale deed" in msg["body"]
    assert "Draft the proof affidavit" not in msg["body"]


@pytest.mark.parametrize(
    ("language", "date_text"), [("ta", "15 ஜனவரி 2027"), ("hi", "15 जनवरी 2027")]
)
def test_message_in_tamil_and_hindi_has_gloss_and_exact_date(
    demo: TestClient, language: str, date_text: str
) -> None:
    case = first_case(demo)
    hearing = demo.post("/api/hearings", json=confirmed(case["id"])).json()
    msg = demo.post(f"/api/hearings/{hearing['id']}/message", json={"language": language}).json()
    assert msg["language"] == language
    assert date_text in msg["body"]
    assert "Friday, 15 January 2027" in msg["gloss_en"]
    assert msg["source"] == "template"
    assert msg["flags"] == []  # the sale-deed task is in the phrase lexicon


def test_unknown_client_task_stays_english_and_is_flagged(demo: TestClient) -> None:
    case = first_case(demo)
    tasks = [{"owner": "client", "description": "Meet the surveyor at the plot"}]
    hearing = demo.post("/api/hearings", json=confirmed(case["id"], tasks=tasks)).json()
    msg = demo.post(f"/api/hearings/{hearing['id']}/message", json={"language": "ta"}).json()
    assert "Meet the surveyor at the plot" in msg["body"]
    assert any("Meet the surveyor" in f for f in msg["flags"])


def test_message_for_unknown_hearing_is_404(demo: TestClient) -> None:
    res = demo.post(
        "/api/hearings/00000000-0000-4000-8000-00000000dead/message", json={"language": "en"}
    )
    assert res.status_code == 404


# --- tasks ---


def test_tasks_filter_and_order(demo: TestClient) -> None:
    tasks = demo.get("/api/tasks").json()
    assert tasks
    dates = [t["case_next_date"] for t in tasks]
    assert dates == sorted(dates)
    mine = demo.get("/api/tasks", params={"owner": "client", "status": "open"}).json()
    assert mine
    assert all(t["owner"] == "client" and t["status"] == "open" for t in mine)
    assert all(t["case_title"] and t["case_number"] for t in tasks)


def test_patch_task_ticks_and_unticks(demo: TestClient) -> None:
    task = demo.get("/api/tasks", params={"status": "open"}).json()[0]
    done = demo.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
    assert done.status_code == 200
    assert done.json()["status"] == "done"
    assert task["id"] not in {
        t["id"] for t in demo.get("/api/tasks", params={"status": "open"}).json()
    }
    assert task["id"] in {t["id"] for t in demo.get("/api/tasks", params={"status": "done"}).json()}
    undone = demo.patch(f"/api/tasks/{task['id']}", json={"status": "open"})
    assert undone.json()["status"] == "open"


def test_patch_unknown_task_is_404_and_bad_status_is_422(demo: TestClient) -> None:
    missing = "00000000-0000-4000-8000-00000000dead"
    assert demo.patch(f"/api/tasks/{missing}", json={"status": "done"}).status_code == 404
    task = demo.get("/api/tasks").json()[0]
    assert demo.patch(f"/api/tasks/{task['id']}", json={"status": "won"}).status_code == 422


# --- briefing ---


def test_briefing_groups_by_hall(demo: TestClient) -> None:
    res = demo.get("/api/briefing")  # today
    assert res.status_code == 200
    body = res.json()
    assert body["for_date"] == date.today().isoformat()
    # On a weekend court is out: the demo's first hearing is Monday.
    first = court_day(date.today(), 0).isoformat()
    body = demo.get("/api/briefing", params={"date": first}).json()
    assert body["total"] == 1
    assert body["halls"][0]["court_hall"] == "Hall 4"
    assert body["halls"][0]["hearings"][0]["case_number"] == "O.S. No. 412 of 2025"
    assert body["halls"][0]["hearings"][0]["item_no"] == 23  # from the seed


def test_briefing_for_a_date_and_an_empty_day(demo: TestClient) -> None:
    next_court_day = court_day(date.today(), 1).isoformat()
    body = demo.get("/api/briefing", params={"date": next_court_day}).json()
    assert body["total"] == 1
    assert body["halls"][0]["hearings"][0]["purpose"] == "Counter"
    empty = demo.get("/api/briefing", params={"date": "2030-01-01"}).json()
    assert empty == {"for_date": "2030-01-01", "total": 0, "halls": []}


def test_diary_is_every_case_detail_and_task_in_one_call(demo: TestClient) -> None:
    case = demo.get("/api/cases", params={"q": "412"}).json()[0]
    saved = demo.post(
        "/api/hearings",
        json={
            "case_id": case["id"],
            "hearing_date": "2026-11-30",
            "outcome": "adjourned",
            "next_date": "2027-01-15",
            "tasks": [{"owner": "client", "description": "Bring ID proof"}],
            "raw_transcript": "Ramesh versus Suresh adjourned to 15 January.",
        },
    )
    assert saved.status_code == 201
    diary = demo.get("/api/diary")
    assert diary.status_code == 200
    body = diary.json()
    assert body["workspace"] == demo.get("/api/workspace").json()
    summaries = demo.get("/api/cases").json()
    assert [c["id"] for c in body["cases"]] == [c["id"] for c in summaries]
    for c in summaries:
        assert (
            next(d for d in body["cases"] if d["id"] == c["id"])
            == demo.get(f"/api/cases/{c['id']}").json()
        )
    assert body["tasks"] == demo.get("/api/tasks").json()


def test_diary_needs_a_session(client: TestClient) -> None:
    assert client.get("/api/diary").status_code == 401


def test_cause_list_item_number_is_kept_and_replaced_on_save(demo: TestClient) -> None:
    case = demo.get("/api/cases", params={"q": "412"}).json()[0]
    assert case["next_item_no"] == 23
    base = {
        "case_id": case["id"],
        "hearing_date": "2026-11-30",
        "outcome": "adjourned",
        "next_date": "2027-01-15",
        "raw_transcript": "Ramesh versus Suresh adjourned to 15 January, item 9.",
    }
    assert demo.post("/api/hearings", json={**base, "next_item_no": 9}).status_code == 201
    assert demo.get(f"/api/cases/{case['id']}").json()["next_item_no"] == 9
    # A new date has a new cause list: an unsaid number is unknown, not the old one.
    assert demo.post("/api/hearings", json=base).status_code == 201
    assert demo.get(f"/api/cases/{case['id']}").json()["next_item_no"] is None
    assert demo.post("/api/hearings", json={**base, "next_item_no": 0}).status_code == 422


# --- contract ---


def test_openapi_lists_every_p0_route(client: TestClient) -> None:
    paths = client.get("/api/openapi.json").json()["paths"]
    expected = {
        "/api/session/demo": {"post"},
        "/api/cases": {"get", "post"},
        "/api/cases/{case_id}": {"get"},
        "/api/hearings": {"post"},
        "/api/hearings/{hearing_id}/message": {"post"},
        "/api/tasks": {"get"},
        "/api/tasks/{task_id}": {"patch"},
        "/api/briefing": {"get"},
    }
    for path, methods in expected.items():
        assert methods <= set(paths[path]), path
