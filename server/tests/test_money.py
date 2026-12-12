"""Your diary is your bill: the fee agreed at intake, the appearance fee each saved hearing
charges, "yes, paid", the fee reminder and the payment card. Fictional data only."""

import asyncio
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from lawtion.config import Settings
from lawtion.domain.schemas import Language
from lawtion.messaging import FeeReminderFacts, draft_fee_reminder, format_rupees

Json = dict[str, Any]


def rows(engine: AsyncEngine, sql: str, **params: Any) -> list[Any]:
    async def run() -> list[Any]:
        async with engine.begin() as conn:
            result = await conn.execute(text(sql), params)
            return list(result.all()) if result.returns_rows else []

    return asyncio.run(run())


def has_rows(engine: AsyncEngine, table: str, ws_id: str) -> bool:
    sql = f"SELECT 1 FROM {table} WHERE workspace_id = :w"  # noqa: S608  (fixed table names)
    return bool(rows(engine, sql, w=ws_id))


@pytest.fixture
def demo(client: TestClient) -> TestClient:
    assert client.post("/api/session/demo").status_code == 200
    return client


def new_case(c: TestClient, **extra: Any) -> Json:
    body: Json = {
        "case_number": f"O.S. No. {uuid.uuid4().int % 9000 + 100} of 2026",
        "petitioner": "Murugan",
        "respondent": "Selvi",
        "client_name": "Murugan",
        "client_phone": "+919800000011",
        "client_language": "ta",
        "fee": {"kind": "per_appearance", "appearance_fee_paise": 150_000},
        **extra,
    }
    r = c.post("/api/cases", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def hearing(case_id: str, **extra: Any) -> Json:
    return {
        "case_id": case_id,
        "hearing_date": "2026-12-11",
        "outcome": "adjourned",
        "next_date": "2027-01-15",
        "next_purpose": "Evidence",
        "raw_transcript": "Murugan versus Selvi adjourned to 15 January.",
        **extra,
    }


def save(c: TestClient, case_id: str, **extra: Any) -> Json:
    r = c.post("/api/hearings", json=hearing(case_id, **extra))
    assert r.status_code == 201, r.text
    return r.json()


def test_a_new_case_keeps_its_fee_people_and_a_paid_advance(demo: TestClient) -> None:
    case = new_case(
        demo,
        our_side="petitioner",
        case_type="civil",
        opposite_advocate="Adv. Rani",
        opposite_advocate_phone="+919800000012",
        advance_paise=500_000,
        advance_paid=True,
        advance_method="upi",
        contacts=[{"name": "Lakshmi", "role": "family", "relation": "wife"}],
    )
    assert case["our_side"] == "petitioner"
    assert case["case_type"] == "civil"
    assert case["opposite_advocate"] == "Adv. Rani"
    assert case["fee"]["appearance_fee_paise"] == 150_000
    assert case["fee"]["advance_paise"] == 500_000
    assert case["contacts"][0]["name"] == "Lakshmi"
    assert case["contacts"][0]["role"] == "family"
    # The advance was paid, so it is a payment with a receipt: the client is in credit.
    assert (case["billed_paise"], case["paid_paise"], case["balance_paise"]) == (
        0,
        500_000,
        -500_000,
    )
    (line,) = case["ledger"]
    assert line["kind"] == "payment"
    assert line["method"] == "upi"
    assert line["receipt_no"] >= 1


def test_an_advance_named_but_not_paid_is_not_a_payment(demo: TestClient) -> None:
    case = new_case(demo, advance_paise=500_000, advance_paid=False)
    assert case["fee"]["advance_paise"] == 500_000
    assert case["ledger"] == []
    assert case["balance_paise"] == 0


@pytest.mark.parametrize("amount", ["total_paise", "appearance_fee_paise"])
def test_a_fee_is_kept_but_not_charged_until_its_kind_is_clear(
    demo: TestClient, amount: str
) -> None:
    case = new_case(demo, fee={amount: 4_000_000})
    assert case["fee"]["kind"] is None
    assert case["fee"][amount] == 4_000_000
    assert save(demo, case["id"])["fee"] is None
    assert demo.put(f"/api/cases/{case['id']}/fee", json={}).status_code == 422


def test_a_second_amount_is_kept_and_only_the_kind_is_charged(demo: TestClient) -> None:
    both = {"kind": "fixed", "total_paise": 4_000_000, "appearance_fee_paise": 150_000}
    case = new_case(demo, fee=both)
    assert {k: case["fee"][k] for k in both} == both
    assert save(demo, case["id"])["fee"] is None


def test_the_advance_is_changed_later_without_touching_the_fee(demo: TestClient) -> None:
    case = new_case(demo)
    url = f"/api/cases/{case['id']}"
    saved = demo.patch(url, json={"advance_paise": 700_000}).json()
    assert (saved["advance_paise"], saved["fee"]["advance_paise"]) == (700_000, 700_000)
    assert saved["fee"]["appearance_fee_paise"] == 150_000
    assert saved["ledger"] == []  # agreed, not paid
    # A fee agreed after the change names the changed advance.
    later = demo.put(f"{url}/fee", json={"kind": "fixed", "total_paise": 4_000_000}).json()
    assert later["fee"]["advance_paise"] == 700_000
    cleared = demo.patch(url, json={"advance_paise": None}).json()
    assert (cleared["advance_paise"], cleared["fee"]["advance_paise"]) == (None, None)


def test_a_paid_advance_needs_its_amount(demo: TestClient) -> None:
    r = demo.post(
        "/api/cases",
        json={
            "case_number": "O.S. 1 of 2026",
            "petitioner": "A",
            "respondent": "B",
            "advance_paid": True,
        },
    )
    assert r.status_code == 422


def test_a_per_appearance_fee_needs_its_amount(demo: TestClient) -> None:
    r = demo.post(
        "/api/cases",
        json={
            "case_number": "O.S. 2 of 2026",
            "petitioner": "A",
            "respondent": "B",
            "fee": {"kind": "per_appearance"},
        },
    )
    assert r.status_code == 422


def test_saving_a_hearing_charges_the_appearance_fee(demo: TestClient) -> None:
    case = new_case(demo)
    saved = save(demo, case["id"])
    assert saved["appeared"] is True
    assert saved["fee"] == {"amount_paise": 150_000, "paid": False, "receipt_no": None}
    detail = demo.get(f"/api/cases/{case['id']}").json()
    assert detail["billed_paise"] == 150_000
    assert detail["balance_paise"] == 150_000
    assert detail["history"][0]["fee"]["paid"] is False


def test_a_day_the_lawyer_did_not_appear_charges_nothing(demo: TestClient) -> None:
    case = new_case(demo)
    saved = save(demo, case["id"], appeared=False)
    assert saved["appeared"] is False
    assert saved["fee"] is None
    assert demo.get(f"/api/cases/{case['id']}").json()["billed_paise"] == 0


def test_a_case_without_a_fee_charges_nothing(demo: TestClient) -> None:
    case = new_case(demo, fee=None)
    assert save(demo, case["id"])["fee"] is None


def test_yes_paid_records_the_fee_once_with_the_next_receipt(demo: TestClient) -> None:
    case = new_case(demo)
    saved = save(demo, case["id"])
    first = demo.post(f"/api/hearings/{saved['id']}/payment", json={"method": "upi"})
    assert first.status_code == 201, first.text
    paid = first.json()
    assert paid["amount_paise"] == 150_000
    assert paid["method"] == "upi"
    assert paid["hearing_entry_id"] == saved["id"]
    # Tapping it again does not take the fee twice.
    again = demo.post(f"/api/hearings/{saved['id']}/payment", json={}).json()
    assert again["id"] == paid["id"]
    detail = demo.get(f"/api/cases/{case['id']}").json()
    assert detail["balance_paise"] == 0
    assert detail["history"][0]["fee"] == {
        "amount_paise": 150_000,
        "paid": True,
        "receipt_no": paid["receipt_no"],
    }


def test_receipts_count_up_without_gaps(demo: TestClient) -> None:
    case = new_case(demo)
    numbers = [
        demo.post(
            "/api/payments", json={"case_id": case["id"], "amount_paise": 10_000 * (i + 1)}
        ).json()["receipt_no"]
        for i in range(3)
    ]
    assert numbers == list(range(numbers[0], numbers[0] + 3))


def test_a_payment_retried_with_its_action_id_is_saved_once(
    demo: TestClient, test_engine: AsyncEngine
) -> None:
    case = new_case(demo)
    body = {
        "case_id": case["id"],
        "amount_paise": 200_000,
        "method": "cash",
        "action_id": str(uuid.uuid4()),
    }
    a = demo.post("/api/payments", json=body).json()
    b = demo.post("/api/payments", json=body).json()
    assert a["id"] == b["id"]
    assert (
        len(rows(test_engine, "SELECT 1 FROM ledger_entry WHERE case_id = :c", c=case["id"])) == 1
    )


def test_a_payment_for_another_cases_hearing_is_refused(demo: TestClient) -> None:
    one, two = new_case(demo), new_case(demo)
    saved = save(demo, one["id"])
    r = demo.post(
        "/api/payments",
        json={"case_id": two["id"], "amount_paise": 150_000, "hearing_entry_id": saved["id"]},
    )
    assert r.status_code == 422


def test_payments_stay_in_their_workspace(
    demo: TestClient, settings: Settings, new_client: Callable[[Settings], TestClient]
) -> None:
    case = new_case(demo)
    saved = save(demo, case["id"])
    other = new_client(settings)
    assert other.post("/api/session/demo").status_code == 200
    assert other.post(f"/api/hearings/{saved['id']}/payment", json={}).status_code == 404
    assert (
        other.post("/api/payments", json={"case_id": case["id"], "amount_paise": 100}).status_code
        == 404
    )
    assert (
        other.post(f"/api/hearings/{saved['id']}/fee-reminder", json={"language": "en"}).status_code
        == 404
    )


def test_the_fee_reminder_names_the_amount_and_day_in_the_clients_language(
    demo: TestClient,
) -> None:
    case = new_case(demo)
    saved = save(demo, case["id"])
    ta = demo.post(f"/api/hearings/{saved['id']}/fee-reminder", json={"language": "ta"}).json()
    assert "₹1,500" in ta["body"]
    assert "Murugan" in ta["body"]
    assert case["case_number"] in ta["body"]
    assert "டிசம்பர்" in ta["body"]  # the hearing's month, in Tamil
    assert ta["flags"] == []
    assert ta["source"] == "template"
    assert "₹1,500" in ta["gloss_en"]
    assert "Friday, 11 December 2026" in ta["gloss_en"]


def test_no_fee_no_reminder_and_no_payment(demo: TestClient) -> None:
    case = new_case(demo)
    saved = save(demo, case["id"], appeared=False)
    assert demo.post(f"/api/hearings/{saved['id']}/payment", json={}).status_code == 409
    r = demo.post(f"/api/hearings/{saved['id']}/fee-reminder", json={"language": "en"})
    assert r.status_code == 409


def test_a_new_fee_applies_from_the_next_appearance(demo: TestClient) -> None:
    case = new_case(demo, advance_paise=300_000)
    save(demo, case["id"])
    r = demo.put(
        f"/api/cases/{case['id']}/fee",
        json={"kind": "per_appearance", "appearance_fee_paise": 200_000},
    )
    assert r.status_code == 200, r.text
    assert r.json()["fee"]["appearance_fee_paise"] == 200_000
    assert r.json()["fee"]["advance_paise"] == 300_000  # the advance carries over
    save(demo, case["id"], hearing_date="2027-01-15", next_date="2027-02-10")
    detail = demo.get(f"/api/cases/{case['id']}").json()
    assert sorted(h["fee"]["amount_paise"] for h in detail["history"]) == [150_000, 200_000]
    assert detail["billed_paise"] == 350_000


def test_the_ledger_is_append_only(demo: TestClient, test_engine: AsyncEngine) -> None:
    case = new_case(demo)
    save(demo, case["id"])
    with pytest.raises(DBAPIError, match="append-only"):
        rows(
            test_engine, "UPDATE ledger_entry SET amount_paise = 1 WHERE case_id = :c", c=case["id"]
        )


def test_the_diary_carries_the_money(demo: TestClient) -> None:
    case = new_case(demo)
    save(demo, case["id"])
    diary = demo.get("/api/diary").json()
    (mine,) = [c for c in diary["cases"] if c["id"] == case["id"]]
    assert mine["balance_paise"] == 150_000
    assert mine["history"][0]["fee"]["amount_paise"] == 150_000


def test_deleting_the_workspace_takes_its_money_and_contacts(
    demo: TestClient, test_engine: AsyncEngine
) -> None:
    ws = demo.get("/api/workspace").json()["id"]
    case = new_case(demo, advance_paise=1_000, advance_paid=True, contacts=[{"name": "Kavya"}])
    saved = save(demo, case["id"])
    demo.post(f"/api/hearings/{saved['id']}/payment", json={})
    for table in ("ledger_entry", "fee_agreement", "case_contact"):
        assert has_rows(test_engine, table, ws), table
    assert demo.delete("/api/workspace").status_code == 204
    for table in ("ledger_entry", "fee_agreement", "case_contact"):
        assert not has_rows(test_engine, table, ws), table


def test_a_task_can_be_added_by_hand(demo: TestClient) -> None:
    case = new_case(demo)
    r = demo.post(
        "/api/tasks",
        json={
            "case_id": case["id"],
            "owner": "lawyer",
            "description": " Get certified copy ",
            "due_before": "2027-01-10",
        },
    )
    assert r.status_code == 201, r.text
    task = r.json()
    assert task["description"] == "Get certified copy"
    assert task["status"] == "open"
    listed = demo.get("/api/tasks", params={"case_id": case["id"]}).json()
    assert [t["id"] for t in listed] == [task["id"]]
    assert (
        demo.post(
            "/api/tasks", json={"case_id": str(uuid.uuid4()), "owner": "lawyer", "description": "x"}
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    ("paise", "shown"),
    [(150_000, "₹1,500"), (10_000_000, "₹1,00,000"), (125_050, "₹1,250.50"), (100, "₹1")],
)
def test_rupees_are_written_the_indian_way(paise: int, shown: str) -> None:
    assert format_rupees(paise) == shown


@pytest.mark.parametrize("language", list(Language))
def test_every_language_has_a_fee_reminder_that_checks_itself(language: Language) -> None:
    from datetime import date

    draft = draft_fee_reminder(
        FeeReminderFacts(
            client_name="Murugan",
            case_label="O.S. No. 412 of 2025",
            hearing_date=date(2026, 12, 11),
            amount_paise=150_000,
        ),
        language,
    )
    assert draft.flags == []
    assert "₹1,500" in draft.body
    assert (draft.gloss_en is None) is (language is Language.en)
