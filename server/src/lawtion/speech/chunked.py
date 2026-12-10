"""`StreamingSttProvider` over a batch-only recogniser (Groq Whisper), the last fallback.

Every `every` seconds of new audio, the whole buffer is transcribed again and sent as a
partial (re-transcribing keeps words at chunk edges intact). After the first 12 s the gap
doubles, so a long update doesn't spend the provider's per-minute limit on previews. At the
end, one last pass gives the committed text. A short update (~10 s) costs 3-4 calls; a minute
about 13. Audio is held in memory only.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager

from lawtion.domain.schemas import InputLanguage, Language
from lawtion.providers.base import ProviderError, SttEvent, SttProvider, SttSession
from lawtion.providers.groq import SAMPLE_RATE, pcm_to_wav

BYTES_PER_SECOND = SAMPLE_RATE * 2  # Int16 mono
HINT_CHARS = 600

# (mode, spelling hint) -> the batch recogniser for one session
MakeStt = Callable[[str | None, str | None], SttProvider]

_LANGS: dict[InputLanguage, tuple[Language, str | None]] = {
    InputLanguage.en: (Language.en, None),
    InputLanguage.hi: (Language.hi, None),
    InputLanguage.ta: (Language.ta, None),
    InputLanguage.ta_en: (Language.ta, "codemix"),
    InputLanguage.hi_en: (Language.hi, "codemix"),
}


def spelling_hint(keyterms: Sequence[str]) -> str | None:
    """Whisper takes no keyterms, but follows the spelling of its prompt."""
    kept: list[str] = []
    for term in keyterms:
        if len(", ".join([*kept, term])) > HINT_CHARS:
            break
        kept.append(term)
    return f"Names and words: {', '.join(kept)}." if kept else None


class _ChunkedSession:
    def __init__(self, stt: SttProvider, language: Language, every: float) -> None:
        self._stt, self._language = stt, language
        self._pcm = bytearray()
        self._heard = ""
        self._step = int(every * BYTES_PER_SECOND)
        self._next_at = self._step
        self._partial: asyncio.Task[None] | None = None
        self._out: asyncio.Queue[SttEvent | ProviderError | None] = asyncio.Queue()

    async def _transcribe(self) -> str:
        return await self._stt.transcribe(
            pcm_to_wav(bytes(self._pcm)), language=self._language, mime="audio/wav"
        )

    async def _preview(self) -> None:
        with contextlib.suppress(ProviderError):  # the final pass decides
            text = await self._transcribe()
            if text and len(text) >= len(self._heard) // 2:  # ignore a shorter, worse re-read
                self._heard = text
                self._out.put_nowait(SttEvent(text, committed=False))

    async def send(self, pcm16: bytes) -> None:
        self._pcm.extend(pcm16)
        size = len(self._pcm)
        if size >= self._next_at and (self._partial is None or self._partial.done()):
            slow = size >= 12 * BYTES_PER_SECOND  # past 12 s: a preview every 6 s
            self._next_at = size + (2 * self._step if slow else self._step)
            self._partial = asyncio.create_task(self._preview())

    async def finish(self) -> None:
        if self._partial is not None:
            await self._partial  # its partial goes out before the final, never after
        if len(self._pcm) >= BYTES_PER_SECOND // 4:  # under 0.25 s: nothing was said
            try:
                final = await self._transcribe()
            except ProviderError as e:
                self._out.put_nowait(e)
                return
            self._out.put_nowait(SttEvent(final or self._heard, committed=True))
        self._out.put_nowait(None)

    async def events(self) -> AsyncIterator[SttEvent]:
        while (item := await self._out.get()) is not None:
            if isinstance(item, ProviderError):
                raise item
            yield item

    def close(self) -> None:
        if self._partial is not None:
            self._partial.cancel()


class ChunkedStt:
    def __init__(self, name: str, make: MakeStt, *, every: float = 3.0) -> None:
        self.name, self._make, self._every = name, make, every

    @asynccontextmanager
    async def open(
        self, language: InputLanguage, *, keyterms: Sequence[str] = ()
    ) -> AsyncIterator[SttSession]:
        whisper_language, mode = _LANGS[language]
        session = _ChunkedSession(
            self._make(mode, spelling_hint(keyterms)), whisper_language, self._every
        )
        try:
            yield session
        finally:
            session.close()
