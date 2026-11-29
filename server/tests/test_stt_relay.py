"""`/ws/stt` relay against the protocol in web/src/lib/audio/README.md (fake Sarvam socket)."""

import asyncio
import itertools
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest

from lawtion.providers.base import ProviderError
from lawtion.speech.relay import TranscriptAccumulator, parse_lang, relay


class FakeSarvam:
    """Records what the relay sends; replays scripted Sarvam events once audio has ended."""

    def __init__(self, events: list[dict[str, Any]]) -> None:
        self.events = events
        self.sent: list[dict[str, Any]] = []
        self.url = ""
        self.headers: dict[str, str] = {}
        self._ended = asyncio.Event()

    async def send(self, message: str) -> None:
        msg = json.loads(message)
        self.sent.append(msg)
        if msg.get("event") == "end":
            self._ended.set()

    def __aiter__(self) -> AsyncIterator[str]:
        return self._events()

    async def _events(self) -> AsyncIterator[str]:
        for e in self.events:
            if e.get("_after_end"):
                await self._ended.wait()
            yield json.dumps({k: v for k, v in e.items() if k != "_after_end"})


def connector(fake: FakeSarvam):
    @asynccontextmanager
    async def connect(url: str, headers: dict[str, str]):
        fake.url, fake.headers = url, headers
        yield fake

    return connect


async def client_messages(*msgs: bytes | str) -> AsyncIterator[bytes | str]:
    for m in msgs:
        yield m
        await asyncio.sleep(0)


async def run(
    fake: FakeSarvam, lang: str = "en-IN", msgs: tuple[bytes | str, ...] | None = None
) -> tuple[list[dict[str, Any]], str]:
    out: list[dict[str, Any]] = []

    async def send(e: dict[str, Any]) -> None:
        out.append(e)

    stream = msgs if msgs is not None else (b"\x00" * 3200, b"\x01" * 3200, '{"type":"stop"}')
    text = await relay(
        client_messages(*stream), send, api_key="secret", lang=lang, connect=connector(fake)
    )
    return out, text


SEGMENTS = [
    {"event": "session.begin"},
    {"event": "transcript.partial", "text": "Ramesh versus"},
    {"event": "transcript.final", "text": "Ramesh versus Suresh."},
    {"event": "transcript.partial", "text": "adjourned to", "_after_end": True},
    {"event": "transcript.final", "text": "adjourned to 14th January."},
    {"event": "session.end"},
]


async def test_partials_are_cumulative_and_one_final() -> None:
    fake = FakeSarvam(SEGMENTS)
    out, text = await run(fake)
    partials = [e["text"] for e in out if e["type"] == "partial"]
    assert partials[-1] == "Ramesh versus Suresh. adjourned to 14th January."
    assert all(b.startswith(a) for a, b in itertools.pairwise(partials))
    finals = [e for e in out if e["type"] == "final"]
    assert finals == [{"type": "final", "text": "Ramesh versus Suresh. adjourned to 14th January."}]
    assert out[-1]["type"] == "final"
    assert text == finals[0]["text"]


async def test_audio_forwarded_then_end_after_stop() -> None:
    fake = FakeSarvam(SEGMENTS)
    await run(fake, msgs=(b"\x00" * 3200, '{"type":"stop"}', b"\x02" * 3200))
    kinds = [m["event"] for m in fake.sent]
    assert kinds == ["audio_input", "end"]  # nothing after stop
    assert fake.headers == {"api-subscription-key": "secret"}


@pytest.mark.parametrize(
    ("lang", "want_code", "want_mode"),
    [("en-IN", "en-IN", None), ("ta-IN", "ta-IN", None), ("codemix", "ta-IN", "codemix")],
)
async def test_lang_mapping(lang: str, want_code: str, want_mode: str | None) -> None:
    fake = FakeSarvam([{"event": "session.end"}])
    await run(fake, lang=lang)
    assert f"language_code={want_code}" in fake.url
    assert ("mode=codemix" in fake.url) == (want_mode == "codemix")
    assert "sample_rate=16000" in fake.url


async def test_bad_lang_is_an_error_event() -> None:
    out, _ = await run(FakeSarvam([]), lang="fr-FR")
    assert out[0]["type"] == "error"


async def test_upstream_error_event_ends_without_final() -> None:
    fake = FakeSarvam([{"event": "error", "message": "invalid_subscription_key"}])
    out, _ = await run(fake)
    assert [e["type"] for e in out] == ["error"]


async def test_connection_failure_is_provider_error_with_client_error() -> None:
    out: list[dict[str, Any]] = []

    async def send(e: dict[str, Any]) -> None:
        out.append(e)

    @asynccontextmanager
    async def broken(url: str, headers: dict[str, str]):
        raise OSError("no network")
        yield  # pragma: no cover

    with pytest.raises(ProviderError):
        await relay(client_messages(b"\x00"), send, api_key="k", lang="en-IN", connect=broken)
    assert out == [{"type": "error", "message": "Live transcription unavailable"}]


def test_accumulator_ignores_noise() -> None:
    acc = TranscriptAccumulator()
    assert acc.on_upstream("not json") is None
    assert acc.on_upstream('{"event": "vad.speech_start"}') is None
    assert acc.final() == {"type": "final", "text": ""}


def test_parse_lang() -> None:
    with pytest.raises(ValueError, match="unsupported"):
        parse_lang("xx")
