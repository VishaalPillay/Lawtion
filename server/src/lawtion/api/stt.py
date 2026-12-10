"""Speech to text: batch upload and the streaming relay.

Audio is never stored and never logged. Audio reaches Sarvam only when a key is set AND the
workspace has given AI consent (DPDP). Without either, callers fall back to the browser's
speech recognition or typing: nothing here crashes or hangs.

A client that connects with an input language (`en`, `hi`, `ta`, `ta_en`, `hi_en`) also gets
the understanding on the same socket (§7.2, D49): `understood` after `final`, then `patch`
if the AI changed fields. The older `en-IN`/`ta-IN`/`codemix` values get transcripts only.
"""

import contextlib
from collections.abc import AsyncIterator
from typing import Annotated, Any
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, WebSocket
from pydantic import BaseModel, ValidationError
from starlette.websockets import WebSocketDisconnect

from lawtion.api.deps import OptionalWorkspace, Session
from lawtion.api.understand import engine_env
from lawtion.config import Settings, get_settings
from lawtion.domain.schemas import (
    InputLanguage,
    Language,
    PatchEvent,
    SttResult,
    UnderstandContext,
    UnderstandRequest,
    UnderstoodEvent,
)
from lawtion.matching import names_hint
from lawtion.providers.base import ProviderError
from lawtion.providers.factory import get_stt, get_stt_with_fallback
from lawtion.providers.registry import KEY_NOT_SET
from lawtion.speech.chunked import relay_chunked
from lawtion.speech.relay import CLIENT_LANGS, relay
from lawtion.understand import engine
from lawtion.understand.context import cache

log = structlog.get_logger()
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
    context, _ = await cache.get(session, workspace_id)
    return names_hint(context.records) if context.cases else None


async def _fail(ws: WebSocket, message: str) -> None:
    await ws.send_json({"type": "error", "message": message})
    await ws.close()


async def _send_event(ws: WebSocket, event: BaseModel) -> None:
    await ws.send_json(event.model_dump(mode="json", by_alias=True))


async def _preview(text: str) -> None:
    """Hook for the speculative `preview` event, called with every partial. TODO (§8.7):
    after ~1.0-1.2 s of silence, run `engine.first_pass` on the text so far and send a
    `PreviewEvent`; make at most one speculative LLM call and reuse it if the final matches."""


async def _send_understanding(ws: WebSocket, req: UnderstandRequest, env: engine.Env) -> None:
    """`understood` at once from rules, then `patch` if the AI changed fields."""
    first = await engine.first_pass(req, env)
    await _send_event(ws, UnderstoodEvent(result=first.result))
    if first.refine is None:
        return
    refined = await first.refine()
    changed = engine.changed_fields(first.result, refined)
    if changed:
        await _send_event(ws, PatchEvent(changed=changed, result=refined))


@ws_router.websocket("/stt")
async def stt_stream(
    ws: WebSocket,
    workspace: OptionalWorkspace,
    session: Session,
    settings: Annotated[Settings, Depends(get_settings)],
    lang: str = "en-IN",
    sample_rate: int = 16000,
    case_id: UUID | None = None,
) -> None:
    """Browser PCM -> Sarvam realtime (or Groq Whisper, re-read every few seconds) ->
    partial/final transcripts (web/src/lib/audio/README.md)."""
    await ws.accept()
    key = settings.sarvam_api_key
    mode = CLIENT_LANGS[lang][1] if lang in CLIENT_LANGS else None
    batch = get_stt(settings, mode=mode)
    use_sarvam = settings.stt_provider == "sarvam" and key is not None
    if not use_sarvam and (settings.stt_provider != "groq" or batch is None):
        return await _fail(ws, KEY_NOT_SET)
    if workspace is None or not workspace.ai_consent:
        return await _fail(ws, NEEDS_CONSENT)
    if sample_rate != 16000:
        return await _fail(ws, "Only 16 kHz audio is supported")
    final_stt = None
    if batch is not None:  # Whisper takes a spelling hint; Sarvam's realtime API doesn't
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

    heard: str | None = None

    async def send(event: dict[str, Any]) -> None:
        nonlocal heard
        await ws.send_json(event)
        if event["type"] == "final":
            heard = event["text"]
        elif event["type"] == "partial":
            await _preview(event["text"])

    try:
        if use_sarvam and key is not None:
            await relay(
                incoming(),
                send,
                api_key=key.get_secret_value(),
                lang=lang,
                model=settings.stt_model,
            )
        elif batch is not None:  # Groq Whisper: no streaming API, re-read every few seconds
            await relay_chunked(incoming(), send, stt=batch, lang=lang, final_stt=final_stt)
    except ProviderError:
        pass  # relay already told the client; it falls back to typing
    except (WebSocketDisconnect, RuntimeError):
        return  # client went away mid-stream
    if heard and lang in InputLanguage:
        try:
            req = UnderstandRequest(
                transcript=heard,
                input_language=InputLanguage(lang),
                context=UnderstandContext(case_id=case_id),
            )
            await _send_understanding(ws, req, engine_env(session, workspace, settings))
        except (WebSocketDisconnect, RuntimeError):
            return  # the client closed after the transcript; nothing was lost
        except ValidationError:
            log.warning("understand_skipped", reason="transcript too long")
        except Exception as e:  # the transcript is already delivered; log the type only
            log.warning("understand_failed", error=type(e).__name__)
    with contextlib.suppress(RuntimeError):  # already closed
        await ws.close()
