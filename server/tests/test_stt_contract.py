"""The contract every websocket `StreamingSttProvider` must pass, against a fake socket.
`src/lawtion/providers/README.md` explains it.

To add an adapter: write its `Wire` (how the vendor says things) and add it to `WIRES`.
The tests below don't change.
"""

import asyncio
import base64
import json
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any, Protocol
from urllib.parse import parse_qs, urlsplit

import pytest

from lawtion.domain.schemas import InputLanguage
from lawtion.providers import elevenlabs, sarvam
from lawtion.providers.base import (
    KeyNotSetError,
    ProviderError,
    StreamingSttProvider,
    Transcript,
)
from lawtion.speech.relay import relay

FRAMES = (b"\x01\x02" * 1600, b"\x03\x04" * 1600)
FIRST, SECOND = "Ramesh versus Suresh.", "adjourned to 14th January."
WHOLE = f"{FIRST} {SECOND}"


class Wire(Protocol):
    """One vendor's side of the socket."""

    max_terms: int
    max_term_chars: int
    server_closes_after_finish: bool  # False: the adapter must end `events()` itself

    def provider(self, connect: sarvam.Connect) -> StreamingSttProvider: ...
    def audio(self, message: str) -> bytes: ...  # the PCM in a client message, or b""
    def is_finish(self, message: str) -> bool: ...
    def partial(self, text: str) -> str: ...
    def committed(self, text: str) -> str: ...
    def hello(self) -> list[str]: ...
    def goodbye(self) -> list[str]: ...
    def error(self, *, bad_key: bool) -> str: ...
    def keyterms(self, url: str) -> list[str]: ...


class SarvamWire:
    max_terms, max_term_chars = sarvam.KEYTERMS_MAX, sarvam.KEYTERM_CHARS
    server_closes_after_finish = True

    def provider(self, connect: sarvam.Connect) -> StreamingSttProvider:
        return sarvam.SarvamStreamingStt("test-key", connect=connect)

    def audio(self, message: str) -> bytes:
        data = json.loads(message)
        return base64.b64decode(data["audio"]) if data.get("event") == "audio_input" else b""

    def is_finish(self, message: str) -> bool:
        return json.loads(message).get("event") == "end"

    def partial(self, text: str) -> str:
        return json.dumps({"event": "transcript.partial", "text": text})

    def committed(self, text: str) -> str:
        return json.dumps({"event": "transcript.final", "text": text})

    def hello(self) -> list[str]:
        return [json.dumps({"event": "session.begin"}), "not json"]

    def goodbye(self) -> list[str]:
        return [json.dumps({"event": "session.end"})]

    def error(self, *, bad_key: bool) -> str:
        code = "invalid_subscription_key" if bad_key else "invalid_request"
        return json.dumps({"event": "error", "code": code, "is_fatal": True, "message": "x"})

    def keyterms(self, url: str) -> list[str]:
        found = parse_qs(urlsplit(url).query).get("keyterms")
        return json.loads(found[0]) if found else []


class ElevenLabsWire:
    """From the API reference; check it against the real socket when building the adapter."""

    max_terms, max_term_chars = elevenlabs.KEYTERMS_MAX, elevenlabs.KEYTERM_CHARS
    server_closes_after_finish = False  # there is no end message

    def provider(self, connect: sarvam.Connect) -> StreamingSttProvider:
        return elevenlabs.ElevenLabsStreamingStt(
            "test-key", model="scribe_v3_live", connect=connect
        )

    def audio(self, message: str) -> bytes:
        data = json.loads(message)
        if data.get("message_type") != "input_audio_chunk":
            return b""
        return base64.b64decode(data["audio_base_64"])

    def is_finish(self, message: str) -> bool:
        return json.loads(message).get("commit") is True

    def partial(self, text: str) -> str:
        return json.dumps({"message_type": "partial_transcript", "text": text})

    def committed(self, text: str) -> str:
        return json.dumps({"message_type": "committed_transcript", "text": text})

    def hello(self) -> list[str]:
        return [json.dumps({"message_type": "session_started"}), "not json"]

    def goodbye(self) -> list[str]:
        return []

    def error(self, *, bad_key: bool) -> str:
        kind = "auth_error" if bad_key else "quota_exceeded"
        return json.dumps({"message_type": kind, "error": "x"})

    def keyterms(self, url: str) -> list[str]:
        return parse_qs(urlsplit(url).query).get("keyterms", [])


WIRES = [
    pytest.param(SarvamWire(), id="sarvam"),
    pytest.param(
        ElevenLabsWire(),
        id="elevenlabs",
        # strict: once the adapter works these pass, and the mark must come off.
        marks=pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="a stub"),
    ),
]


@pytest.fixture(params=WIRES)
def wire(request: pytest.FixtureRequest) -> Wire:
    return request.param


class FakeSocket:
    """Plays one session: a first utterance while audio arrives, a second after the end."""

    def __init__(self, wire: Wire, *, error: str | None = None, drop: bool = False) -> None:
        self.wire, self.error, self.drop = wire, error, drop
        self.url = ""
        self.audio: list[bytes] = []
        self.finishes = 0
        self.closed = False
        self._finished = asyncio.Event()

    async def send(self, message: str) -> None:
        if pcm := self.wire.audio(message):
            self.audio.append(pcm)
        if self.wire.is_finish(message):
            self.finishes += 1
            self._finished.set()

    def __aiter__(self) -> AsyncIterator[str]:
        return self._play()

    async def _play(self) -> AsyncIterator[str]:
        for message in self.wire.hello():
            yield message
        if self.error:
            yield self.error
            return
        if self.drop:
            return
        yield self.wire.partial("Ramesh versus")
        yield self.wire.committed(FIRST)
        await self._finished.wait()
        yield self.wire.partial("adjourned to")
        yield self.wire.committed(SECOND)
        for message in self.wire.goodbye():
            yield message
        if not self.wire.server_closes_after_finish:
            await asyncio.Event().wait()


def connector(socket: FakeSocket, *, fail: bool = False) -> sarvam.Connect:
    @asynccontextmanager
    async def connect(url: str, headers: dict[str, str]) -> AsyncIterator[FakeSocket]:
        if fail:
            raise OSError("no network")
        socket.url = url
        try:
            yield socket
        finally:
            socket.closed = True

    return connect


async def hear(
    wire: Wire,
    socket: FakeSocket,
    *,
    language: InputLanguage = InputLanguage.en,
    keyterms: Sequence[str] = (),
) -> str:
    provider = wire.provider(connector(socket))
    heard = Transcript()
    async with asyncio.timeout(2), provider.open(language, keyterms=keyterms) as session:
        for frame in FRAMES:
            await session.send(frame)
        await session.finish()
        async for event in session.events():
            heard.add(event)
    return heard.text


async def test_audio_goes_out_in_order_and_the_end_is_said_once(wire: Wire) -> None:
    socket = FakeSocket(wire)
    await hear(wire, socket)
    assert b"".join(socket.audio) == b"".join(FRAMES)
    assert socket.finishes == 1


async def test_partials_and_committed_text_make_the_final(wire: Wire) -> None:
    assert await hear(wire, FakeSocket(wire)) == WHOLE


@pytest.mark.parametrize("language", list(InputLanguage))
async def test_every_input_language_has_a_session(wire: Wire, language: InputLanguage) -> None:
    assert await hear(wire, FakeSocket(wire), language=language) == WHOLE


async def test_a_vendor_error_is_a_provider_error(wire: Wire) -> None:
    with pytest.raises(ProviderError) as failed:
        await hear(wire, FakeSocket(wire, error=wire.error(bad_key=False)))
    assert not isinstance(failed.value, KeyNotSetError)


async def test_a_rejected_key_says_key_not_set(wire: Wire) -> None:
    with pytest.raises(KeyNotSetError) as failed:
        await hear(wire, FakeSocket(wire, error=wire.error(bad_key=True)))
    assert failed.value.client_message == "key not set"


async def test_closing_before_the_end_is_an_error(wire: Wire) -> None:
    provider = wire.provider(connector(FakeSocket(wire, drop=True)))
    async with asyncio.timeout(2), provider.open(InputLanguage.en) as session:
        await session.send(FRAMES[0])
        with pytest.raises(ProviderError):  # `finish()` was never called
            async for _ in session.events():
                pass


async def test_a_failed_connection_is_a_provider_error(wire: Wire) -> None:
    provider = wire.provider(connector(FakeSocket(wire), fail=True))
    with pytest.raises(ProviderError):
        async with provider.open(InputLanguage.en):
            pass


async def test_leaving_the_session_closes_the_socket(wire: Wire) -> None:
    socket = FakeSocket(wire)
    with pytest.raises(LookupError):
        async with wire.provider(connector(socket)).open(InputLanguage.en):
            raise LookupError  # whatever goes wrong inside the session
    assert socket.closed


async def test_keyterms_are_trimmed_to_the_vendors_limits(wire: Wire) -> None:
    socket = FakeSocket(wire)
    names = ["Selvi", "selvi", "x" * (wire.max_term_chars + 1)]
    names += [f"Name {i}" for i in range(wire.max_terms + 10)]
    await hear(wire, socket, keyterms=names)
    sent = wire.keyterms(socket.url)
    assert len(sent) == wire.max_terms
    assert sent[:2] == ["Selvi", "Name 0"]  # in order, once, none cut short


async def test_the_relay_gets_one_final_from_it(wire: Wire) -> None:
    async def client() -> AsyncIterator[bytes | str]:
        for frame in FRAMES:
            yield frame
        yield '{"type":"stop"}'

    out: list[dict[str, Any]] = []

    async def send(event: dict[str, Any]) -> None:
        out.append(event)

    engine = wire.provider(connector(FakeSocket(wire)))
    async with asyncio.timeout(2):
        text = await relay(client(), send, engines=[engine], language=InputLanguage.en)
    assert text == WHOLE
    assert [e for e in out if e["type"] != "partial"] == [{"type": "final", "text": WHOLE}]
