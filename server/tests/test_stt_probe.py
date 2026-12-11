"""The probe streams through the same session interface the mic uses and reads the card."""

import wave
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from lawtion.domain.schemas import InputLanguage
from lawtion.eval import stt_probe
from lawtion.providers.base import SttEvent


class FakeSession:
    def __init__(self) -> None:
        self.frames = 0
        self.done = False

    async def send(self, pcm16: bytes) -> None:
        self.frames += 1

    async def finish(self) -> None:
        self.done = True

    async def events(self) -> AsyncIterator[SttEvent]:
        yield SttEvent("Murugan case adjourned", committed=False)
        yield SttEvent("Murugan case adjourned to 5th March", committed=True)


class FakeEngine:
    name = "fake"

    def __init__(self) -> None:
        self.session = FakeSession()

    @asynccontextmanager
    async def open(self, language: InputLanguage, *, keyterms: Sequence[str] = ()):
        yield self.session


async def test_streams_and_reads_the_card(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = FakeEngine()
    monkeypatch.setattr(stt_probe, "stt_engine", lambda _settings, _name: (engine, ""))
    r = await stt_probe.stream(bytes(stt_probe.FRAME * 3), "fake", InputLanguage.en, [], False)
    stt_probe.understand(r)
    assert engine.session.frames == 3
    assert r.transcript == "Murugan case adjourned to 5th March"
    assert r.intent == "hearing_update"
    assert r.first_words_s is not None
    assert r.final_after_end_s is not None


async def test_an_engine_without_a_key_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stt_probe, "stt_engine", lambda _s, _n: (None, "key not set"))
    r = await stt_probe.stream(bytes(10), "elevenlabs", InputLanguage.ta, [], False)
    assert r.error == "key not set"


def test_word_error_rate_reads_the_latin_view() -> None:
    assert stt_probe.word_error_rate("Murugan case adjourned", "murugan case adjourned.") == 0
    assert stt_probe.word_error_rate("a b c d", "a x c") == 0.5


def test_reads_a_16k_mono_wav(tmp_path: Path) -> None:
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(3200))
    assert stt_probe.read_pcm(path) == bytes(3200)
