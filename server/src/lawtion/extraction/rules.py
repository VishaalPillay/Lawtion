"""Rule-based extractor: dates, outcome words, purposes, task owners.

TODO(workstream B): implement with dateparser + the Indian court-phrase lexicon
("posted to", "stood over to", "reserved for orders", ...). Until then every
field comes back `missing`, which keeps the confirm card honest.
"""

from datetime import date

from lawtion.domain.schemas import ExtractionSource, HearingDraft, Language


def extract_rules(transcript: str, *, today: date, language: Language) -> HearingDraft:
    return HearingDraft(
        transcript=transcript,
        input_language=language,
        hearing_date=today,
        extraction_source=ExtractionSource.rules,
        flags=["Rule extractor not implemented yet: fill fields manually."],
    )
