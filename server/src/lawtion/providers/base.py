"""Provider interfaces (docs/ARCHITECTURE.md principle 5).

Everything AI sits behind one of these, chosen by env in `providers/factory.py`. Code that
uses a provider takes the interface, so tests pass fakes and the zero-key path passes None.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Protocol

from lawtion.domain.schemas import InputLanguage, Language

KEY_NOT_SET = "key not set"
NEEDS_CONSENT = "AI consent not given"
STT_UNAVAILABLE = "Live transcription unavailable"


class ProviderError(RuntimeError):
    """A provider call failed. Callers fall back to the zero-key path, never crash.
    The message is logged, so it must never hold words, names or keys."""

    client_message = STT_UNAVAILABLE  # what a speech client is shown


class KeyNotSetError(ProviderError):
    """The provider has no usable key (missing, or the vendor rejected it)."""

    client_message = KEY_NOT_SET


class RateLimitedError(ProviderError):
    """The vendor said "too many requests", or that key and model is still cooling down
    after it did (`providers/limits.py`). The rules result stands; nothing waits."""


class ConnectError(ProviderError):
    """A live speech engine's socket didn't open. Worth one more try: a dropped name lookup
    or a slow handshake often works the second time."""


# --- Streaming speech to text ------------------------------------------------------------


@dataclass(frozen=True)
class SttEvent:
    text: str
    # True: this stretch of speech is finished and won't change. False: the stretch being
    # spoken so far; the next event for it replaces this one.
    committed: bool


class Transcript:
    """The events of one session -> the whole transcript so far."""

    def __init__(self) -> None:
        self._committed: list[str] = []
        self._partial = ""

    def add(self, event: SttEvent) -> str:
        if event.committed:
            if event.text.strip():
                self._committed.append(event.text.strip())
            self._partial = ""
        else:
            self._partial = event.text.strip()
        return self.text

    @property
    def text(self) -> str:
        return " ".join(p for p in (*self._committed, self._partial) if p)


class SttSession(Protocol):
    async def send(self, pcm16: bytes) -> None:
        """One frame (~100 ms) of 16 kHz mono Int16 little-endian PCM."""
        ...

    async def finish(self) -> None:
        """No more audio. `events()` then ends after the last committed text."""
        ...

    def events(self) -> AsyncIterator[SttEvent]:
        """Ends only after `finish()`. A failure, or the vendor closing first, raises
        `ProviderError`."""
        ...


class StreamingSttProvider(Protocol):
    """Live speech to text (ARCHITECTURE §7.4). `providers/README.md` has the contract."""

    name: str

    def open(
        self, language: InputLanguage, *, keyterms: Sequence[str] = ()
    ) -> AbstractAsyncContextManager[SttSession]:
        """One session. `keyterms`: names and court words, most useful first; the adapter
        trims them to its vendor's limit. Leaving the context closes the connection."""
        ...


def trim_keyterms(terms: Sequence[str], *, count: int, chars: int) -> list[str]:
    """The first `count` different terms. A term too long for the vendor is left out, never
    cut: half a name would teach the recogniser the wrong spelling."""
    kept: dict[str, str] = {}
    for term in terms:
        word = " ".join(term.split())
        if word and len(word) <= chars:
            kept.setdefault(word.casefold(), word)
    return list(kept.values())[:count]


# --- Other providers ---------------------------------------------------------------------


class Translator(Protocol):
    name: str

    async def translate(self, text: str, *, source: Language, target: Language) -> str: ...


class SttProvider(Protocol):
    name: str

    async def transcribe(self, audio: bytes, *, language: Language, mime: str) -> str: ...


class FallbackLlm:
    """Try each LLM in turn (e.g. the same Groq model on a backup key, then the backup)."""

    def __init__(self, providers: list[LlmProvider]) -> None:
        self._all = providers
        self.name = providers[0].name
        self.model = providers[0].model

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, object],
        name: str = "hearing_extraction",
        strict: bool = False,
    ) -> str:
        last: ProviderError | None = None
        for p in self._all:
            try:
                return await p.complete_json(
                    system=system, user=user, schema=schema, name=name, strict=strict
                )
            except ProviderError as e:
                last = e
        raise last or ProviderError("no llm")


class BudgetLlm:
    """A main LLM and its backup inside one deadline (D51), for the mic. Each provider but
    the last gets `MAIN_SHARE` of the time left, so a slow main still leaves the backup
    room; one that fails quickly leaves it nearly everything."""

    MAIN_SHARE = 0.6

    def __init__(self, providers: list[LlmProvider], budget_s: float) -> None:
        self._all, self.budget_s = providers, budget_s
        self.name = providers[0].name
        self.model = providers[0].model

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, object],
        name: str = "hearing_extraction",
        strict: bool = False,
    ) -> str:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.budget_s
        last: ProviderError | None = None
        for i, p in enumerate(self._all):
            left = deadline - loop.time()
            if left <= 0:
                break
            try:
                async with asyncio.timeout(
                    left * self.MAIN_SHARE if i < len(self._all) - 1 else left
                ):
                    return await p.complete_json(
                        system=system, user=user, schema=schema, name=name, strict=strict
                    )
            except TimeoutError:
                last = ProviderError(f"{p.name} took too long")
            except ProviderError as e:
                last = e
        raise last or ProviderError("llm timed out")


class FallbackTts:
    """Try each voice in turn (e.g. Groq on a backup key)."""

    def __init__(self, providers: list[TtsProvider]) -> None:
        self._all = providers
        self.name = providers[0].name

    async def synthesize(self, text: str, *, language: Language) -> list[bytes]:
        last: ProviderError | None = None
        for p in self._all:
            try:
                return await p.synthesize(text, language=language)
            except ProviderError as e:
                last = e
        raise last or ProviderError("no tts")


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
    """Structured extraction. Returns JSON text matching the schema it was given.
    `strict` asks the vendor to constrain its output to the schema; the schema must then
    suit strict mode (every property required, no others). Ignored where unsupported."""

    name: str
    model: str

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, object],
        name: str = "hearing_extraction",
        strict: bool = False,
    ) -> str: ...


class TtsProvider(Protocol):
    """Text -> spoken audio (WAV bytes, one clip per chunk of text)."""

    name: str

    async def synthesize(self, text: str, *, language: Language) -> list[bytes]: ...
