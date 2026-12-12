"""The 7 pm fee reminder (D57, ARCHITECTURE §12): signing a phone up, the test push, and
the scheduler tick that plans and sends one push per unpaid appearance. A fake push
service stands in for the browsers' own. Fictional data only."""

import asyncio
import base64
import json
import os
import threading
import uuid
from collections.abc import Callable
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, ClassVar, cast

import http_ece
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import FastAPI
from fastapi.testclient import TestClient
from py_vapid import Vapid02
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from lawtion.api.push import get_sender
from lawtion.config import Settings
from lawtion.db.models import PushSubscription
from lawtion.db.queries import IST
from lawtion.scheduler.keys import new_pair
from lawtion.scheduler.push import fee_due_message, webpush_send
from lawtion.scheduler.tick import RETRY_AFTER, TickResult, tick

Json = dict[str, Any]
DAY = date(2026, 12, 11)  # a Friday


def at(hour: int, minute: int = 0, day: date = DAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST)


class FakePushService:
    """Answers every push with one HTTP status and keeps what was sent."""

    def __init__(self, status: int = 201) -> None:
        self.status = status
        self.sent: list[tuple[str, Json]] = []

    async def __call__(self, sub: PushSubscription, data: str, _settings: Settings) -> int:
        self.sent.append((sub.endpoint, json.loads(data)))
        return self.status

    def to(self, endpoint: str) -> list[Json]:
        return [message for e, message in self.sent if e == endpoint]


@pytest.fixture(scope="module")
def keys() -> tuple[str, str]:
    return new_pair()


@pytest.fixture
def push_settings(keys: tuple[str, str]) -> Settings:
    public, private = keys
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        env="test",
        vapid_public_key=public,
        vapid_private_key=private,  # pyright: ignore[reportArgumentType]
    )


@pytest.fixture
def lawyer(push_settings: Settings, new_client: Callable[[Settings], TestClient]) -> TestClient:
    c = new_client(push_settings)
    assert c.post("/api/session/demo").status_code == 200
    return c


def endpoint() -> str:
    return f"https://fcm.googleapis.com/fcm/send/{uuid.uuid4()}"


def sign_up(c: TestClient, url: str | None = None) -> str:
    url = url or endpoint()
    body = {"endpoint": url, "keys": {"p256dh": "BPhoneKey", "auth": "secret"}}
    r = c.post("/api/push/subscription", json={**body, "device_label": "Pixel 7 Chrome"})
    assert r.status_code == 204, r.text
    return url


def rows(engine: AsyncEngine, sql: str, **params: Any) -> list[Any]:
    async def run() -> list[Any]:
        async with engine.begin() as conn:
            result = await conn.execute(text(sql), params)
            return list(result.all()) if result.returns_rows else []

    return asyncio.run(run())


def run_tick(
    engine: AsyncEngine, settings: Settings, now: datetime, send: FakePushService
) -> TickResult:
    async def go() -> TickResult:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            return await tick(session, settings, now, send)

    return asyncio.run(go())


def unpaid_appearance(c: TestClient, engine: AsyncEngine, saved_at: datetime) -> tuple[str, str]:
    """A case with a ₹1,500 appearance fee charged for a hearing on DAY, saved at `saved_at`.
    The charge is written directly so its time is the test's, not the clock's."""
    r = c.post(
        "/api/cases",
        json={
            "case_number": f"O.S. No. {uuid.uuid4().int % 9000 + 100} of 2026",
            "petitioner": "Murugan",
            "respondent": "Selvi",
            "client_name": "Murugan",
            "client_phone": "+919800000011",
            "client_language": "ta",
            "fee": {"kind": "per_appearance", "appearance_fee_paise": 150_000},
        },
    )
    assert r.status_code == 201, r.text
    case_id = r.json()["id"]
    h = c.post(
        "/api/hearings",
        json={
            "case_id": case_id,
            "hearing_date": DAY.isoformat(),
            "outcome": "adjourned",
            "next_date": "2027-01-15",
            "raw_transcript": "Murugan versus Selvi adjourned to 15 January.",
            "appeared": False,  # no charge from the clock; the test writes its own
        },
    )
    assert h.status_code == 201, h.text
    hearing_id = h.json()["id"]
    workspace_id = c.get("/api/workspace").json()["id"]
    rows(
        engine,
        "INSERT INTO ledger_entry (id, workspace_id, case_id, kind, amount_paise, occurred_on,"
        " recorded_at, hearing_entry_id) VALUES (gen_random_uuid(), :w, :c, 'appearance_fee',"
        " 150000, :d, :at, :h)",
        w=uuid.UUID(workspace_id),
        c=uuid.UUID(case_id),
        d=DAY,
        at=saved_at,
        h=uuid.UUID(hearing_id),
    )
    return case_id, hearing_id


def reminders(engine: AsyncEngine, hearing_id: str) -> list[Any]:
    return rows(
        engine,
        "SELECT status, attempts, last_error FROM notification WHERE dedup_key = :k",
        k=f"fee_due:{hearing_id}",
    )


# --- keys and set-up -----------------------------------------------------------------------


def test_a_new_key_pair_signs_the_way_pywebpush_does(keys: tuple[str, str]) -> None:
    public, private = keys
    vapid = Vapid02.from_string(private_key=private)
    headers = vapid.sign({"sub": "https://lawtion.vercel.app", "aud": "https://fcm.googleapis.com"})
    assert public in headers["Authorization"]  # the browser checks pushes against this key


def test_without_keys_push_says_key_not_set(client: TestClient) -> None:
    assert client.post("/api/session/demo").status_code == 200
    push = client.get("/api/capabilities").json()["push"]
    assert push == {"provider": "webpush", "configured": False, "detail": push["detail"]}
    assert "key not set" in push["detail"]
    assert client.get("/api/push/public-key").json() == {"public_key": None}
    body = {"endpoint": endpoint(), "keys": {"p256dh": "k", "auth": "a"}}
    assert client.post("/api/push/subscription", json=body).status_code == 503
    assert client.post("/api/push/test").status_code == 503
    # Switching off always works.
    assert client.request("DELETE", "/api/push/subscription", json=body).status_code == 204


def test_with_keys_the_phone_gets_the_public_key(lawyer: TestClient, keys: tuple[str, str]) -> None:
    assert lawyer.get("/api/capabilities").json()["push"]["configured"] is True
    assert lawyer.get("/api/push/public-key").json() == {"public_key": keys[0]}


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data",
        "http://fcm.googleapis.com/fcm/send/x",
        "https://evil.example/fcm.googleapis.com",
        "https://fcm.googleapis.com.evil.example/x",
        "https://localhost:8000/api/health",
    ],
)
def test_only_a_browser_push_service_can_be_signed_up(lawyer: TestClient, url: str) -> None:
    body = {"endpoint": url, "keys": {"p256dh": "k", "auth": "a"}}
    assert lawyer.post("/api/push/subscription", json=body).status_code == 422


@pytest.mark.parametrize(
    "url",
    [
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/abc",
        "https://wns2-par02p.notify.windows.com/w/?token=abc",
    ],
)
def test_the_browsers_push_services_are_accepted(lawyer: TestClient, url: str) -> None:
    sign_up(lawyer, url.replace("abc", str(uuid.uuid4())))


def test_a_phone_moves_to_the_diary_it_signs_up_from(
    push_settings: Settings,
    new_client: Callable[[Settings], TestClient],
    test_engine: AsyncEngine,
) -> None:
    first, second = new_client(push_settings), new_client(push_settings)
    for c in (first, second):
        assert c.post("/api/session/demo").status_code == 200
    url = sign_up(first)
    sign_up(second, url)
    (row,) = rows(
        test_engine, "SELECT workspace_id FROM push_subscription WHERE endpoint = :e", e=url
    )
    assert str(row.workspace_id) == second.get("/api/workspace").json()["id"]
    body = {"endpoint": url}
    # Only the diary it belongs to can sign it out.
    assert first.request("DELETE", "/api/push/subscription", json=body).status_code == 204
    assert rows(test_engine, "SELECT 1 FROM push_subscription WHERE endpoint = :e", e=url)
    assert second.request("DELETE", "/api/push/subscription", json=body).status_code == 204
    assert not rows(test_engine, "SELECT 1 FROM push_subscription WHERE endpoint = :e", e=url)


def test_the_test_push_reaches_the_phone_and_forgets_a_gone_one(
    lawyer: TestClient, test_engine: AsyncEngine
) -> None:
    url = sign_up(lawyer)
    service = FakePushService(201)
    cast(FastAPI, lawyer.app).dependency_overrides[get_sender] = lambda: service
    assert lawyer.post("/api/push/test").json() == {"sent": 1}
    (message,) = service.to(url)
    assert message["title"] == "Notifications are on"
    assert message["url"] == "/settings"

    service.status = 410  # the phone signed out of push in the browser
    assert lawyer.post("/api/push/test").json() == {"sent": 0}
    assert not rows(test_engine, "SELECT 1 FROM push_subscription WHERE endpoint = :e", e=url)


# --- the 7 pm tick -------------------------------------------------------------------------


def test_at_7_pm_one_push_per_unpaid_appearance_with_no_names(
    lawyer: TestClient, test_engine: AsyncEngine, push_settings: Settings
) -> None:
    url = sign_up(lawyer)
    case_id, hearing_id = unpaid_appearance(lawyer, test_engine, saved_at=at(12))
    service = FakePushService()

    assert run_tick(test_engine, push_settings, at(18, 59), service).ran
    assert service.to(url) == []  # not before 7 pm
    assert reminders(test_engine, hearing_id) == []

    run_tick(test_engine, push_settings, at(19, 0), service)
    (message,) = service.to(url)
    assert message == {
        "title": "Fee not paid yet",
        "body": "Payment for your last court appearance isn't in. Draft a message?",
        "url": f"/cases/{case_id}?remind={hearing_id}",
        "tag": f"fee_due:{hearing_id}",
    }
    assert "Murugan" not in json.dumps(message)  # lock screens are public
    assert [r.status for r in reminders(test_engine, hearing_id)] == ["sent"]

    # Every later tick that evening: nothing more for this hearing.
    run_tick(test_engine, push_settings, at(19, 1), service)
    run_tick(test_engine, push_settings, at(22, 30), service)
    assert len(service.to(url)) == 1


def test_no_push_for_a_paid_fee_a_late_save_or_a_diary_without_a_phone(
    lawyer: TestClient,
    push_settings: Settings,
    new_client: Callable[[Settings], TestClient],
    test_engine: AsyncEngine,
) -> None:
    url = sign_up(lawyer)
    _, paid = unpaid_appearance(lawyer, test_engine, saved_at=at(11))
    r = lawyer.post(
        f"/api/hearings/{paid}/payment", json={"method": "cash", "action_id": str(uuid.uuid4())}
    )
    assert r.status_code == 201, r.text
    # Saved at 7:30 pm: the lawyer was just asked "Did Murugan pay?" on screen.
    _, late = unpaid_appearance(lawyer, test_engine, saved_at=at(19, 30))
    # Saved the day before for this day's date: not "the hearing day" any more.
    _, early = unpaid_appearance(lawyer, test_engine, saved_at=at(12, day=DAY - timedelta(days=1)))

    no_phone = new_client(push_settings)
    assert no_phone.post("/api/session/demo").status_code == 200
    _, unsigned = unpaid_appearance(no_phone, test_engine, saved_at=at(12))

    service = FakePushService()
    run_tick(test_engine, push_settings, at(20), service)
    assert service.to(url) == []
    for hearing_id in (paid, late, early, unsigned):
        assert reminders(test_engine, hearing_id) == []


def test_a_failed_push_is_retried_then_skipped_once_paid(
    lawyer: TestClient, test_engine: AsyncEngine, push_settings: Settings
) -> None:
    url = sign_up(lawyer)
    _, hearing_id = unpaid_appearance(lawyer, test_engine, saved_at=at(10))

    down = FakePushService(503)
    run_tick(test_engine, push_settings, at(19, 0), down)
    assert len(down.to(url)) == 1
    ((status, attempts, last_error),) = reminders(test_engine, hearing_id)
    assert (status, attempts, last_error) == ("pending", 1, "503")

    # Not retried before its time.
    run_tick(test_engine, push_settings, at(19, 1), down)
    assert len(down.to(url)) == 1

    # Paid in the meantime: the retry is dropped, not sent.
    r = lawyer.post(
        f"/api/hearings/{hearing_id}/payment",
        json={"method": "upi", "action_id": str(uuid.uuid4())},
    )
    assert r.status_code == 201, r.text
    up = FakePushService()
    retry_at = at(19, 0) + RETRY_AFTER + timedelta(minutes=1)
    run_tick(test_engine, push_settings, retry_at, up)
    assert up.to(url) == []
    assert [r.status for r in reminders(test_engine, hearing_id)] == ["skipped"]


def test_a_phone_gone_from_push_is_forgotten_and_the_reminder_skipped(
    lawyer: TestClient, test_engine: AsyncEngine, push_settings: Settings
) -> None:
    url = sign_up(lawyer)
    _, hearing_id = unpaid_appearance(lawyer, test_engine, saved_at=at(9))
    run_tick(test_engine, push_settings, at(19, 0), FakePushService(410))
    assert not rows(test_engine, "SELECT 1 FROM push_subscription WHERE endpoint = :e", e=url)
    # Its only phone is gone: kept pending for a retry, then nobody to send to.
    later = at(19, 0) + RETRY_AFTER + timedelta(minutes=1)
    run_tick(test_engine, push_settings, later, FakePushService())
    assert [r.status for r in reminders(test_engine, hearing_id)] == ["skipped"]


def test_deleting_the_diary_removes_its_phones_and_reminders(
    lawyer: TestClient, test_engine: AsyncEngine, push_settings: Settings
) -> None:
    sign_up(lawyer)
    unpaid_appearance(lawyer, test_engine, saved_at=at(12))
    run_tick(test_engine, push_settings, at(19, 0), FakePushService())
    workspace_id = uuid.UUID(lawyer.get("/api/workspace").json()["id"])
    assert lawyer.delete("/api/workspace").status_code == 204
    for table in ("push_subscription", "notification"):
        sql = f"SELECT 1 FROM {table} WHERE workspace_id = :w"  # noqa: S608  (fixed names)
        assert not rows(test_engine, sql, w=workspace_id)


# --- the real pywebpush call, against a stand-in push service ----------------------------


class _PushService(BaseHTTPRequestHandler):
    """Takes one push the way FCM or Apple would: 201 Created, keeping what arrived."""

    received: ClassVar[list[tuple[dict[str, str], bytes]]] = []

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        _PushService.received.append(({k.lower(): v for k, v in self.headers.items()}, body))
        self.send_response(201)
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # quiet: no request log
        pass


def test_a_real_push_is_signed_with_our_key_and_only_the_phone_can_read_it(
    push_settings: Settings, keys: tuple[str, str]
) -> None:
    # The phone's own keys, as a browser makes them for `pushManager.subscribe`.
    phone = ec.generate_private_key(ec.SECP256R1())
    phone_public = phone.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    auth = os.urandom(16)
    b64 = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()  # noqa: E731

    server = HTTPServer(("127.0.0.1", 0), _PushService)
    threading.Thread(target=server.handle_request, daemon=True).start()
    sub = PushSubscription(
        endpoint=f"http://127.0.0.1:{server.server_port}/push/phone-1",
        p256dh=b64(phone_public),
        auth=b64(auth),
    )
    message = fee_due_message("case-1", "hearing-1")
    try:
        status = asyncio.run(webpush_send(sub, message.to_json(), push_settings))
    finally:
        server.server_close()

    assert status == 201
    ((headers, body),) = _PushService.received
    # Signed with our VAPID key: the browser drops pushes signed with any other.
    assert f"k={keys[0]}" in headers["authorization"]
    assert headers["content-encoding"] == "aes128gcm"
    assert int(headers["ttl"]) == 12 * 3600
    assert b"Fee not paid yet" not in body  # encrypted on the wire
    plain = http_ece.decrypt(body, private_key=phone, auth_secret=auth, version="aes128gcm")
    assert json.loads(plain) == json.loads(message.to_json())
