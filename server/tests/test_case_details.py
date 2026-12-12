"""The new-case card's fields: saved, read back, edited later, and kept inside their own diary.
Fictional names and numbers only."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine

from lawtion.config import Settings
from test_money import rows  # pytest puts tests/ on the path

Json = dict[str, Any]
CARD: Json = {
    "petitioner": "Devi Murugesan",
    "respondent": "Sundaram Pillai",
    "our_side": "petitioner",
    "case_type": "family",
    "client_name": "Devi Murugesan",
    "client_phone": "98000 00041",
    "client_language": "ta",
    "opposite_party_phone": "98000 00042",
    "opposite_advocate": "Adv. Rani",
    "opposite_advocate_phone": "+919800000043",
    "allegations": ["assault", "  cheating  on money ", ""],
}


@pytest.fixture
def demo(client: TestClient) -> TestClient:
    assert client.post("/api/session/demo").status_code == 200
    return client


def file(c: TestClient, **extra: Any) -> Json:
    r = c.post("/api/cases", json={**CARD, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def patch(c: TestClient, case_id: str, body: Json) -> Json:
    r = c.patch(f"/api/cases/{case_id}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def history(engine: AsyncEngine, case_id: str) -> list[tuple[str, Any, Any]]:
    ((changes,),) = rows(engine, "SELECT corrections FROM cases WHERE id = :id", id=case_id)
    return [(c["field"], c["from"], c["to"]) for c in changes]


def test_every_field_of_the_card_is_saved_and_read_back(demo: TestClient) -> None:
    created = file(demo)
    for case in (created, demo.get(f"/api/cases/{created['id']}").json()):
        assert case["case_number"] is None
        assert case["client_phone"] == "+919800000041"
        assert case["opposite_party_phone"] == "+919800000042"
        assert case["opposite_advocate"] == "Adv. Rani"
        assert case["opposite_advocate_phone"] == "+919800000043"
        assert case["allegations"] == ["assault", "cheating on money"]
        assert (case["our_side"], case["case_type"]) == ("petitioner", "family")
    listed = next(c for c in demo.get("/api/cases").json() if c["id"] == created["id"])
    assert listed["allegations"] == ["assault", "cheating on money"]
    in_diary = next(c for c in demo.get("/api/diary").json()["cases"] if c["id"] == created["id"])
    assert in_diary["opposite_party_phone"] == "+919800000042"


@pytest.mark.parametrize(
    ("advance", "paid", "lines"),
    [(500_000, True, 1), (500_000, False, 0), (None, False, 0)],
)
def test_an_advance_is_kept_with_or_without_a_fee_and_only_a_paid_one_is_money(
    demo: TestClient, advance: int | None, paid: bool, lines: int
) -> None:
    case = file(demo, advance_paise=advance, advance_paid=paid)
    assert case["fee"] is None
    assert case["advance_paise"] == advance
    assert case["advance_paid"] == (None if advance is None else paid)
    assert len(case["ledger"]) == lines
    assert case["paid_paise"] == (advance if paid else 0)


def test_a_fee_agreed_later_keeps_the_advance_named_at_filing(demo: TestClient) -> None:
    case = file(demo, advance_paise=300_000)
    fee = {"kind": "fixed", "total_paise": 2_000_000}
    r = demo.put(f"/api/cases/{case['id']}/fee", json=fee)
    assert r.json()["fee"]["advance_paise"] == 300_000


@pytest.mark.parametrize(
    ("fee", "kept"),
    [
        ({"kind": "per_appearance", "appearance_fee_paise": 100_000}, (100_000, None)),  # Variable
        ({"kind": "fixed", "total_paise": 1_500_000}, (None, 1_500_000)),  # Fixed
    ],
)
def test_the_cards_two_fee_choices(
    demo: TestClient, fee: Json, kept: tuple[int | None, int | None]
) -> None:
    saved = file(demo, fee=fee)["fee"]
    assert saved["kind"] == fee["kind"]
    assert (saved["appearance_fee_paise"], saved["total_paise"]) == kept


def test_a_patch_changes_only_what_was_sent_and_keeps_the_old_value(
    demo: TestClient, test_engine: AsyncEngine
) -> None:
    case = file(demo)
    after = patch(
        demo,
        case["id"],
        {
            "case_number": "H.M.O.P. No. 12 of 2027",
            "court_name": "Family Court",
            "court_hall": "Hall 3",
            "opposite_advocate": "",
            "allegations": ["desertion"],
        },
    )
    assert after["case_number"] == "H.M.O.P. No. 12 of 2027"
    assert (after["court_name"], after["court_hall"]) == ("Family Court", "Hall 3")
    assert after["opposite_advocate"] is None
    assert after["allegations"] == ["desertion"]
    for untouched in ("opposite_party_phone", "opposite_advocate_phone", "client_phone"):
        assert after[untouched] == case[untouched]
    assert ("opposite_advocate", "Adv. Rani", None) in history(test_engine, case["id"])
    found = demo.get("/api/cases", params={"q": "hmop 12/2027"}).json()
    assert [c["id"] for c in found] == [case["id"]]
    ((norm,),) = rows(
        test_engine, "SELECT case_number_norm FROM cases WHERE id = :id", id=case["id"]
    )
    assert norm == "HMOP/12/2027"


def test_repeating_a_patch_adds_nothing_to_the_history(
    demo: TestClient, test_engine: AsyncEngine
) -> None:
    case = file(demo)
    patch(demo, case["id"], {"court_hall": "Hall 3"})
    patch(demo, case["id"], {"court_hall": "Hall 3"})
    assert history(test_engine, case["id"]) == [("court_hall", None, "Hall 3")]


def test_moving_the_next_date_drops_the_old_item_number(demo: TestClient) -> None:
    case = file(demo, next_date="2027-01-15", next_item_no=14)
    same = patch(demo, case["id"], {"next_date": "2027-01-15"})
    assert same["next_item_no"] == 14
    moved = patch(demo, case["id"], {"next_date": "2027-02-01"})
    assert (moved["next_date"], moved["next_item_no"]) == ("2027-02-01", None)
    assert patch(demo, case["id"], {"next_date": None})["next_date"] is None


def test_the_clients_phone_and_the_other_sides_phone_stay_apart(demo: TestClient) -> None:
    case = file(demo)
    after = patch(demo, case["id"], {"client_phone": "98000 00051", "client_language": "hi"})
    assert after["client_phone"] == "+919800000051"
    assert after["client_language"] == "hi"
    assert after["opposite_party_phone"] == "+919800000042"
    cleared = patch(demo, case["id"], {"opposite_party_phone": None})
    assert (cleared["opposite_party_phone"], cleared["client_phone"]) == (None, "+919800000051")


def test_a_client_detail_needs_a_client(demo: TestClient) -> None:
    case = file(demo, client_name=None, client_phone=None)
    r = demo.patch(f"/api/cases/{case['id']}", json={"client_phone": "98000 00052"})
    assert r.status_code == 409
    assert patch(demo, case["id"], {"court_hall": "Hall 2"})["court_hall"] == "Hall 2"


def test_a_client_added_later_comes_with_their_name_or_their_phone(demo: TestClient) -> None:
    case = file(demo, client_name=None, client_phone=None)
    both = {"client_name": "Devi Murugesan", "client_phone": "98000 00052", "client_language": "ta"}
    after = patch(demo, case["id"], both)
    assert {k: after[k] for k in both} == {**both, "client_phone": "+919800000052"}
    unnamed = file(demo, client_name=None, client_phone=None)
    after = patch(demo, unnamed["id"], {"client_name": None, "client_phone": "98000 00053"})
    assert (after["client_name"], after["client_phone"]) == (None, "+919800000053")
    nobody = file(demo, client_name=None, client_phone=None)
    r = demo.patch(f"/api/cases/{nobody['id']}", json={"client_name": " "})
    assert r.status_code == 409


def test_a_client_phone_is_kept_before_the_name(demo: TestClient) -> None:
    case = file(demo, client_name=None)
    assert (case["client_name"], case["client_phone"]) == (None, "+919800000041")
    # Everything that names the client still works without one.
    hearing = demo.post(
        "/api/hearings",
        json={
            "case_id": case["id"],
            "hearing_date": "2026-12-11",
            "outcome": "adjourned",
            "next_date": "2027-01-15",
            "raw_transcript": "Adjourned to 15 January.",
        },
    ).json()
    message = demo.post(f"/api/hearings/{hearing['id']}/message", json={"language": "ta"})
    assert message.status_code == 200
    assert "None" not in message.json()["body"]
    assert demo.get("/api/briefing").status_code == 200


def test_correcting_a_party_renames_the_case_and_never_clears_it(
    demo: TestClient, test_engine: AsyncEngine
) -> None:
    case = file(demo)
    after = patch(demo, case["id"], {"respondent": "Sundaram Traders", "category": "Maintenance"})
    assert after["title"] == "Devi Murugesan vs Sundaram Traders"
    assert after["category"] == "Maintenance"
    changed = ("respondent", "Sundaram Pillai", "Sundaram Traders")
    assert changed in history(test_engine, case["id"])
    found = demo.get("/api/cases", params={"q": "traders"}).json()
    assert [c["id"] for c in found] == [case["id"]]
    for wiped in (None, " "):
        r = demo.patch(f"/api/cases/{case['id']}", json={"petitioner": wiped})
        assert r.status_code == 422


def test_correct_someone_else_on_the_case(demo: TestClient, test_engine: AsyncEngine) -> None:
    brother = {"role": "family", "relation": "brother", "phone": "98000 00066"}
    case = file(demo, contacts=[brother])
    (saved,) = case["contacts"]
    assert (saved["name"], saved["phone"]) == (None, "+919800000066")
    named = {**saved, "name": "Vishnu"}
    assert patch(demo, case["id"], {"contact": named})["contacts"] == [named]
    assert ("contact_name", None, "Vishnu") in history(test_engine, case["id"])
    # Not through another case, and nothing else of that request is saved either.
    other = file(demo)
    r = demo.patch(f"/api/cases/{other['id']}", json={"contact": named, "court_hall": "9"})
    assert r.status_code == 404
    assert demo.get(f"/api/cases/{other['id']}").json()["court_hall"] is None
    r = demo.post("/api/cases", json={**CARD, "contacts": [{"role": "family"}]})
    assert r.status_code == 422


def test_another_diary_cannot_edit_the_case(
    demo: TestClient, settings: Settings, new_client: Callable[[Settings], TestClient]
) -> None:
    case = file(demo)
    other = new_client(settings)
    assert other.post("/api/session/demo").status_code == 200
    r = other.patch(f"/api/cases/{case['id']}", json={"court_hall": "Hall 9"})
    assert r.status_code == 404
    assert demo.get(f"/api/cases/{case['id']}").json()["court_hall"] is None


def test_a_case_with_no_number_is_known_by_its_title(demo: TestClient) -> None:
    fee = {"kind": "per_appearance", "appearance_fee_paise": 100_000}
    case = file(demo, fee=fee)
    saved = demo.post(
        "/api/hearings",
        json={
            "case_id": case["id"],
            "hearing_date": "2026-12-11",
            "outcome": "adjourned",
            "next_date": "2027-01-15",
            "raw_transcript": "Adjourned to 15 January.",
            "tasks": [{"owner": "lawyer", "description": "Prepare affidavit"}],
        },
    )
    assert saved.status_code == 201, saved.text
    hearing_id = saved.json()["id"]
    for path in ("message", "fee-reminder"):
        body = demo.post(f"/api/hearings/{hearing_id}/{path}", json={"language": "en"}).json()
        assert "Devi Murugesan vs Sundaram Pillai" in body["body"]
        assert "None" not in body["body"]
        assert "assault" not in body["body"]  # case facts never go to the client
    task = next(t for t in demo.get("/api/tasks").json() if t["case_id"] == case["id"])
    assert (task["case_number"], task["case_title"]) == (None, "Devi Murugesan vs Sundaram Pillai")


def test_the_demo_diary_shows_both_new_kinds_of_case(demo: TestClient) -> None:
    cases = {c["title"]: c for c in demo.get("/api/cases").json()}
    family = cases["Lakshmi vs Karthik"]
    assert family["opposite_party_phone"] != family["client_phone"]
    assert family["opposite_advocate"] == "Adv. Meenakshi Sundaram"
    assert family["allegations"] == ["cruelty", "no maintenance paid"]
    unfiled = cases["Farida vs Salim"]
    assert (unfiled["case_number"], unfiled["next_date"]) == (None, None)
