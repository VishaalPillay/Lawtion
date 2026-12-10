"""`WS /ws/stt` relay: browser PCM -> Sarvam realtime -> transcript events back.

Matches the protocol workstream A's client speaks (web/src/lib/audio/README.md):

    connect   /ws/stt?lang=en-IN|ta-IN|codemix&sample_rate=16000
    client -> binary Int16 LE mono PCM, 16 kHz, ~100 ms per frame
    client -> text   {"type":"stop"}            no more audio after it
    server -> text   {"type":"partial","text"}  the WHOLE transcript so far, any number of times
    server -> text   {"type":"final","text"}    exactly once, then the server closes
    server -> text   {"type":"error","message"} then close

Sarvam emits one `transcript.final` per VAD segment, so we keep the committed segments and
always send the full text. The route (workstream C) only adapts its socket to `relay()`:

    async def ws_stt(ws: WebSocket, lang: str = "en-IN"):
        await ws.accept()
        async def incoming():
            while True:
                m = await ws.receive()
                if m["type"] == "websocket.disconnect":
                    return
                yield m.get("bytes") or m.get("text") or b""
        await relay(incoming(), ws.send_json, api_key=..., lang=lang, model=settings.stt_model)
        await ws.close()

The API key never reaches the browser and audio is never stored.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import Any, Protocol

from lawtion.domain.schemas import Language
from lawtion.providers.base import ProviderError
from lawtion.providers.sarvam import audio_frame, realtime_url

ClientEvent = dict[str, Any]
Send = Callable[[ClientEvent], Awaitable[None]]

# Client `lang` -> (our language, Sarvam mode). "codemix" is Tanglish: Tamil + English.
CLIENT_LANGS: dict[str, tuple[Language, str | None]] = {
    "en-IN": (Language.en, None),
    "ta-IN": (Language.ta, None),
    "hi-IN": (Language.hi, None),
    "codemix": (Language.ta, "codemix"),
    # The five input languages (§7.2). A client using these also gets `understood`/`patch`.
    "en": (Language.en, None),
    "ta": (Language.ta, None),
    "hi": (Language.hi, None),
    "ta_en": (Language.ta, "codemix"),
    "hi_en": (Language.hi, "codemix"),
}


def parse_lang(lang: str) -> tuple[Language, str | None]:
    if lang not in CLIENT_LANGS:
        raise ValueError(f"unsupported lang {lang!r}; use one of {', '.join(CLIENT_LANGS)}")
    return CLIENT_LANGS[lang]


class TranscriptAccumulator:
    """Sarvam's per-segment events -> the client's cumulative partials and one final."""

    def __init__(self) -> None:
        self.committed: list[str] = []
        self.current = ""
        self.error: str | None = None

    @property
    def text(self) -> str:
        return " ".join(p for p in [*self.committed, self.current] if p).strip()

    def on_upstream(self, raw: str | bytes) -> ClientEvent | None:
        try:
            msg = json.loads(raw)
        except ValueError:
            return None
        kind = msg.get("event") or msg.get("type")
        text = str(msg.get("text") or "").strip()
        if kind == "transcript.partial":
            self.current = text
            return {"type": "partial", "text": self.text}
        if kind == "transcript.final":
            if text:
                self.committed.append(text)
            self.current = ""
            return {"type": "partial", "text": self.text}
        if kind == "error":
            self.error = str(msg.get("message") or "speech service error")
            return {"type": "error", "message": self.error}
        return None

    def final(self) -> ClientEvent:
        return {"type": "final", "text": self.text}


class Upstream(Protocol):
    async def send(self, message: str) -> None: ...
    def __aiter__(self) -> AsyncIterator[str | bytes]: ...


Connect = Callable[[str, dict[str, str]], AbstractAsyncContextManager[Upstream]]


def _sarvam_connect(url: str, headers: dict[str, str]) -> AbstractAsyncContextManager[Upstream]:
    from websockets.asyncio.client import connect

    return connect(url, additional_headers=headers, open_timeout=5)  # type: ignore[return-value]


def _is_stop(message: str) -> bool:
    try:
        return json.loads(message).get("type") == "stop"
    except (ValueError, AttributeError):
        return False


async def relay(
    client: AsyncIterator[bytes | str],
    send: Send,
    *,
    api_key: str,
    lang: str,
    model: str | None = None,
    connect: Connect = _sarvam_connect,
) -> str:
    """Run one streaming session. Always ends with exactly one final or one error event.
    Returns the final transcript (not logged: it may contain client details)."""
    try:
        language, mode = parse_lang(lang)
    except ValueError as e:
        await send({"type": "error", "message": str(e)})
        return ""

    acc = TranscriptAccumulator()
    url = realtime_url(language, model=model, mode=mode)
    try:
        async with connect(url, {"api-subscription-key": api_key}) as upstream:

            async def pump_audio() -> None:
                async for msg in client:
                    if isinstance(msg, bytes):
                        if msg:
                            await upstream.send(audio_frame(msg))
                    elif _is_stop(msg):
                        break
                # Graceful end: Sarvam flushes the last segment, sends its finals, then closes.
                await upstream.send(json.dumps({"event": "end"}))

            sender = asyncio.create_task(pump_audio())
            try:
                async for raw in upstream:
                    event = acc.on_upstream(raw)
                    if event:
                        await send(event)
                    if acc.error:
                        return ""
            finally:
                sender.cancel()
    except ProviderError:
        raise
    except Exception as e:  # network, handshake, bad key: the client falls back to typing
        if acc.text:
            await send(acc.final())  # keep what was heard rather than losing it
            return acc.text
        await send({"type": "error", "message": "Live transcription unavailable"})
        raise ProviderError(f"sarvam realtime failed: {type(e).__name__}") from e

    await send(acc.final())
    return acc.text
