"""Hearing update: today's pipeline (`extraction/`), unchanged, so `/api/understand` gives
the same draft as `/api/drafts/extract`. It reads the original transcript.

Its own LLM call does not follow D47 yet (ARCHITECTURE §8.3).
"""

from datetime import date

from lawtion.domain.schemas import ExtractRequest, HearingDraft, InputLanguage, Language
from lawtion.extraction.pipeline import extract_without_ai, refine_with_ai
from lawtion.providers.base import LlmProvider

# A hearing is recorded in the three client-message languages; code-mixed speech counts as
# its Indian language.
DRAFT_LANGUAGE = {
    InputLanguage.en: Language.en,
    InputLanguage.hi: Language.hi,
    InputLanguage.ta: Language.ta,
    InputLanguage.ta_en: Language.ta,
    InputLanguage.hi_en: Language.hi,
}


def _request(transcript: str, language: InputLanguage, today: date) -> ExtractRequest:
    return ExtractRequest(
        transcript=transcript, input_language=DRAFT_LANGUAGE[language], today=today
    )


def draft(transcript: str, language: InputLanguage, today: date) -> tuple[HearingDraft, bool]:
    """(draft from rules and classifiers, whether something is still unsure)."""
    return extract_without_ai(_request(transcript, language, today), today=today)


async def refine(
    current: HearingDraft, language: InputLanguage, today: date, llm: LlmProvider
) -> HearingDraft:
    req = _request(current.transcript, language, today)
    return await refine_with_ai(current, req, today=today, llm=llm)
