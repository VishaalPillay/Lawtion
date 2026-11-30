"""`WS /ws/stt` for a batch-only STT provider (Groq Whisper): same protocol as `relay.py`.

    client -> binary Int16 LE mono PCM, 16 kHz       buffered here, never stored
    client -> text   {"type":"stop"}
    server -> text   {"type":"partial","text"}       the whole transcript so far
    server -> text   {"type":"final","text"}         exactly once
    server -> text   {"type":"error","message"}      only if nothing was heard

Every `every` seconds of new audio, the whole buffer is transcribed again and sent as a
partial (re-transcribing keeps words at chunk edges intact). After the first 12 s the gap
doubles, so a long update doesn't spend the provider's per-minute limit on previews. On stop,
one last pass gives the final, through `final_stt` (a backup provider) when one is given.
A short update (~10 s) costs 3-4 calls; a minute about 13.
"""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator

from lawtion.providers.base import ProviderError, SttProvider
from lawtion.providers.groq import SAMPLE_RATE, pcm_to_wav
from lawtion.speech.relay import Send, parse_lang

BYTES_PER_SECOND = SAMPLE_RATE * 2  # Int16 mono
MAX_SECONDS = 150  # past the web client's own 120 s cap: never buffer without bound


def _is_stop(message: str) -> bool:
    try:
        return json.loads(message).get("type") == "stop"
    except (ValueError, AttributeError):
        return False


async def relay_chunked(
    client: AsyncIterator[bytes | str],
    send: Send,
    *,
    stt: SttProvider,
    lang: str,
    every: float = 3.0,
    final_stt: SttProvider | None = None,
) -> str:
    """Run one streaming session over a batch provider. Ends with exactly one final or one
    error event. Returns the final transcript (not logged: it may contain client details)."""
    try:
        language, _mode = parse_lang(lang)
    except ValueError as e:
        await send({"type": "error", "message": str(e)})
        return ""

    pcm = bytearray()
    heard = ""
    step = int(every * BYTES_PER_SECOND)
    next_at = step

    async def transcribe(provider: SttProvider = stt) -> str:
        return await provider.transcribe(
            pcm_to_wav(bytes(pcm)), language=language, mime="audio/wav"
        )

    partial: asyncio.Task[None] | None = None

    async def update() -> None:
        nonlocal heard
        with contextlib.suppress(ProviderError):
            text = await transcribe()
            if text and len(text) >= len(heard) // 2:  # ignore a shorter, worse re-read
                heard = text
                await send({"type": "partial", "text": heard})

    async for msg in client:
        if isinstance(msg, str):
            if _is_stop(msg):
                break
            continue
        pcm.extend(msg)
        if len(pcm) > MAX_SECONDS * BYTES_PER_SECOND:
            break
        if len(pcm) >= next_at and (partial is None or partial.done()):
            slow = len(pcm) >= 12 * BYTES_PER_SECOND  # past 12 s: a preview every 6 s
            next_at = len(pcm) + (2 * step if slow else step)
            partial = asyncio.create_task(update())

    if partial is not None:
        await partial  # its partial goes out before the final, never after
    if len(pcm) < BYTES_PER_SECOND // 4:  # under 0.25 s: nothing was said
        await send({"type": "final", "text": heard})
        return heard
    try:
        final = await transcribe(final_stt or stt)
    except ProviderError:
        if heard:
            await send({"type": "final", "text": heard})  # keep what was heard
            return heard
        await send({"type": "error", "message": "Live transcription unavailable"})
        raise
    await send({"type": "final", "text": final or heard})
    return final or heard
