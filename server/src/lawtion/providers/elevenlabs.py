"""ElevenLabs Scribe realtime (`scribe_v3_live`): the second live speech engine, beside Sarvam.

The wire, checked on the official `elevenlabs` Python SDK 2.82.0 (`realtime/scribe.py`),
2026-12-10:
- Socket `wss://api.elevenlabs.io/v1/speech-to-text/realtime`, header `xi-api-key`.
- Query: `model_id`, `audio_format=pcm_16000`, `commit_strategy`, `language_code` (ISO 639-1
  or -3), `secondary_languages` (repeated), `keyterms` (repeated; at most 50, each at most 20
  characters), booleans as `true`/`false`. `enable_logging=false` (zero retention) is for
  enterprise customers only, so it is left at the vendor's default.
- Client: `{"message_type": "input_audio_chunk", "audio_base_64": ..., "commit": false,
  "sample_rate": 16000}`. The SDK's own commit sends an empty chunk with `"commit": true`.
  There is no end message and the server does not close. The live contract
  (`https://api.elevenlabs.io/speech-to-text-asyncapi.yml`) now allows 100 keyterms and
  1,000 characters in total, at a 20% price premium; 50 of at most 20 fits both.
- Server: `session_started`, `partial_transcript{text}`, `committed_transcript{text}`,
  `warning{warning}` (carry on), and errors as their own types (`auth_error`,
  `quota_exceeded`, `rate_limited`, `input_error`, ...), each with an `error` field.
  Rechecked on the live contract 2026-12-11: unchanged for what we send and read; new error
  types (`insufficient_audio_activity`, `unaccepted_terms`, `session_time_limit_exceeded`,
  ...) all carry `error`. Not used yet: `commit_strategy=turn_prediction`, `no_verbatim`.

How a session ends: `finish()` sends the commit, with 0.3 s of silence (the server closes the
session with `commit_throttled` if a commit has less uncommitted audio than that; after
`finish()` that, or the socket closing, just ends the session). With VAD commits on, a committed
transcript can also arrive just before ours, so `events()` doesn't stop at the first one:
it stops once the socket has been quiet for `FINAL_QUIET_S` after a committed transcript, or
for `TAIL_QUIET_S` if nothing more comes (an empty commit may get no answer). Both numbers
are to be tuned on the real socket.
"""

import asyncio
import base64
import contextlib
import json
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import quote, urlencode

import structlog

from lawtion.domain.schemas import InputLanguage
from lawtion.providers.base import (
    ConnectError,
    KeyNotSetError,
    ProviderError,
    SttEvent,
    SttSession,
    trim_keyterms,
)
from lawtion.providers.sarvam import Connect, Socket, websocket_connect

log = structlog.get_logger()

REALTIME_WS = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
KEYTERMS_MAX, KEYTERM_CHARS = 50, 20  # from the SDK's docstring for `keyterms`

# Main language, then the others the speaker may switch to (code-mixed speech).
REALTIME_LANGS: dict[InputLanguage, tuple[str, tuple[str, ...]]] = {
    InputLanguage.en: ("en", ()),
    InputLanguage.hi: ("hi", ()),
    InputLanguage.ta: ("ta", ()),
    InputLanguage.ta_en: ("ta", ("en",)),
    InputLanguage.hi_en: ("hi", ("en",)),
}

FINAL_QUIET_S = 0.3  # after a committed transcript that follows `finish()`
TAIL_QUIET_S = 2.5  # after `finish()` with no committed transcript (below the relay's 10 s)
_POLL_S = 0.05
FINAL_SILENCE = bytes(2 * 16000 * 3 // 10)  # 0.3 s of 16 kHz 16-bit silence

KEY_ERRORS = {"auth_error"}
_QUIET_ENDINGS = {"commit_throttled", "insufficient_audio_activity"}


def realtime_url(
    language: InputLanguage,
    *,
    model: str | None = None,
    keyterms: Sequence[str] = (),
    multilang: bool = False,
) -> str:
    code, others = REALTIME_LANGS[language]
    params: list[tuple[str, str]] = [
        ("model_id", model or "scribe_v3_live"),
        ("audio_format", "pcm_16000"),
        ("commit_strategy", "vad"),  # committed text while the lawyer is still speaking
        ("language_code", code),
    ]
    params += [("secondary_languages", other) for other in others]
    if multilang and others:  # code-mixed input languages only
        params.append(("multilang_mode", "true"))
    terms = trim_keyterms(keyterms, count=KEYTERMS_MAX, chars=KEYTERM_CHARS)
    params += [("keyterms", term) for term in terms]
    return f"{REALTIME_WS}?{urlencode(params, quote_via=quote)}"


def audio_frame(pcm16: bytes, *, commit: bool = False) -> str:
    """One client->ElevenLabs frame of raw 16 kHz mono linear16 PCM (~100 ms chunks)."""
    return json.dumps(
        {
            "message_type": "input_audio_chunk",
            "audio_base_64": base64.b64encode(pcm16).decode(),
            "commit": commit,
            "sample_rate": 16000,
        }
    )


class _ElevenLabsSession:
    def __init__(self, socket: Socket) -> None:
        self._socket = socket
        self._finished_at: float | None = None

    async def send(self, pcm16: bytes) -> None:
        await self._send(audio_frame(pcm16))

    async def finish(self) -> None:
        self._finished_at = asyncio.get_running_loop().time()
        # A commit with under 0.3 s of uncommitted audio closes the session with
        # `commit_throttled`, which is likely when VAD has just committed on a pause:
        # the last chunk carries that much silence so the commit always counts.
        await self._send(audio_frame(FINAL_SILENCE, commit=True))

    async def _send(self, message: str) -> None:
        try:
            await self._socket.send(message)
        except Exception as e:
            raise ProviderError(f"elevenlabs realtime send failed: {type(e).__name__}") from e

    async def events(self) -> AsyncIterator[SttEvent]:
        loop = asyncio.get_running_loop()
        reader = aiter(self._socket)
        waiting: asyncio.Future[str | bytes] | None = None
        last = loop.time()
        said_final = False  # a committed transcript came after `finish()`, nothing since
        try:
            while True:
                if waiting is None:
                    waiting = asyncio.ensure_future(anext(reader))
                done, _ = await asyncio.wait({waiting}, timeout=_POLL_S)
                if not done:
                    if self._finished_at is not None:
                        quiet = loop.time() - max(last, self._finished_at)
                        if quiet >= (FINAL_QUIET_S if said_final else TAIL_QUIET_S):
                            break
                    continue
                arrived, waiting = waiting, None
                try:
                    raw = arrived.result()
                except StopAsyncIteration:
                    break
                except Exception:
                    if self._finished_at is not None:
                        break  # closed after the last commit: what was heard stands
                    raise
                last = loop.time()
                try:
                    message: dict[str, Any] = json.loads(raw)
                except ValueError:
                    continue
                kind = message.get("message_type")
                if kind == "partial_transcript":
                    said_final = False
                    yield SttEvent(str(message.get("text") or ""), committed=False)
                elif kind == "committed_transcript":
                    said_final = self._finished_at is not None
                    yield SttEvent(str(message.get("text") or ""), committed=True)
                elif kind == "warning":
                    log.warning("elevenlabs_realtime_warning")  # its text is not ours to log
                elif kind in _QUIET_ENDINGS and self._finished_at is not None:
                    # The server closes after these: a throttled last commit, or a lawyer
                    # who said nothing. What was heard (maybe nothing) stands; it is not a
                    # failure to hand to the next engine.
                    break
                elif "error" in message and kind != "session_started":
                    self._check(str(kind or "unknown"))
        except ProviderError:
            raise
        except Exception as e:  # the connection broke
            raise ProviderError(f"elevenlabs realtime failed: {type(e).__name__}") from e
        finally:
            if waiting is not None:
                waiting.cancel()
        if self._finished_at is None:
            raise ProviderError("elevenlabs realtime closed before the audio ended")

    @staticmethod
    def _check(kind: str) -> None:
        # The type only: the vendor's message text is not ours to log.
        if kind in KEY_ERRORS:
            raise KeyNotSetError("elevenlabs rejected the key")
        raise ProviderError(f"elevenlabs realtime error: {kind}")


class ElevenLabsStreamingStt:
    """`StreamingSttProvider` for Scribe realtime."""

    name = "elevenlabs"
    ready = True

    def __init__(
        self,
        api_key: str,
        *,
        model: str | None = None,
        multilang: bool = False,
        connect: Connect = websocket_connect,
    ) -> None:
        self._key, self._model, self._connect = api_key, model, connect
        self._multilang = multilang

    @asynccontextmanager
    async def open(
        self, language: InputLanguage, *, keyterms: Sequence[str] = ()
    ) -> AsyncIterator[SttSession]:
        url = realtime_url(
            language, model=self._model, keyterms=keyterms, multilang=self._multilang
        )
        try:
            connection = self._connect(url, {"xi-api-key": self._key})
            socket = await connection.__aenter__()
        except Exception as e:  # network, handshake, bad key
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status in (401, 403):
                raise KeyNotSetError("elevenlabs rejected the key") from e
            raise ConnectError(f"elevenlabs realtime failed to connect: {type(e).__name__}") from e
        try:
            yield _ElevenLabsSession(socket)
        finally:
            with contextlib.suppress(Exception):
                await connection.__aexit__(None, None, None)
