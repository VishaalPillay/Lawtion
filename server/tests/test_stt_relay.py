"""`/ws/stt` relay against the protocol in web/src/lib/audio/README.md: failing over between
engines, and what the Sarvam adapter asks for. The adapter contract is in
`test_stt_contract.py`."""

import asyncio
import itertools
import json
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from lawtion.domain.schemas import InputLanguage
from lawtion.providers.base import (
    ConnectError,
    KeyNotSetError,
    ProviderError,
    SttEvent,
    SttSession,
)
from lawtion.providers.sarvam import SarvamStreamingStt, realtime_url
from lawtion.speech.relay import parse_lang, relay

STOP = '{"type":"stop"}'
FRAME = b"\x00" * 3200


class FakeEngine:
    """An engine that hears `partials` as the frames arrive, then `final`; or fails."""

    def __init__(
        self,
        name: str = "fake",
        *,
        partials: Sequence[str] = (),
        final: str = "",
        fail_open: ProviderError | None = None,
        fail_send: bool = False,
        fail_finish: bool = False,
        hang: bool = False,
        refuse: int = 0,  # this many connections fail before one opens
    ) -> None:
        self.name, self.partials, self.final = name, list(partials), final
        self.fail_open, self.fail_send = fail_open, fail_send
        self.fail_finish, self.hang = fail_finish, hang
        self.frames: list[bytes] = []
        self.finished = False
        self.refuse, self.opens = refuse, 0

    @asynccontextmanager
    async def open(
        self, language: InputLanguage, *, keyterms: Sequence[str] = ()
    ) -> AsyncIterator[SttSession]:
        self.opens += 1
        if self.opens <= self.refuse:
            raise ConnectError("no answer")
        if self.fail_open:
            raise self.fail_open
        engine, queue = self, asyncio.Queue[SttEvent | ProviderError | None]()

        class Session:
            async def send(self, pcm16: bytes) -> None:
                if engine.fail_send:
                    raise ProviderError("send failed")
                engine.frames.append(pcm16)
                if len(engine.frames) <= len(engine.partials):
                    queue.put_nowait(SttEvent(engine.partials[len(engine.frames) - 1], False))

            async def finish(self) -> None:
                engine.finished = True
                if engine.fail_finish:
                    queue.put_nowait(ProviderError("down"))
                elif not engine.hang:
                    queue.put_nowait(SttEvent(engine.final, True))
                    queue.put_nowait(None)

            async def events(self) -> AsyncIterator[SttEvent]:
                while (item := await queue.get()) is not None:
                    if isinstance(item, ProviderError):
                        raise item
                    yield item

        yield Session()


async def client_messages(*msgs: bytes | str) -> AsyncIterator[bytes | str]:
    for m in msgs:
        yield m
        await asyncio.sleep(0)


async def run(
    *engines: FakeEngine, msgs: tuple[bytes | str, ...] = (FRAME, FRAME, STOP)
) -> tuple[list[dict[str, Any]], str]:
    out: list[dict[str, Any]] = []

    async def send(e: dict[str, Any]) -> None:
        out.append(e)

    async with asyncio.timeout(2):
        text = await relay(client_messages(*msgs), send, engines=engines, language=InputLanguage.en)
    return out, text


async def test_partials_are_cumulative_and_one_final() -> None:
    engine = FakeEngine(partials=["Ramesh", "Ramesh versus"], final="Ramesh versus Suresh.")
    out, text = await run(engine)
    partials = [e["text"] for e in out if e["type"] == "partial"]
    assert all(b.startswith(a) for a, b in itertools.pairwise(partials))
    assert out[-1] == {"type": "final", "text": "Ramesh versus Suresh."}
    assert sum(e["type"] == "final" for e in out) == 1
    assert text == "Ramesh versus Suresh."


async def test_no_audio_is_taken_after_stop() -> None:
    engine = FakeEngine(final="ok")
    await run(engine, msgs=(FRAME, STOP, b"\x02" * 3200))
    assert engine.frames == [FRAME]
    assert engine.finished


async def test_a_backup_engine_hears_everything_from_the_start() -> None:
    first = FakeEngine("first", partials=["Ramesh"], fail_finish=True)
    second = FakeEngine("second", final="Ramesh versus Suresh")
    out, text = await run(first, second, msgs=(FRAME, b"\x01" * 3200, STOP))
    assert second.frames == [FRAME, b"\x01" * 3200]
    assert out[-1] == {"type": "final", "text": "Ramesh versus Suresh"}
    assert text == "Ramesh versus Suresh"


async def test_a_connection_that_fails_once_is_tried_again() -> None:
    engine, backup = FakeEngine(refuse=1, final="heard"), FakeEngine("backup", final="no")
    out, _ = await run(engine, backup, msgs=(FRAME, STOP))
    assert out[-1] == {"type": "final", "text": "heard"}
    assert (engine.opens, engine.frames, backup.opens) == (2, [FRAME], 0)


async def test_two_failed_connections_move_on_to_the_backup() -> None:
    engine, backup = FakeEngine(refuse=2), FakeEngine("backup", final="heard")
    out, _ = await run(engine, backup)
    assert out[-1] == {"type": "final", "text": "heard"}
    assert (engine.opens, backup.opens) == (2, 1)


async def test_a_connection_that_timed_out_is_not_waited_for_twice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("lawtion.speech.relay.RETRY_WITHIN_S", 0.0)  # every failure is slow
    engine, backup = FakeEngine(refuse=1), FakeEngine("backup", final="heard")
    await run(engine, backup)
    assert (engine.opens, backup.opens) == (1, 1)


async def test_other_failures_are_not_tried_again() -> None:
    engine = FakeEngine(fail_finish=True)
    await run(engine, FakeEngine("backup", final="heard"))
    assert engine.opens == 1


@pytest.mark.parametrize(
    "broken",
    [{"fail_open": ProviderError("no network")}, {"fail_send": True}],
    ids=["cannot-connect", "cannot-send"],
)
async def test_an_engine_that_breaks_is_passed_over(broken: dict[str, Any]) -> None:
    out, _ = await run(FakeEngine("broken", **broken), FakeEngine("ok", final="heard"))
    assert out[-1] == {"type": "final", "text": "heard"}


async def test_an_engine_that_never_finishes_is_given_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("lawtion.speech.relay.FINISH_TIMEOUT_S", 0.05)
    out, _ = await run(FakeEngine("stuck", hang=True), FakeEngine("ok", final="heard"))
    assert out[-1] == {"type": "final", "text": "heard"}


async def test_what_was_heard_is_kept_when_every_engine_fails() -> None:
    out, text = await run(FakeEngine(partials=["adjourned to 14th"], fail_finish=True))
    assert out[-1] == {"type": "final", "text": "adjourned to 14th"}
    assert text == "adjourned to 14th"


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (ProviderError("no network"), "Live transcription unavailable"),
        (KeyNotSetError("rejected"), "key not set"),
    ],
)
async def test_nothing_heard_is_one_error_event(failure: ProviderError, message: str) -> None:
    out: list[dict[str, Any]] = []

    async def send(e: dict[str, Any]) -> None:
        out.append(e)

    with pytest.raises(ProviderError):
        await relay(
            client_messages(FRAME, STOP),
            send,
            engines=[FakeEngine(fail_open=failure)],
            language=InputLanguage.en,
        )
    assert out == [{"type": "error", "message": message}]


# --- Sarvam realtime --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("language", "code", "mode"),
    [
        (InputLanguage.en, "en-IN", "transcribe"),
        (InputLanguage.ta, "ta-IN", "transcribe"),
        (InputLanguage.hi, "hi-IN", "transcribe"),
        (InputLanguage.ta_en, "ta-IN", "codemix"),
        (InputLanguage.hi_en, "hi-IN", "codemix"),
    ],
)
def test_sarvam_language_and_mode(language: InputLanguage, code: str, mode: str) -> None:
    params = parse_qs(urlsplit(realtime_url(language)).query)
    assert (params["language_code"], params["mode"]) == ([code], [mode])
    assert params["sample_rate"] == ["16000"]
    assert "model" not in params  # unset: Sarvam's own default


def test_sarvam_keyterms_are_a_json_array_for_saaras_v4_only() -> None:
    url = realtime_url(InputLanguage.ta, keyterms=["செல்வி", "Kannan"])
    assert json.loads(parse_qs(urlsplit(url).query)["keyterms"][0]) == ["செல்வி", "Kannan"]
    assert "keyterms" not in realtime_url(
        InputLanguage.ta, model="saaras:v3-realtime", keyterms=["Kannan"]
    )


async def test_sarvam_sends_the_key_in_a_header_and_carries_on_past_warnings() -> None:
    seen: dict[str, str] = {}

    class Socket:
        async def send(self, message: str) -> None: ...

        async def __aiter__(self) -> AsyncIterator[str]:
            await asyncio.sleep(0.01)
            yield json.dumps({"event": "error", "code": "chunk_too_large", "is_fatal": False})
            yield json.dumps({"event": "transcript.final", "text": "adjourned"})
            yield json.dumps({"event": "session.end"})

    @asynccontextmanager
    async def connect(url: str, headers: dict[str, str]) -> AsyncIterator[Socket]:
        seen.update(headers)
        assert "secret" not in url
        yield Socket()

    engine = SarvamStreamingStt("secret", connect=connect)
    async with engine.open(InputLanguage.en) as session:
        await session.finish()
        assert [e.text async for e in session.events()] == ["adjourned"]
    assert seen == {"api-subscription-key": "secret"}


def test_parse_lang() -> None:
    assert parse_lang("codemix") is InputLanguage.ta_en
    assert parse_lang("ta-IN") is InputLanguage.ta
    assert parse_lang("hi_en") is InputLanguage.hi_en
    with pytest.raises(ValueError, match="unsupported"):
        parse_lang("fr-FR")
