"""Read aloud with Groq's voice: English only, consent first, the phone's voice otherwise."""

import io
import json
import wave
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from lawtion.config import Settings
from lawtion.domain.schemas import Language
from lawtion.providers.base import ProviderError
from lawtion.providers.factory import get_tts
from lawtion.providers.groq import GroqTts, join_wavs
from lawtion.providers.registry import get_capabilities


def wav(frames: int, rate: int = 24_000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()


def frames_in(audio: bytes) -> int:
    with wave.open(io.BytesIO(audio), "rb") as w:
        return w.getnframes()


def groq_settings(**kw: object) -> Settings:
    base: dict[str, object] = {
        "env": "test",
        "groq_api_key": SecretStr("k"),
        "tts_provider": "groq",
        "tts_model": "canopylabs/orpheus-v1-english",
        "tts_voice": "hannah",
    }
    return Settings(**{**base, **kw})  # pyright: ignore[reportArgumentType]


async def test_groq_tts_sends_short_chunks_and_returns_wav() -> None:
    sent: list[dict[str, object]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/openai/v1/audio/speech"
        assert req.headers["authorization"] == "Bearer k"
        sent.append(json.loads(req.content))
        return httpx.Response(200, content=wav(100))

    tts = GroqTts("k", model="m", voice="hannah", transport=httpx.MockTransport(handler))
    line = "Ramesh vs Suresh, O.S. 412 of 2025, for evidence. " * 6  # about 300 characters
    clips = await tts.synthesize(line, language=Language.en)
    assert len(clips) == len(sent) >= 2
    assert all(len(str(b["input"])) <= 200 for b in sent)
    assert sent[0]["voice"] == "hannah"
    assert sent[0]["response_format"] == "wav"
    assert frames_in(join_wavs(clips)) == 100 * len(clips)


async def test_groq_tts_refuses_tamil_and_bad_answers() -> None:
    ok = GroqTts(
        "k",
        model="m",
        voice="v",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, content=wav(1))),
    )
    with pytest.raises(ProviderError, match="English only"):
        await ok.synthesize("வணக்கம்", language=Language.ta)
    html = GroqTts(
        "k",
        model="m",
        voice="v",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<html>")),
    )
    with pytest.raises(ProviderError, match="no WAV"):
        await html.synthesize("Hello.", language=Language.en)
    down = GroqTts(
        "k", model="m", voice="v", transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    with pytest.raises(ProviderError):
        await down.synthesize("Hello.", language=Language.en)  # fmt: skip


def test_tts_from_settings() -> None:
    assert isinstance(get_tts(groq_settings()), GroqTts)
    assert get_capabilities(groq_settings()).tts.configured
    no_voice = groq_settings(tts_voice=None)
    assert get_tts(no_voice) is None
    assert "voice not set" in (get_capabilities(no_voice).tts.detail or "")


class FakeTts:
    name = "fake"

    async def synthesize(self, text: str, *, language: Language) -> list[bytes]:
        if language is not Language.en:
            raise ProviderError("fake speaks English only")
        return [wav(10), wav(20)]


@pytest.fixture
def voiced(
    new_client: Callable[[Settings], TestClient], monkeypatch: pytest.MonkeyPatch
) -> TestClient:
    monkeypatch.setattr("lawtion.api.speech.get_tts", lambda s: FakeTts())
    c = new_client(groq_settings())
    assert c.post("/api/session/demo").status_code == 200
    c.patch("/api/workspace", json={"ai_consent": False})
    return c


def test_speech_needs_ai_consent(voiced: TestClient) -> None:
    r = voiced.post("/api/speech", json={"text": "Ramesh vs Suresh, for evidence."})
    assert r.status_code == 403  # client names never reach a voice service without consent


def test_speech_returns_one_wav(voiced: TestClient) -> None:
    voiced.patch("/api/workspace", json={"ai_consent": True})
    r = voiced.post("/api/speech", json={"text": "Ramesh vs Suresh, for evidence."})
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"
    assert frames_in(r.content) == 30
    tamil = voiced.post("/api/speech", json={"text": "வணக்கம்", "language": "ta"})
    assert tamil.status_code == 422


def test_speech_without_a_voice_service(client: TestClient) -> None:
    assert client.post("/api/session/demo").status_code == 200
    client.patch("/api/workspace", json={"ai_consent": True})
    assert client.post("/api/speech", json={"text": "Hello."}).status_code == 503


def test_a_streamed_wav_gets_its_true_length() -> None:
    """Groq's streamed WAV says 0xFFFFFFFF bytes of data; the joined file says the truth."""
    real = wav(24_000)  # one second
    streamed = real[:40] + (0xFFFFFFFF).to_bytes(4, "little") + real[44:]
    out = join_wavs([streamed])
    assert frames_in(out) == 24_000
    assert int.from_bytes(out[40:44], "little") == 48_000
