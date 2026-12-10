"""Groq Whisper speech-to-text: an alternative to Sarvam when only a Groq key is set.

`POST https://api.groq.com/openai/v1/audio/transcriptions` (OpenAI-compatible, multipart).
Whisper has no streaming endpoint, so `/ws/stt` uses `speech.chunked.relay_chunked`, which
re-transcribes the audio so far every few seconds for live partials.

Audio is never stored or logged; it leaves the server only with the workspace's AI consent
(checked by the route).
"""

import asyncio
import io
import wave

import httpx

from lawtion.domain.schemas import Language
from lawtion.providers import http
from lawtion.providers.base import ProviderError
from lawtion.providers.sarvam import split_for_tts

API = "https://api.groq.com/openai/v1/audio/transcriptions"
SAMPLE_RATE = 16_000
WHISPER_LANG = {Language.en: "en", Language.ta: "ta", Language.hi: "hi"}
# Whisper follows the spelling and register of its prompt: court words and Indian names help.
PROMPT = (
    "A lawyer's update after a court hearing in India. Adjourned, posted to, next date, "
    "counter affidavit, vakalat, cross-examination, PW1, O.S. No., C.C. No., petitioner, "
    "respondent, opposite party, my client."
)


def pcm_to_wav(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Int16 LE mono PCM (what the browser streams) -> a WAV file Whisper accepts."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


class GroqWhisperStt:
    """Batch STT. `mode="codemix"` (Tanglish) lets Whisper detect the language itself,
    which keeps English words in Latin script instead of forcing Tamil."""

    name = "groq"

    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        mode: str | None = None,
        hint: str | None = None,
        timeout: float = 15.0,
        max_retry_wait: float = 3.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key, self._model, self._mode = api_key, model, mode
        # The lawyer's own party names and case numbers: Whisper then spells "Saravanan",
        # not "Sorbanon", and the case can be matched.
        self._prompt = f"{PROMPT} {hint}" if hint else PROMPT
        self._timeout, self._max_retry_wait = timeout, max_retry_wait
        self._transport = transport

    async def transcribe(self, audio: bytes, *, language: Language, mime: str) -> str:
        data = {"model": self._model, "response_format": "json", "temperature": "0"}
        data["prompt"] = self._prompt
        if self._mode != "codemix":
            data["language"] = WHISPER_LANG[language]
        ext = {"audio/wav": "wav", "audio/ogg": "ogg", "audio/mp4": "m4a"}.get(mime, "webm")
        files = {"file": (f"audio.{ext}", audio, mime)}
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            async with http.client("groq", transport=self._transport) as c:

                async def post() -> httpx.Response:
                    return await c.post(
                        API, data=data, files=files, headers=headers, timeout=self._timeout
                    )

                res = await post()
                wait = _retry_after(res, self._max_retry_wait)
                if wait is not None:
                    await asyncio.sleep(wait)
                    res = await post()
            res.raise_for_status()
            text = res.json()["text"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise ProviderError(f"groq stt failed: {type(e).__name__}") from e
        return str(text or "").strip()


def _retry_after(res: httpx.Response, max_wait: float) -> float | None:
    """One retry for a short 429 burst; a long (daily) limit fails at once."""
    if res.status_code != 429:
        return None
    try:
        wait = max(0.0, float(res.headers.get("retry-after", "1")))
    except ValueError:
        return None
    return wait if wait <= max_wait else None


SPEECH_API = "https://api.groq.com/openai/v1/audio/speech"
SPEECH_MAX_CHARS = 200  # Orpheus takes at most 200 characters per request


def join_wavs(clips: list[bytes]) -> bytes:
    """WAV clips with the same format -> one WAV file with a true length in its header.

    Groq streams its WAV, so the header claims the maximum length (about 24 hours): some
    phones (Safari) refuse to play that or show a broken duration. The audio is read to
    its real end and written again, even for a single clip."""
    frames: list[bytes] = []
    fmt: tuple[int, int, int] | None = None
    for clip in clips:
        with wave.open(io.BytesIO(clip), "rb") as w:
            fmt = fmt or (w.getnchannels(), w.getsampwidth(), w.getframerate())
            frames.append(w.readframes(2**31 - 1))  # to the end, whatever the header says
    if fmt is None:
        raise ProviderError("no audio")
    channels, width, rate = fmt
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(b"".join(frames))
    return buf.getvalue()


class GroqTts:
    """Groq text-to-speech (Canopy Labs Orpheus): a natural English voice for the briefing.

    Orpheus speaks English (and Saudi Arabic), not Tamil or Hindi: other languages raise
    ProviderError, and the app reads them with the phone's own voice.
    """

    name = "groq"

    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        voice: str,
        timeout: float = 15.0,
        max_retry_wait: float = 3.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key, self._model, self._voice = api_key, model, voice
        self._timeout, self._max_retry_wait, self._transport = timeout, max_retry_wait, transport

    async def synthesize(self, text: str, *, language: Language) -> list[bytes]:
        if language is not Language.en:
            raise ProviderError("groq tts speaks English only")
        headers = {"Authorization": f"Bearer {self._key}"}
        clips: list[bytes] = []
        async with http.client("groq", transport=self._transport) as c:
            for chunk in split_for_tts(text, limit=SPEECH_MAX_CHARS):
                body = {
                    "model": self._model,
                    "voice": self._voice,
                    "input": chunk,
                    "response_format": "wav",
                }
                try:
                    res = await c.post(
                        SPEECH_API, json=body, headers=headers, timeout=self._timeout
                    )
                    wait = _retry_after(res, self._max_retry_wait)
                    if wait is not None:
                        await asyncio.sleep(wait)
                        res = await c.post(
                            SPEECH_API, json=body, headers=headers, timeout=self._timeout
                        )
                    res.raise_for_status()
                except httpx.HTTPError as e:
                    raise ProviderError(f"groq tts failed: {type(e).__name__}") from e
                if not res.content.startswith(b"RIFF"):
                    raise ProviderError("groq tts returned no WAV")
                clips.append(res.content)
        return clips
