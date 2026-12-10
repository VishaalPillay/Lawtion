"""Client-task translation through a chat model (Groq, OpenAI or Gemini).

Only the free-text client tasks the phrase lexicon doesn't know come here ("Bring the
original sale deed"); the rest of the message is our own checked template. The model's
answer is checked before it is used: it must be in the target script and keep every
number the task had. Anything else raises ProviderError, so the line stays in English
with a note to the lawyer, never a wrong or invented line.
"""

import json
import re

from lawtion.domain.schemas import Language
from lawtion.providers.base import LlmProvider, ProviderError, Translator

NAMES = {Language.ta: "Tamil", Language.hi: "Hindi", Language.en: "English"}
SCRIPTS = {Language.ta: r"[஀-௿]", Language.hi: r"[ऀ-ॿ]"}
MAX_CHARS = 500

SYSTEM = """You translate one short instruction from a lawyer to their client, from English
into {lang}, for a WhatsApp message. Use simple, polite, everyday {lang} a client will
understand, in {lang} script. Keep people's names and every number exactly as written. Add
nothing, explain nothing, give no legal advice. Return only the translation."""

SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"translation": {"type": "string"}},
    "required": ["translation"],
}


class FallbackTranslator:
    """Try each translator in turn; the first good answer wins."""

    def __init__(self, translators: list[Translator]) -> None:
        self._all = translators
        self.name = "+".join(t.name for t in translators)

    async def translate(self, text: str, *, source: Language, target: Language) -> str:
        last: ProviderError | None = None
        for t in self._all:
            try:
                return await t.translate(text, source=source, target=target)
            except ProviderError as e:
                last = e
        raise last or ProviderError("no translator")


class LlmTranslator:
    def __init__(self, llm: LlmProvider) -> None:
        self._llm = llm
        self.name = llm.name

    async def translate(self, text: str, *, source: Language, target: Language) -> str:
        if source is target:
            return text
        if target not in SCRIPTS or len(text) > MAX_CHARS:
            raise ProviderError(f"{self.name} translate: unsupported request")
        raw = await self._llm.complete_json(
            system=SYSTEM.format(lang=NAMES[target]),
            user=text.strip(),
            schema=SCHEMA,
            name="translation",
        )
        try:
            out = str(json.loads(raw)["translation"]).strip()
        except (ValueError, KeyError, TypeError) as e:
            raise ProviderError(f"{self.name} translate: bad JSON") from e
        if not out or len(out) > 4 * len(text) + 40:
            raise ProviderError(f"{self.name} translate: empty or runaway answer")
        if not re.search(SCRIPTS[target], out):
            raise ProviderError(f"{self.name} translate: not in {NAMES[target]} script")
        if sorted(re.findall(r"\d+", text)) != sorted(re.findall(r"\d+", out)):
            raise ProviderError(f"{self.name} translate: numbers changed")
        return out
