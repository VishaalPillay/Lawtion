"""Groq Whisper STT: the batch provider, the chunked `/ws/stt` relay, and the route on Groq."""

import asyncio
import contextlib
import itertools
import json
import wave
from collections.abc import AsyncIterator, Callable
from io import BytesIO
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.websockets import WebSocketDisconnect

from lawtion.config import Settings
from lawtion.domain.schemas import InputLanguage, Language
from lawtion.providers.base import ProviderError
from lawtion.providers.factory import get_stt
from lawtion.providers.groq import GroqWhisperStt, pcm_to_wav
from lawtion.providers.registry import get_capabilities
from lawtion.speech.chunked import BYTES_PER_SECOND, ChunkedStt
from lawtion.speech.relay import relay

# --- the batch provider ---------------------------------------------------------------


def test_pcm_to_wav_is_16k_mono_16bit() -> None:
    wav = pcm_to_wav(b"\x01\x00" * 1600)
    with wave.open(BytesIO(wav)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        assert w.getnframes() == 1600


async def test_groq_stt_sends_model_language_and_prompt() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["auth"] = req.headers["authorization"]
        seen["body"] = req.content
        return httpx.Response(200, json={"text": " adjourned to 14 January "})

    stt = GroqWhisperStt(
        "k", model="whisper-large-v3-turbo", transport=httpx.MockTransport(handler)
    )
    text = await stt.transcribe(b"RIFF", language=Language.ta, mime="audio/wav")
    assert text == "adjourned to 14 January"
    assert seen["url"].endswith("/openai/v1/audio/transcriptions")
    assert seen["auth"] == "Bearer k"
    body = seen["body"]
    assert b"whisper-large-v3-turbo" in body
    assert b'name="language"\r\n\r\nta' in body
    assert b"Adjourned, posted to" in body  # the court-vocabulary prompt


async def test_groq_stt_codemix_lets_whisper_detect_the_language() -> None:
    seen: list[bytes] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.content)
        return httpx.Response(200, json={"text": "vaaitha January 15"})

    stt = GroqWhisperStt("k", model="m", mode="codemix", transport=httpx.MockTransport(handler))
    await stt.transcribe(b"RIFF", language=Language.ta, mime="audio/wav")
    assert b'name="language"' not in seen[0]


async def test_groq_stt_retries_a_short_rate_limit_and_fails_on_errors() -> None:
    calls: list[int] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "0"})
        return httpx.Response(200, json={"text": "ok"})

    stt = GroqWhisperStt("k", model="m", transport=httpx.MockTransport(handler))
    assert await stt.transcribe(b"x", language=Language.en, mime="audio/wav") == "ok"
    assert len(calls) == 2

    broken = GroqWhisperStt(
        "k", model="m", transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    with pytest.raises(ProviderError):
        await broken.transcribe(b"x", language=Language.en, mime="audio/wav")


def test_factory_and_capabilities_for_groq_stt() -> None:
    s = Settings(stt_provider="groq", groq_api_key=SecretStr("k"))
    assert get_stt(s) is None  # a model is required: IDs are config, never hardcoded
    assert get_capabilities(s).stt.configured is False
    assert "LAWTION_STT_MODEL" in (get_capabilities(s).stt.detail or "")
    s = s.model_copy(update={"stt_model": "whisper-large-v3-turbo"})
    assert isinstance(get_stt(s), GroqWhisperStt)
    assert get_capabilities(s).stt.configured is True
    assert get_stt(Settings(stt_provider="groq")) is None  # no key


# --- the chunked relay ----------------------------------------------------------------


class FakeStt:
    """Returns a longer transcript each call, like Whisper re-reading growing audio."""

    name = "fake"

    def __init__(self, texts: list[str], fail_from: int | None = None) -> None:
        self.texts, self.fail_from = texts, fail_from
        self.lengths: list[int] = []

    async def transcribe(self, audio: bytes, *, language: Language, mime: str) -> str:
        n = len(self.lengths)
        self.lengths.append(len(audio))
        await asyncio.sleep(0)
        if self.fail_from is not None and n >= self.fail_from:
            raise ProviderError("down")
        return self.texts[min(n, len(self.texts) - 1)]


async def audio(seconds: float, *, stop: bool = True) -> AsyncIterator[bytes | str]:
    frame = b"\x00\x01" * 1600  # 100 ms
    for _ in range(int(seconds * 10)):
        yield frame
        await asyncio.sleep(0)
    if stop:
        yield json.dumps({"type": "stop"})


def chunked_engine(stt: FakeStt, every: float, name: str = "groq") -> ChunkedStt:
    return ChunkedStt(name, lambda _mode, _hint: stt, every=every)


async def run(
    stt: FakeStt, seconds: float, *, every: float = 3.0, backup: FakeStt | None = None
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    async def send(e: dict[str, Any]) -> None:
        out.append(e)

    engines = [chunked_engine(stt, every)]
    if backup is not None:
        engines.append(chunked_engine(backup, 1000.0, "backup"))
    with contextlib.suppress(ProviderError):  # the error event is what we check
        await relay(audio(seconds), send, engines=engines, language=InputLanguage.en)
    return out


async def test_partials_then_exactly_one_final_at_the_end() -> None:
    stt = FakeStt(["Ramesh", "Ramesh versus Suresh", "Ramesh versus Suresh adjourned"])
    out = await run(stt, 7.0, every=2.0)
    assert [e["type"] for e in out][-1] == "final"
    assert sum(e["type"] == "final" for e in out) == 1
    assert any(e["type"] == "partial" for e in out)
    assert out[-1]["text"] == "Ramesh versus Suresh adjourned"
    # Every pass re-reads the whole buffer, so later calls see more audio.
    assert stt.lengths == sorted(stt.lengths)
    assert stt.lengths[-1] >= 7 * BYTES_PER_SECOND


async def test_final_falls_back_to_the_last_partial_when_the_provider_fails() -> None:
    out = await run(FakeStt(["adjourned to 14th"], fail_from=1), 5.0, every=2.0)
    assert out[-1] == {"type": "final", "text": "adjourned to 14th"}


async def test_error_when_nothing_was_ever_heard() -> None:
    out = await run(FakeStt([""], fail_from=0), 2.0, every=5.0)
    assert out == [{"type": "error", "message": "Live transcription unavailable"}]


async def test_silence_only_gives_an_empty_final_without_a_call() -> None:
    stt = FakeStt(["x"])
    out = await run(stt, 0.1)
    assert out == [{"type": "final", "text": ""}]
    assert stt.lengths == []


@pytest.mark.parametrize(
    ("language", "whisper", "mode"),
    [(InputLanguage.ta, Language.ta, None), (InputLanguage.hi_en, Language.hi, "codemix")],
)
async def test_chunked_session_maps_the_input_language(
    language: InputLanguage, whisper: Language, mode: str | None
) -> None:
    made: list[tuple[str | None, str | None]] = []
    heard: list[Language] = []

    class Recorder(FakeStt):
        async def transcribe(self, audio: bytes, *, language: Language, mime: str) -> str:
            heard.append(language)
            return "ok"

    def make(mode: str | None, hint: str | None) -> Recorder:
        made.append((mode, hint))
        return Recorder(["ok"])

    async with ChunkedStt("groq", make).open(language, keyterms=["Saravanan"]) as session:
        await session.send(bytes(BYTES_PER_SECOND))
        await session.finish()
        assert [e.text async for e in session.events()] == ["ok"]
    assert made == [(mode, "Names and words: Saravanan.")]
    assert heard == [whisper]


async def test_audio_is_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("lawtion.speech.relay.MAX_SECONDS", 1)
    stt = FakeStt(["capped"])
    out = await run(stt, 3.0, every=10.0)
    assert out[-1] == {"type": "final", "text": "capped"}
    assert stt.lengths[-1] < 2 * BYTES_PER_SECOND


# --- the route on Groq ----------------------------------------------------------------


@pytest.fixture
def groq(settings: Settings, new_client: Callable[[Settings], TestClient]) -> TestClient:
    return new_client(
        settings.model_copy(
            update={
                "stt_provider": "groq",
                "stt_model": "whisper-large-v3-turbo",
                "groq_api_key": SecretStr("test-key"),
            }
        )
    )


def test_ws_on_groq_needs_consent(groq: TestClient) -> None:
    groq.post("/api/session/demo")
    groq.patch("/api/workspace", json={"ai_consent": False})
    with groq.websocket_connect("/ws/stt?lang=en-IN") as ws:
        assert ws.receive_json() == {"type": "error", "message": "AI consent not given"}
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_ws_on_groq_uses_the_chunked_engine(
    groq: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import lawtion.api.stt as stt_api

    seen: dict[str, Any] = {}

    async def fake_relay(client: Any, send: Any, **kw: Any) -> str:
        seen.update(kw)
        async for m in client:
            if isinstance(m, str):
                break
        await send({"type": "final", "text": "adjourned"})
        return "adjourned"

    monkeypatch.setattr(stt_api, "relay", fake_relay)
    groq.post("/api/session/demo")
    groq.patch("/api/workspace", json={"ai_consent": True})
    with groq.websocket_connect("/ws/stt?lang=codemix&sample_rate=16000") as ws:
        ws.send_bytes(b"\x00\x01" * 8)
        ws.send_text(json.dumps({"type": "stop"}))
        assert ws.receive_json() == {"type": "final", "text": "adjourned"}
    assert [type(e) for e in seen["engines"]] == [ChunkedStt]
    assert seen["language"] is InputLanguage.ta_en
    assert groq.get("/api/capabilities").json()["stt"]["provider"] == "groq"


async def test_whisper_prompt_carries_the_diary_names() -> None:
    sent: dict[str, bool] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        body = req.content.decode("latin-1")
        sent["prompt_has_name"] = "Saravanan" in body
        return httpx.Response(200, json={"text": "ok"})

    stt = GroqWhisperStt(
        "k",
        model="m",
        hint="Parties: Ramesh Kumar, Saravanan.",
        transport=httpx.MockTransport(handler),
    )
    await stt.transcribe(b"RIFF", language=Language.en, mime="audio/wav")
    assert sent["prompt_has_name"]


async def test_a_rate_limited_final_is_read_by_the_backup_engine() -> None:
    groq = FakeStt(["Ramesh versus"], fail_from=1)  # previews work, then Groq says 429
    backup = FakeStt(["Ramesh versus Suresh adjourned to 14th January"])
    out = await run(groq, 5.0, every=2.0, backup=backup)
    assert out[-1] == {"type": "final", "text": "Ramesh versus Suresh adjourned to 14th January"}
    assert backup.lengths[-1] >= 5 * BYTES_PER_SECOND  # it heard everything from the start
    assert len(backup.lengths) == 1


async def test_previews_slow_down_after_12_seconds() -> None:
    stt = FakeStt(["x"])
    await run(stt, 30.0, every=3.0)
    previews = stt.lengths[:-1]
    gaps = [b - a for a, b in itertools.pairwise(previews)]
    assert all(g <= 3.2 * BYTES_PER_SECOND for g in gaps[:3])  # every 3 s at first
    assert all(g >= 5.8 * BYTES_PER_SECOND for g in gaps[4:])  # then every 6 s
    assert len(stt.lengths) <= 8  # 30 s: 7 previews + the final, not 11


def test_groq_with_sarvam_backup_from_settings() -> None:
    from lawtion.providers.base import FallbackStt
    from lawtion.providers.factory import get_stt_with_fallback

    s = Settings(
        env="test", stt_provider="groq", stt_model="whisper-large-v3-turbo",
        groq_api_key=SecretStr("g"), sarvam_api_key=SecretStr("s"), stt_fallback="sarvam",
    )  # fmt: skip
    both = get_stt_with_fallback(s)
    assert isinstance(both, FallbackStt)
    assert both.name == "groq+sarvam"
    no_backup = s.model_copy(update={"stt_fallback": None})
    assert get_stt_with_fallback(no_backup).name == "groq"  # pyright: ignore[reportOptionalMemberAccess]
