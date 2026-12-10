"""Payment: the rules don't fill the card yet, so every field is honestly `missing` (the case
is still matched). With a key and consent the LLM's spans fill it (`llm.apply_payment`).

TODO: amount (`normalise.find_amounts`), method words, the day (default today, `inferred`),
the client's name.
"""

from lawtion.domain.schemas import InputLanguage, PaymentDraft


def draft(transcript: str, language: InputLanguage) -> PaymentDraft:
    return PaymentDraft(transcript=transcript, input_language=language)
