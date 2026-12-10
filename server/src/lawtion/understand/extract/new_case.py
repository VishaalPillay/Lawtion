"""New case: the rules don't read intake yet, so every field is honestly `missing`. With a key
and consent the LLM's spans fill it (`llm.apply_new_case`).

TODO: parties around "versus", client name and phone (`normalise.find_phones`), fee
agreement and advance (`normalise.find_amounts`), case-type keywords (§8.8).
"""

from lawtion.domain.schemas import InputLanguage, NewCaseDraft


def draft(transcript: str, language: InputLanguage) -> NewCaseDraft:
    return NewCaseDraft(transcript=transcript, input_language=language)
