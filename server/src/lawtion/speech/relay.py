"""`WS /ws/stt` relay: browser PCM -> a `StreamingSttProvider` -> transcript events back.

Matches the protocol the web client speaks (web/src/lib/audio/README.md):

    connect   /ws/stt?lang=en|hi|ta|ta_en|hi_en&sample_rate=16000   (or en-IN|ta-IN|codemix)
    client -> binary Int16 LE mono PCM, 16 kHz, ~100 ms per frame
    client -> text   {"type":"stop"}            no more audio after it
    server -> text   {"type":"partial","text"}  the WHOLE transcript so far, any number of times
    server -> text   {"type":"final","text"}    exactly once
    server -> text   {"type":"error","message"} only if nothing was heard

The engines are tried in order, and one whose socket failed quickly is tried once more. The
audio is kept in memory while the session runs, so whoever tries next hears it from the start;
it is never stored or logged, and the vendors' keys never reach the browser.
"""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Any

import structlog

from lawtion.domain.schemas import InputLanguage
from lawtion.providers.base import (
    ConnectError,
    ProviderError,
    StreamingSttProvider,
    Transcript,
)
from lawtion.speech.tidy import tidy

log = structlog.get_logger()

ClientEvent = dict[str, Any]
Send = Callable[[ClientEvent], Awaitable[None]]

SAMPLE_RATE = 16_000
MAX_SECONDS = 150  # past the web client's own 120 s cap: never buffer without bound
FINISH_TIMEOUT_S = 10.0  # after the last frame, an engine that hasn't finished has failed
CONNECT_TRIES = 2  # per engine
RETRY_WITHIN_S = 3.0  # a connection that failed this fast is tried again; a slow one isn't

# Client `lang` -> input language. The three older values stay accepted (§7.2).
CLIENT_LANGS: dict[str, InputLanguage] = {
    "en-IN": InputLanguage.en,
    "ta-IN": InputLanguage.ta,
    "hi-IN": InputLanguage.hi,
    "codemix": InputLanguage.ta_en,
    # The five input languages. A client using these also gets `understood`/`patch`.
    **{language.value: language for language in InputLanguage},
}


def parse_lang(lang: str) -> InputLanguage:
    if lang not in CLIENT_LANGS:
        raise ValueError(f"unsupported lang {lang!r}; use one of {', '.join(CLIENT_LANGS)}")
    return CLIENT_LANGS[lang]


def _is_stop(message: str) -> bool:
    try:
        return json.loads(message).get("type") == "stop"
    except (ValueError, AttributeError):
        return False


class _Audio:
    """The client's frames, in order, readable from the start by each engine tried."""

    def __init__(self) -> None:
        self._frames: list[bytes] = []
        self._done = False
        self._more = asyncio.Event()

    async def fill(self, client: AsyncIterator[bytes | str]) -> None:
        size = 0
        try:
            async for message in client:
                if isinstance(message, str):
                    if _is_stop(message):
                        break
                    continue
                if message:
                    self._frames.append(message)
                    self._more.set()
                    size += len(message)
                    if size > MAX_SECONDS * SAMPLE_RATE * 2:
                        break
        finally:
            self._done = True
            self._more.set()

    async def frames(self) -> AsyncIterator[bytes]:
        sent = 0
        while True:
            while sent < len(self._frames):
                yield self._frames[sent]
                sent += 1
            if self._done:
                return
            self._more.clear()
            await self._more.wait()


async def _session(
    engine: StreamingSttProvider,
    audio: _Audio,
    send: Send,
    heard: Transcript,
    language: InputLanguage,
    keyterms: Sequence[str],
) -> None:
    """One engine, from the first frame to its last text. Raises `ProviderError`."""
    finished = False
    loop = asyncio.get_running_loop()
    try:
        async with (
            engine.open(language, keyterms=keyterms) as session,
            asyncio.timeout(None) as deadline,
        ):

            async def speak() -> None:
                nonlocal finished
                async for frame in audio.frames():
                    await session.send(frame)
                finished = True
                deadline.reschedule(loop.time() + FINISH_TIMEOUT_S)
                await session.finish()

            async def listen() -> None:
                async for event in session.events():
                    text = heard.add(event)
                    await send({"type": "partial", "text": tidy(text)})

            async with asyncio.TaskGroup() as tasks:
                speaking = tasks.create_task(speak())
                tasks.create_task(listen()).add_done_callback(lambda _: speaking.cancel())
    except BaseExceptionGroup as group:  # one task failed and the other was cancelled
        raise group.exceptions[0] from None
    except TimeoutError as e:
        raise ProviderError(f"{engine.name} didn't finish in time") from e
    if not finished:
        raise ProviderError(f"{engine.name} stopped before the audio ended")


async def relay(
    client: AsyncIterator[bytes | str],
    send: Send,
    *,
    engines: Sequence[StreamingSttProvider],
    language: InputLanguage,
    keyterms: Sequence[str] = (),
) -> str:
    """Run one streaming session. Ends with exactly one final or one error event. Returns the
    final transcript (not logged: it may contain client details)."""
    audio = _Audio()
    filling = asyncio.create_task(audio.fill(client))
    best = ""  # the most a failed engine heard, kept rather than lost
    failure = ProviderError("no speech engine")
    try:
        for engine in engines:
            for attempt in range(1, CONNECT_TRIES + 1):
                heard = Transcript()
                started = asyncio.get_running_loop().time()
                try:
                    await _session(engine, audio, send, heard, language, keyterms)
                except ProviderError as e:
                    log.warning(
                        "stt_engine_failed", engine=engine.name, attempt=attempt, error=str(e)
                    )
                    failure = e
                    best = max(best, heard.text, key=len)
                    quick = asyncio.get_running_loop().time() - started < RETRY_WITHIN_S
                    if isinstance(e, ConnectError) and quick:
                        continue
                    break
                text = tidy(heard.text or best)
                await send({"type": "final", "text": text})
                return text
    finally:
        filling.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await filling
    if best:
        best = tidy(best)
        await send({"type": "final", "text": best})
        return best
    await send({"type": "error", "message": failure.client_message})
    raise failure
