"""Provider interfaces (docs/ARCHITECTURE.md principle 5).

Everything AI sits behind one of these, chosen by env in `providers/factory.py`. Code that
uses a provider takes the interface, so tests pass fakes and the zero-key path passes None.
"""

from typing import Protocol

from lawtion.domain.schemas import Language


class ProviderError(RuntimeError):
    """A provider call failed. Callers fall back to the zero-key path, never crash."""


class Translator(Protocol):
    name: str

    async def translate(self, text: str, *, source: Language, target: Language) -> str: ...


class SttProvider(Protocol):
    name: str

    async def transcribe(self, audio: bytes, *, language: Language, mime: str) -> str: ...


class FallbackStt:
    """Try each STT provider in turn (e.g. Groq, then Sarvam when Groq is rate-limited)."""

    def __init__(self, providers: list[SttProvider]) -> None:
        self._all = providers
        self.name = "+".join(p.name for p in providers)

    async def transcribe(self, audio: bytes, *, language: Language, mime: str) -> str:
        last: ProviderError | None = None
        for p in self._all:
            try:
                return await p.transcribe(audio, language=language, mime=mime)
            except ProviderError as e:
                last = e
        raise last or ProviderError("no stt provider")


class LlmProvider(Protocol):
    """Structured extraction. Returns JSON text matching the schema it was given."""

    name: str
    model: str

    async def complete_json(self, *, system: str, user: str, schema: dict[str, object]) -> str: ...


class TtsProvider(Protocol):
    """Text -> spoken audio (WAV bytes, one clip per chunk of text)."""

    name: str

    async def synthesize(self, text: str, *, language: Language) -> list[bytes]: ...
