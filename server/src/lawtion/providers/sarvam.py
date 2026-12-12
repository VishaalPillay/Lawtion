"""Sarvam AI: speech-to-text (batch + realtime), translation and TTS. India-hosted.

Docs: https://docs.sarvam.ai (STT `POST /speech-to-text`, translate `POST /translate`,
realtime `wss://api.sarvam.ai/speech-to-text-realtime/ws`). Auth header for all three:
`api-subscription-key`. Model IDs are only sent when set in env; otherwise Sarvam's own
default model is used, so no model ID is hardcoded here.
"""

import base64
import contextlib
import json
import logging
import re
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx
import structlog

from lawtion.domain.schemas import InputLanguage, Language
from lawtion.providers import http
from lawtion.providers.base import (
    ConnectError,
    KeyNotSetError,
    ProviderError,
    SttEvent,
    SttSession,
    trim_keyterms,
)

log = structlog.get_logger()

API = "https://api.sarvam.ai"
REALTIME_WS = "wss://api.sarvam.ai/speech-to-text-realtime/ws"
LANG_CODES = {Language.en: "en-IN", Language.ta: "ta-IN", Language.hi: "hi-IN"}
TRANSLATE_MAX_CHARS = 1000  # mayura:v1 limit (sarvam-translate:v1 allows 2000)
KEYTERMS_MAX, KEYTERM_CHARS = 50, 64  # realtime limits, `saaras:v4` only
# How long a pause ends a stretch of speech (Saaras' default is 1,000 ms). A lawyer stops to
# think; longer stretches gave fewer broken sentences and better spelling (2026-12-11). It
# doesn't delay the end: `end` finishes the last stretch at once.
SILENCE_MS = 2500
# A live socket normally opens in under half a second, but on a poor Wi-Fi it took up to 8.6 s
# (2026-12-13). Waiting costs nothing that was said: the audio is kept and replayed.
CONNECT_TIMEOUT_S = 8
# Input language -> (language_code, mode). Neither mode is verbatim.
REALTIME_LANGS: dict[InputLanguage, tuple[str, str]] = {
    InputLanguage.en: ("en-IN", "transcribe"),
    InputLanguage.hi: ("hi-IN", "transcribe"),
    InputLanguage.ta: ("ta-IN", "transcribe"),
    InputLanguage.ta_en: ("ta-IN", "codemix"),
    InputLanguage.hi_en: ("hi-IN", "codemix"),
}


class SarvamTranslator:
    name = "sarvam"

    def __init__(
        self,
        api_key: str,
        *,
        model: str | None = None,
        timeout: float = 6.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key, self._model, self._timeout, self._transport = api_key, model, timeout, transport

    async def translate(self, text: str, *, source: Language, target: Language) -> str:
        if source is target:
            return text
        if len(text) > TRANSLATE_MAX_CHARS:
            raise ProviderError("text too long for one translate call")
        body: dict[str, Any] = {
            "input": text,
            "source_language_code": LANG_CODES[source],
            "target_language_code": LANG_CODES[target],
            "mode": "formal",
        }
        if self._model:
            body["model"] = self._model
        try:
            async with http.client("sarvam", transport=self._transport) as c:
                res = await c.post(
                    f"{API}/translate",
                    json=body,
                    headers={"api-subscription-key": self._key},
                    timeout=self._timeout,
                )
            res.raise_for_status()
            out = res.json()["translated_text"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise ProviderError(f"sarvam translate failed: {type(e).__name__}") from e
        if not isinstance(out, str) or not out.strip():
            raise ProviderError("sarvam translate returned nothing")
        return out.strip()


class SarvamStt:
    """Batch STT for short clips (< 30 s): the offline outbox and the fallback path."""

    name = "sarvam"

    def __init__(
        self,
        api_key: str,
        *,
        model: str | None = None,
        mode: str | None = None,
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key, self._model, self._mode = api_key, model, mode
        self._timeout, self._transport = timeout, transport

    async def transcribe(self, audio: bytes, *, language: Language, mime: str) -> str:
        data = {"language_code": LANG_CODES[language]}
        if self._model:
            data["model"] = self._model
        if self._mode:
            data["mode"] = self._mode  # e.g. "codemix" for Tanglish
        files = {"file": ("audio", audio, mime)}
        try:
            async with http.client("sarvam", transport=self._transport) as c:
                res = await c.post(
                    f"{API}/speech-to-text",
                    data=data,
                    files=files,
                    headers={"api-subscription-key": self._key},
                    timeout=self._timeout,
                )
            res.raise_for_status()
            text = res.json()["transcript"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise ProviderError(f"sarvam stt failed: {type(e).__name__}") from e
        return str(text or "").strip()


# --- Realtime (the live mic) ------------------------------------------------------------


def realtime_url(
    language: InputLanguage, *, model: str | None = None, keyterms: Sequence[str] = ()
) -> str:
    code, mode = REALTIME_LANGS[language]  # `mode` shapes final transcripts only
    params = {"language_code": code, "mode": mode, "sample_rate": "16000", "encoding": "linear16"}
    params["silence_duration_ms"] = str(SILENCE_MS)
    if model:
        params["model"] = model
    terms = trim_keyterms(keyterms, count=KEYTERMS_MAX, chars=KEYTERM_CHARS)
    if terms and (model is None or model.startswith("saaras:v4")):
        params["keyterms"] = json.dumps(terms, ensure_ascii=False)
    return f"{REALTIME_WS}?{urlencode(params)}"


def audio_frame(pcm16: bytes) -> str:
    """One client->Sarvam frame: base64 of raw 16 kHz mono linear16 PCM (~100 ms chunks)."""
    return json.dumps({"event": "audio_input", "audio": base64.b64encode(pcm16).decode()})


class Socket(Protocol):
    async def send(self, message: str) -> None: ...
    def __aiter__(self) -> AsyncIterator[str | bytes]: ...


Connect = Callable[[str, dict[str, str]], AbstractAsyncContextManager[Socket]]


def websocket_connect(url: str, headers: dict[str, str]) -> AbstractAsyncContextManager[Socket]:
    from websockets.asyncio.client import connect

    # The URL carries client names as keyterms: the library must never print it.
    quiet = logging.getLogger("lawtion.stt.socket")
    quiet.setLevel(logging.WARNING)
    return connect(url, additional_headers=headers, open_timeout=CONNECT_TIMEOUT_S, logger=quiet)  # type: ignore[return-value]


class _SarvamSession:
    def __init__(self, socket: Socket) -> None:
        self._socket = socket
        self._finished = False

    async def send(self, pcm16: bytes) -> None:
        await self._send(audio_frame(pcm16))

    async def finish(self) -> None:
        self._finished = True
        # Sarvam finishes the last utterance, sends its final, then `session.end` and closes.
        await self._send(json.dumps({"event": "end"}))

    async def _send(self, message: str) -> None:
        try:
            await self._socket.send(message)
        except Exception as e:
            raise ProviderError(f"sarvam realtime send failed: {type(e).__name__}") from e

    async def events(self) -> AsyncIterator[SttEvent]:
        shown = 0  # the length of the last partial passed on for this stretch
        try:
            async for raw in self._socket:
                try:
                    message: dict[str, Any] = json.loads(raw)
                except ValueError:
                    continue
                kind = message.get("event")
                if kind in ("transcript.partial", "transcript.final"):
                    text = str(message.get("text") or "")
                    committed = kind == "transcript.final"
                    # Saaras re-reads a stretch and sends it again from the first letters:
                    # passed on, the words on screen would keep vanishing and regrowing.
                    if not committed and len(text) < shown * 0.9:
                        continue
                    shown = 0 if committed else len(text)
                    yield SttEvent(text, committed=committed)
                elif kind == "error":
                    self._check(message)
                elif kind == "session.end":
                    break
        except ProviderError:
            raise
        except Exception as e:  # the connection broke
            raise ProviderError(f"sarvam realtime failed: {type(e).__name__}") from e
        if not self._finished:
            raise ProviderError("sarvam realtime closed before the audio ended")

    def _check(self, message: dict[str, Any]) -> None:
        # The code only: the vendor's message text is not ours to log.
        code = str(message.get("code") or "unknown")
        if message.get("is_fatal", True) is False:  # e.g. chunk_too_large: carry on
            log.warning("sarvam_realtime_warning", code=code)
            return
        if code == "invalid_subscription_key":
            raise KeyNotSetError("sarvam rejected the key")
        raise ProviderError(f"sarvam realtime error: {code}")


class SarvamStreamingStt:
    """`StreamingSttProvider` for Saaras realtime."""

    name = "sarvam"

    def __init__(
        self, api_key: str, *, model: str | None = None, connect: Connect = websocket_connect
    ) -> None:
        self._key, self._model, self._connect = api_key, model, connect

    @asynccontextmanager
    async def open(
        self, language: InputLanguage, *, keyterms: Sequence[str] = ()
    ) -> AsyncIterator[SttSession]:
        url = realtime_url(language, model=self._model, keyterms=keyterms)
        try:
            connection = self._connect(url, {"api-subscription-key": self._key})
            socket = await connection.__aenter__()
        except Exception as e:  # network, handshake, bad key
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status in (401, 403):
                raise KeyNotSetError("sarvam rejected the key") from e
            raise ConnectError(f"sarvam realtime failed to connect: {type(e).__name__}") from e
        try:
            yield _SarvamSession(socket)
        finally:
            with contextlib.suppress(Exception):
                await connection.__aexit__(None, None, None)


# --- Text-to-speech (Bulbul): the spoken daily briefing ---------------------------------

TTS_MAX_CHARS = 2500


def split_for_tts(text: str, limit: int = TTS_MAX_CHARS) -> list[str]:
    """Chunks under the API limit, cut at sentence ends so speech doesn't stop mid-word."""
    sentences = [s for s in re.split(r"(?<=[.!?।])\s+", text.strip()) if s]
    chunks: list[str] = []
    cur = ""
    for s in sentences:
        while len(s) > limit:  # one giant sentence: hard cut at a space
            cut = s.rfind(" ", 0, limit) if " " in s[:limit] else limit
            chunks.append(s[:cut].strip())
            s = s[cut:].strip()
        if cur and len(cur) + 1 + len(s) > limit:
            chunks.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    return chunks


class SarvamTts:
    name = "sarvam"

    def __init__(
        self,
        api_key: str,
        *,
        model: str | None = None,
        speaker: str | None = None,
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key, self._model, self._speaker = api_key, model, speaker
        self._timeout, self._transport = timeout, transport

    async def synthesize(self, text: str, *, language: Language) -> list[bytes]:
        clips: list[bytes] = []
        async with http.client("sarvam", transport=self._transport) as c:
            for chunk in split_for_tts(text):
                body: dict[str, Any] = {
                    "text": chunk,
                    "language_code": LANG_CODES[language],
                    "enable_preprocessing": True,  # reads dates and numbers naturally
                }
                if self._model:
                    body["model"] = self._model
                if self._speaker:
                    body["speaker"] = self._speaker
                try:
                    res = await c.post(
                        f"{API}/text-to-speech",
                        json=body,
                        headers={"api-subscription-key": self._key},
                        timeout=self._timeout,
                    )
                    res.raise_for_status()
                    audios = res.json()["audios"]
                    clips.append(base64.b64decode("".join(audios)))
                except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
                    raise ProviderError(f"sarvam tts failed: {type(e).__name__}") from e
        return clips
