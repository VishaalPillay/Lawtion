"""Read aloud with a natural voice (Groq Orpheus or Sarvam Bulbul) for the daily briefing.

The text holds case names and clients, so it reaches a provider only with the workspace's AI
consent. Any refusal or failure is an error status, and the app reads the line with the
phone's own voice instead.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from lawtion.api.deps import Workspace
from lawtion.config import Settings, get_settings
from lawtion.domain.schemas import SpeechRequest
from lawtion.providers.base import ProviderError
from lawtion.providers.factory import get_tts
from lawtion.providers.groq import join_wavs

router = APIRouter(tags=["speech"])


@router.post(
    "/speech",
    response_class=Response,
    responses={
        200: {"content": {"audio/wav": {}}, "description": "The text spoken, as one WAV file."},
        403: {"description": "AI consent is off: nothing is sent to a voice service."},
        422: {"description": "The voice doesn't speak this language."},
        502: {"description": "The voice service failed."},
        503: {"description": "No voice service is set up."},
    },
)
async def speak(
    body: SpeechRequest,
    workspace: Workspace,
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    """Speak one line with the server's voice. The app falls back to the phone's voice."""
    if not workspace.ai_consent:
        raise HTTPException(403, "AI consent is off")
    tts = get_tts(settings)
    if tts is None:
        raise HTTPException(503, "No voice service is set up")
    try:
        clips = await tts.synthesize(body.text, language=body.language)
        audio = join_wavs(clips)
    except ProviderError as e:
        code = 422 if "only" in str(e) else 502
        raise HTTPException(code, "The voice service could not read this") from e
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
