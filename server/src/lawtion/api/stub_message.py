"""English-only placeholder for the client message.

TODO(workstream B): replace with `lawtion.messaging` (Jinja2 templates for ta/hi/en, Babel
dates, phrase lexicon, English gloss, fact validator). Keep the `ClientMessageOut` shape.
Until then Tamil and Hindi requests get an honest English body plus a flag, never a bad
machine translation.
"""

from datetime import date

from lawtion.domain.schemas import (
    CaseSummary,
    ClientMessageOut,
    HearingEntryOut,
    Language,
    MessageSource,
    Outcome,
    TaskOwner,
)

_OUTCOME = {
    Outcome.adjourned: "Today's hearing was adjourned.",
    Outcome.heard: "Your case was heard today.",
    Outcome.order_reserved: "The court has reserved its order.",
    Outcome.disposed: "Your case was disposed of today. Please call me for details.",
}


def _long_date(d: date) -> str:
    # Weekday, day, month, year: dates are always shown in full.
    return d.strftime("%A, %d %B %Y")


def draft_message(
    hearing: HearingEntryOut, case: CaseSummary, language: Language
) -> ClientMessageOut:
    """Build the message from confirmed hearing fields only: nothing is added or inferred."""
    lines = [
        f"Hello {case.client_name}," if case.client_name else "Hello,",
        f"About your case {case.case_number}:" if case.case_number else "About your case:",
        _OUTCOME[hearing.outcome],
    ]
    if hearing.next_date:
        purpose = f" Purpose: {hearing.next_purpose}." if hearing.next_purpose else ""
        lines.append(f"Next hearing: {_long_date(hearing.next_date)}.{purpose}")
    client_tasks = [t.description for t in hearing.tasks if t.owner == TaskOwner.client]
    if client_tasks:
        lines.append("What you need to do:")
        lines.extend(f"- {t}" for t in client_tasks)

    flags: list[str] = []
    out_language = language
    if language != Language.en:
        out_language = Language.en
        flags.append(f"{language.value} templates are not built yet; showing English.")
    return ClientMessageOut(
        language=out_language,
        body="\n".join(lines),
        gloss_en=None,
        flags=flags,
        source=MessageSource.template,
    )
