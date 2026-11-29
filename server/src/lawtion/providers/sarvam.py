"""Sarvam AI: speech-to-text (batch + realtime relay) and translation. India-hosted.

Docs: https://docs.sarvam.ai (STT `POST /speech-to-text`, translate `POST /translate`,
realtime `wss://api.sarvam.ai/speech-to-text-realtime/ws`). Auth header for all three:
`api-subscription-key`. Model IDs are only sent when set in env; otherwise Sarvam's own
default model is used, so no model ID is hardcoded here.
"""

import base64
import json
import re
from typing import Any
from urllib.parse import urlencode

import httpx

from lawtion.domain.schemas import Language
from lawtion.providers.base import ProviderError

API = "https://api.sarvam.ai"
REALTIME_WS = "wss://api.sarvam.ai/speech-to-text-realtime/ws"
LANG_CODES = {Language.en: "en-IN", Language.ta: "ta-IN", Language.hi: "hi-IN"}
TRANSLATE_MAX_CHARS = 1000  # mayura:v1 limit (sarvam-translate:v1 allows 2000)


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
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as c:
                res = await c.post(
                    f"{API}/translate", json=body, headers={"api-subscription-key": self._key}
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
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as c:
                res = await c.post(
                    f"{API}/speech-to-text",
                    data=data,
                    files=files,
                    headers={"api-subscription-key": self._key},
                )
            res.raise_for_status()
            text = res.json()["transcript"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise ProviderError(f"sarvam stt failed: {type(e).__name__}") from e
        return str(text or "").strip()


# --- Realtime relay (browser PCM -> Sarvam -> partial/final transcripts) -----------------


def realtime_url(language: Language, *, model: str | None = None, mode: str | None = None) -> str:
    params = {"language_code": LANG_CODES[language], "sample_rate": "16000", "encoding": "linear16"}
    if model:
        params["model"] = model
    if mode:
        params["mode"] = mode
    return f"{REALTIME_WS}?{urlencode(params)}"


def audio_frame(pcm16: bytes) -> str:
    """One client->Sarvam frame: base64 of raw 16 kHz mono linear16 PCM (~100 ms chunks)."""
    return json.dumps({"event": "audio_input", "audio": base64.b64encode(pcm16).decode()})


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
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as c:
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
                    )
                    res.raise_for_status()
                    audios = res.json()["audios"]
                    clips.append(base64.b64decode("".join(audios)))
                except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
                    raise ProviderError(f"sarvam tts failed: {type(e).__name__}") from e
        return clips
