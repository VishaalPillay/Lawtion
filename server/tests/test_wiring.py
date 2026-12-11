"""Workstream B's pieces wired into the API: extract, correct, STT, workspace and consent."""

import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.websockets import WebSocketDisconnect

import lawtion.api.drafts as drafts_api
import lawtion.api.stt as stt_api
from lawtion.config import Settings
from lawtion.domain.schemas import InputLanguage, Language
from lawtion.providers.base import ProviderError

Json = dict[str, Any]

TEXT = "Ramesh versus Suresh, adjourned to 14th January for evidence."


@pytest.fixture
def demo(client: TestClient) -> TestClient:
    assert client.post("/api/session/demo").status_code == 200
    # Demo diaries start with AI on; these tests turn it on themselves where they need it.
    assert client.patch("/api/workspace", json={"ai_consent": False}).status_code == 200
    return client


@pytest.fixture
def keyed(settings: Settings, new_client: Callable[[Settings], TestClient]) -> TestClient:
    """A client whose settings have a Sarvam key (fake; the providers themselves are patched)."""
    return new_client(settings.model_copy(update={"sarvam_api_key": SecretStr("test-key")}))


# --- /api/drafts/extract ---


def test_extract_works_without_a_session_rules_only(client: TestClient) -> None:
    res = client.post("/api/drafts/extract", json={"transcript": TEXT, "today": "2026-11-28"})
    assert res.status_code == 200
    draft = res.json()
    assert draft["outcome"]["value"] == "adjourned"
    assert draft["next_date"]["value"] == "2027-01-14"
    assert draft["case_match"]["status"] == "none"


def test_extract_matches_the_callers_cases(demo: TestClient) -> None:
    cases = demo.get("/api/cases", params={"q": "412"}).json()
    res = demo.post(
        "/api/drafts/extract",
        json={
            "transcript": "O.S. 412 of 2025, adjourned to 14th January for evidence.",
            "today": "2026-11-28",
        },
    )
    match = res.json()["case_match"]
    assert match["status"] == "matched"
    assert match["case_id"] == cases[0]["id"]


def test_extract_never_writes(demo: TestClient) -> None:
    before = demo.get("/api/cases").json()
    demo.post("/api/drafts/extract", json={"transcript": TEXT})
    assert demo.get("/api/cases").json() == before
    assert demo.get("/api/tasks").json() == demo.get("/api/tasks").json()


class _FakeLlm:
    name = "fake"
    model = "fake-1"

    def __init__(self) -> None:
        self.calls = 0

    async def complete_json(
        self, *, system: str, user: str, schema: dict[str, object], **_: object
    ) -> str:
        self.calls += 1
        return json.dumps(
            {
                "outcome": "adjourned",
                "outcome_evidence": "adjourned",
                "next_date": "2027-01-14",
                "next_date_evidence": "14th January",
                "year_spoken": False,
                "next_purpose": "Evidence",
                "next_purpose_evidence": "evidence",
                "directions": [],
                "tasks": [],
            }
        )


def test_llm_runs_only_with_ai_consent(demo: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    llm = _FakeLlm()
    monkeypatch.setattr(drafts_api, "get_llm", lambda _settings: llm)
    # No posting words, so rules + classifiers stay unsure and the LLM is worth asking.
    unsure = "Ramesh versus Suresh, the judge gave 14th January for evidence."
    body = {"transcript": unsure, "today": "2026-11-28"}

    assert demo.post("/api/drafts/extract", json=body).status_code == 200
    assert llm.calls == 0, "no consent: nothing may reach the provider"

    assert demo.patch("/api/workspace", json={"ai_consent": True}).status_code == 200
    draft = demo.post("/api/drafts/extract", json=body).json()
    assert llm.calls == 1
    assert draft["extraction_source"] in {"llm", "merged"}


def test_llm_never_runs_without_a_session(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm = _FakeLlm()
    monkeypatch.setattr(drafts_api, "get_llm", lambda _settings: llm)
    client.post("/api/drafts/extract", json={"transcript": TEXT})
    assert llm.calls == 0


# --- /api/drafts/correct ---


def extract_draft(client: TestClient) -> Json:
    res = client.post("/api/drafts/extract", json={"transcript": TEXT, "today": "2026-11-28"})
    return res.json()


def test_correct_changes_the_date(client: TestClient) -> None:
    draft = extract_draft(client)
    res = client.post(
        "/api/drafts/correct",
        json={
            "draft": draft,
            "utterance": "change the date to 15 January 2027",
            "today": "2026-11-28",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["understood"] is True
    assert "next_date" in body["changed"]
    assert body["draft"]["next_date"]["value"] == "2027-01-15"
    assert body["draft"]["next_date"]["evidence"], "the lawyer's words are the evidence"


def test_correct_not_understood_leaves_the_draft_alone(client: TestClient) -> None:
    draft = extract_draft(client)
    body = client.post(
        "/api/drafts/correct", json={"draft": draft, "utterance": "banana", "today": "2026-11-28"}
    ).json()
    assert body["understood"] is False
    assert body["changed"] == []
    assert body["message"]
    assert body["draft"] == draft


def test_correct_rejects_an_empty_utterance(client: TestClient) -> None:
    draft = extract_draft(client)
    assert (
        client.post("/api/drafts/correct", json={"draft": draft, "utterance": ""}).status_code
        == 422
    )


# --- /api/workspace ---


def test_workspace_consent_roundtrip(client: TestClient) -> None:
    demo = client
    assert demo.post("/api/session/demo").status_code == 200
    # The demo diary is fictional, so AI starts on; the lawyer can still turn it off.
    assert demo.get("/api/workspace").json()["ai_consent"] is True
    assert demo.patch("/api/workspace", json={"ai_consent": False}).json()["ai_consent"] is False
    assert demo.get("/api/workspace").json()["ai_consent"] is False
    assert demo.patch("/api/workspace", json={"ai_consent": True}).json()["ai_consent"] is True


def test_workspace_routes_need_a_session(client: TestClient) -> None:
    assert client.get("/api/workspace").status_code == 401
    assert client.patch("/api/workspace", json={"ai_consent": True}).status_code == 401
    assert client.delete("/api/workspace").status_code == 401


def test_delete_workspace_removes_everything_and_ends_the_session(demo: TestClient) -> None:
    case_id = demo.get("/api/cases").json()[0]["id"]
    res = demo.delete("/api/workspace")
    assert res.status_code == 204
    assert "lawtion_session" in res.headers["set-cookie"]
    assert demo.get(f"/api/cases/{case_id}").status_code == 401
    assert demo.get("/api/cases").status_code == 401


def test_delete_does_not_touch_other_workspaces(
    settings: Settings, demo: TestClient, new_client: Callable[[Settings], TestClient]
) -> None:
    other = new_client(settings)
    other.post("/api/session/demo")
    demo.delete("/api/workspace")
    assert len(other.get("/api/cases").json()) == 5


# --- POST /api/stt ---


class _FakeStt:
    name = "fake-stt"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.seen: tuple[bytes, Language, str] | None = None

    async def transcribe(self, audio: bytes, *, language: Language, mime: str) -> str:
        if self.fail:
            raise ProviderError("down")
        self.seen = (audio, language, mime)
        return "adjourned to 14th January"


def upload(c: TestClient, data: bytes = b"RIFFxxxx", language: str = "ta") -> Any:
    return c.post(
        "/api/stt",
        files={"audio": ("clip.wav", data, "audio/wav")},
        data={"language": language},
    )


def test_stt_without_a_key_says_key_not_set(demo: TestClient) -> None:
    res = upload(demo)
    assert res.status_code == 503
    assert res.json()["detail"] == "key not set"


def test_stt_needs_consent_even_with_a_key(
    keyed: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeStt()
    monkeypatch.setattr(stt_api, "get_stt_with_fallback", lambda _s, **_kw: fake)
    c = keyed
    assert upload(c).status_code == 403  # no session
    c.post("/api/session/demo")
    c.patch("/api/workspace", json={"ai_consent": False})
    assert upload(c).status_code == 403  # session, but no consent
    assert fake.seen is None, "audio must not reach the provider without consent"


def test_stt_transcribes_with_key_and_consent(
    keyed: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeStt()
    monkeypatch.setattr(stt_api, "get_stt_with_fallback", lambda _s, **_kw: fake)
    c = keyed
    c.post("/api/session/demo")
    c.patch("/api/workspace", json={"ai_consent": True})
    res = upload(c)
    assert res.status_code == 200
    assert res.json() == {"text": "adjourned to 14th January", "provider": "fake-stt"}
    assert fake.seen == (b"RIFFxxxx", Language.ta, "audio/wav")


def test_stt_provider_failure_is_502_and_empty_or_huge_audio_rejected(
    keyed: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeStt(fail=True)
    monkeypatch.setattr(stt_api, "get_stt_with_fallback", lambda _s, **_kw: fake)
    c = keyed
    c.post("/api/session/demo")
    c.patch("/api/workspace", json={"ai_consent": True})
    assert upload(c).status_code == 502
    assert upload(c, data=b"").status_code == 422
    monkeypatch.setattr(stt_api, "MAX_AUDIO_BYTES", 4)
    assert upload(c, data=b"12345").status_code == 413


# --- WS /ws/stt ---


def test_ws_without_a_key_sends_key_not_set_and_closes(client: TestClient) -> None:
    with client.websocket_connect("/ws/stt?lang=en-IN") as ws:
        assert ws.receive_json() == {"type": "error", "message": "key not set"}
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_ws_needs_consent(keyed: TestClient) -> None:
    c = keyed
    c.post("/api/session/demo")
    c.patch("/api/workspace", json={"ai_consent": False})
    with c.websocket_connect("/ws/stt") as ws:
        assert ws.receive_json() == {"type": "error", "message": "AI consent not given"}
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_ws_relays_partial_and_final(keyed: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: Json = {}

    async def fake_relay(client: Any, send: Any, **kw: Any) -> str:
        seen.update(kw)
        audio = b""
        async for m in client:
            if isinstance(m, bytes):
                audio += m
            else:
                break  # the {"type":"stop"} message
        await send({"type": "partial", "text": "adjourned"})
        await send({"type": "final", "text": "adjourned to 14th January"})
        seen["audio"] = audio
        return "adjourned to 14th January"

    monkeypatch.setattr(stt_api, "relay", fake_relay)
    c = keyed
    c.post("/api/session/demo")
    c.patch("/api/workspace", json={"ai_consent": True})
    with c.websocket_connect("/ws/stt?lang=ta-IN&sample_rate=16000") as ws:
        ws.send_bytes(b"\x00\x01" * 8)
        ws.send_text(json.dumps({"type": "stop"}))
        assert ws.receive_json() == {"type": "partial", "text": "adjourned"}
        assert ws.receive_json() == {"type": "final", "text": "adjourned to 14th January"}
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert seen["language"] is InputLanguage.ta
    assert [e.name for e in seen["engines"]] == ["sarvam"]
    # Court words only: the mic wasn't opened from a case, so no diary names go out.
    assert "vakalat" in seen["keyterms"]
    assert "Ramesh Kumar" not in seen["keyterms"]
    assert seen["audio"] == b"\x00\x01" * 8


def test_ws_provider_failure_closes_cleanly(
    keyed: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def failing_relay(client: Any, send: Any, **kw: Any) -> str:
        await send({"type": "error", "message": "Live transcription unavailable"})
        raise ProviderError("sarvam realtime failed")

    monkeypatch.setattr(stt_api, "relay", failing_relay)
    c = keyed
    c.post("/api/session/demo")
    c.patch("/api/workspace", json={"ai_consent": True})
    with c.websocket_connect("/ws/stt") as ws:
        assert ws.receive_json()["type"] == "error"
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_ws_rejects_other_sample_rates(keyed: TestClient) -> None:
    c = keyed
    c.post("/api/session/demo")
    c.patch("/api/workspace", json={"ai_consent": True})
    with c.websocket_connect("/ws/stt?sample_rate=44100") as ws:
        assert ws.receive_json()["type"] == "error"


class _PatchLlm:
    """Proposes moving the next date to 21 January 2027, as a voice-correction fallback."""

    name = "fake"
    model = "fake-1"

    def __init__(self) -> None:
        self.calls = 0

    async def complete_json(
        self, *, system: str, user: str, schema: dict[str, object], **_: object
    ) -> str:
        self.calls += 1
        return json.dumps({"field": "next_date", "next_date": "2027-01-21"})


def test_correct_uses_ai_only_with_consent(
    demo: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm = _PatchLlm()
    monkeypatch.setattr(drafts_api, "get_live_llm", lambda _settings: llm)
    draft = demo.post("/api/drafts/extract", json={"transcript": TEXT, "today": "2026-11-28"})
    body = {
        "draft": draft.json(),
        "utterance": "shift it to the 21st of jan",
        "today": "2026-11-28",
    }

    res = demo.post("/api/drafts/correct", json=body).json()
    assert llm.calls == 0, "no consent: nothing may reach the provider"
    assert res["understood"] is False

    assert demo.patch("/api/workspace", json={"ai_consent": True}).status_code == 200
    res = demo.post("/api/drafts/correct", json=body).json()
    assert llm.calls == 1
    assert res["changed"] == ["next_date"]
    assert res["draft"]["next_date"]["value"] == "2027-01-21"
