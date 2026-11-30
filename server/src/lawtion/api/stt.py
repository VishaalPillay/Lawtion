"""Speech to text: batch upload and the streaming relay.

Audio is never stored and never logged. Audio reaches Sarvam only when a key is set AND the
workspace has given AI consent (DPDP). Without either, callers fall back to the browser's
speech recognition or typing: nothing here crashes or hangs.
"""

import contextlib
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, WebSocket
from starlette.websockets import WebSocketDisconnect

from lawtion.api.deps import OptionalWorkspace, Session
from lawtion.config import Settings, get_settings
from lawtion.db import queries
from lawtion.domain.schemas import Language, SttResult
from lawtion.matching import names_hint
from lawtion.providers.base import ProviderError
from lawtion.providers.factory import get_stt, get_stt_with_fallback
from lawtion.providers.registry import KEY_NOT_SET
from lawtion.speech.chunked import relay_chunked
from lawtion.speech.relay import relay

router = APIRouter(tags=["speech"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024
NEEDS_CONSENT = "AI consent not given"


@router.post("/stt")
async def transcribe(
    audio: Annotated[UploadFile, File(description="Short clip (< 30 s), e.g. webm/ogg/wav.")],
    workspace: OptionalWorkspace,
    session: Session,
    settings: Annotated[Settings, Depends(get_settings)],
    language: Annotated[Language, Form()] = Language.en,
) -> SttResult:
    """Batch audio -> transcript: the fallback path and the offline outbox."""
    if get_stt(settings) is None:
        raise HTTPException(503, KEY_NOT_SET)
    if workspace is None or not workspace.ai_consent:
        raise HTTPException(403, NEEDS_CONSENT)
    provider = get_stt_with_fallback(settings, hint=await _hint(session, workspace.id))
    assert provider is not None  # checked above with the same settings
    data = await audio.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio is too long")
    if not data:
        raise HTTPException(422, "Audio is empty")
    try:
        text = await provider.transcribe(
            data, language=language, mime=audio.content_type or "audio/webm"
        )
    except ProviderError as e:
        raise HTTPException(502, "Speech service unavailable") from e
    return SttResult(text=text, provider=provider.name)


# Mounted at /ws (no /api prefix): see main.py.
ws_router = APIRouter()


async def _hint(session: Session, workspace_id: UUID) -> str | None:
    """The lawyer's party names and case numbers, so STT spells them as the diary does."""
    records = await queries.case_records(session, workspace_id)
    return names_hint(records) if records else None


async def _fail(ws: WebSocket, message: str) -> None:
    await ws.send_json({"type": "error", "message": message})
    await ws.close()


@ws_router.websocket("/stt")
async def stt_stream(
    ws: WebSocket,
    workspace: OptionalWorkspace,
    session: Session,
    settings: Annotated[Settings, Depends(get_settings)],
    lang: str = "en-IN",
    sample_rate: int = 16000,
) -> None:
    """Browser PCM -> Sarvam realtime (or Groq Whisper, re-read every few seconds) ->
    partial/final transcripts (web/src/lib/audio/README.md)."""
    await ws.accept()
    key = settings.sarvam_api_key
    batch = get_stt(settings, mode="codemix" if lang == "codemix" else None)
    use_sarvam = settings.stt_provider == "sarvam" and key is not None
    if not use_sarvam and (settings.stt_provider != "groq" or batch is None):
        return await _fail(ws, KEY_NOT_SET)
    if workspace is None or not workspace.ai_consent:
        return await _fail(ws, NEEDS_CONSENT)
    if sample_rate != 16000:
        return await _fail(ws, "Only 16 kHz audio is supported")
    final_stt = None
    if batch is not None:  # Whisper takes a spelling hint; Sarvam's realtime API doesn't
        mode = "codemix" if lang == "codemix" else None
        hint = await _hint(session, workspace.id)
        batch = get_stt(settings, mode=mode, hint=hint)
        final_stt = get_stt_with_fallback(settings, mode=mode, hint=hint)

    async def incoming() -> AsyncIterator[bytes | str]:
        while True:
            try:
                m = await ws.receive()
            except (WebSocketDisconnect, RuntimeError):
                return
            if m["type"] == "websocket.disconnect":
                return
            yield m.get("bytes") or m.get("text") or b""

    try:
        if use_sarvam and key is not None:
            await relay(
                incoming(),
                ws.send_json,
                api_key=key.get_secret_value(),
                lang=lang,
                model=settings.stt_model,
            )
        elif batch is not None:  # Groq Whisper: no streaming API, re-read every few seconds
            await relay_chunked(incoming(), ws.send_json, stt=batch, lang=lang, final_stt=final_stt)
    except ProviderError:
        pass  # relay already told the client; it falls back to typing
    except (WebSocketDisconnect, RuntimeError):
        return  # client went away mid-stream
    with contextlib.suppress(RuntimeError):  # already closed
        await ws.close()
