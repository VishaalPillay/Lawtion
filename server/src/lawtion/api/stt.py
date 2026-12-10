"""Speech to text: batch upload and the streaming relay.

Audio is never stored and never logged. Audio and diary names reach a speech vendor only when
a key is set AND the workspace has given AI consent (DPDP). Without either, callers fall back
to the browser's speech recognition or typing: nothing here crashes or hangs.

Which engine hears which input language is a setting (`providers.factory.stt_engines`).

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
from lawtion.providers.base import KEY_NOT_SET, NEEDS_CONSENT, ProviderError
from lawtion.providers.factory import get_stt_with_fallback, stt_engines
from lawtion.speech.keyterms import session_keyterms
from lawtion.speech.relay import parse_lang, relay
from lawtion.understand import engine
from lawtion.understand.context import cache

log = structlog.get_logger()
router = APIRouter(tags=["speech"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024


@router.post("/stt")
async def transcribe(
    audio: Annotated[UploadFile, File(description="Short clip (< 30 s), e.g. webm/ogg/wav.")],
    workspace: OptionalWorkspace,
    session: Session,
    settings: Annotated[Settings, Depends(get_settings)],
    language: Annotated[Language, Form()] = Language.en,
) -> SttResult:
    """Batch audio -> transcript: the fallback path and the offline outbox."""
    if get_stt_with_fallback(settings) is None:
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
    """Browser PCM -> the speech engine for `lang` -> partial/final transcripts
    (web/src/lib/audio/README.md)."""
    await ws.accept()
    try:
        language = parse_lang(lang)
    except ValueError as e:
        return await _fail(ws, str(e))
    engines = stt_engines(settings, language)
    if not engines:
        return await _fail(ws, KEY_NOT_SET)
    if workspace is None or not workspace.ai_consent:
        return await _fail(ws, NEEDS_CONSENT)
    if sample_rate != 16000:
        return await _fail(ws, "Only 16 kHz audio is supported")
    context, _ = await cache.get(session, workspace.id)
    keyterms = session_keyterms(context.cases, today=engine.today_in_india(), case_id=case_id)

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
        await relay(incoming(), send, engines=engines, language=language, keyterms=keyterms)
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
