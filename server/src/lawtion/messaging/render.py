"""Client update messages, built only from confirmed fields.

facts -> Jinja2 template (ta/hi/en) -> phrase lexicon or translator for free-text tasks
-> English gloss for the lawyer -> validator. Never sent from here: the lawyer reviews,
edits and taps "Share on WhatsApp" in the app.
"""

import re
from datetime import date
from pathlib import Path

from babel.dates import format_date
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel, Field

from lawtion.domain.schemas import FieldStatus, HearingDraft, Language, Outcome, TaskOwner
from lawtion.messaging.phrases import translate_purpose, translate_task
from lawtion.providers.base import ProviderError, Translator

LOCALES = {Language.en: "en_IN", Language.ta: "ta_IN", Language.hi: "hi_IN"}
DATE_FORMAT = "EEEE, d MMMM y"

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=False,  # noqa: S701  plain-text WhatsApp messages, never rendered as HTML
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=False,
    undefined=StrictUndefined,
)


def template_text(name: str, **values: object) -> str:
    """Render one message template (`<lang>/<name>.txt.j2`) and tidy its blank lines."""
    body = _env.get_template(name).render(**values)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


class MessageFacts(BaseModel):
    """The only things a client message may say. Built from the confirmed hearing."""

    client_name: str | None = None
    case_title: str | None = None
    case_number: str | None = None
    outcome: Outcome
    hearing_date: date | None = None
    today: date | None = Field(
        default=None, description="When the message is drafted; 'today' only if they match."
    )
    next_date: date | None = None
    next_purpose: str | None = None
    client_tasks: list[str] = Field(default_factory=list)

    @property
    def case_label(self) -> str | None:
        return self.case_number or self.case_title

    @property
    def held_on(self) -> date | None:
        """The hearing's day when it was not today (a hearing recorded later), else None."""
        if self.hearing_date and self.today and self.hearing_date != self.today:
            return self.hearing_date
        return None


class ClientMessageDraft(BaseModel):
    language: Language
    body: str
    gloss_en: str | None = Field(default=None, description="English meaning, for the lawyer.")
    source: str = Field(description="template | translated")
    flags: list[str] = Field(default_factory=list)


def facts_from_draft(
    draft: HearingDraft,
    *,
    client_name: str | None = None,
    case_title: str | None = None,
    case_number: str | None = None,
) -> MessageFacts:
    """Facts from a draft the lawyer has CONFIRMED. Refuses an unresolved outcome."""
    if draft.outcome.value is None or draft.outcome.status is FieldStatus.missing:
        raise ValueError("Outcome must be confirmed before drafting a client message.")
    tasks = [
        t.description
        for t in draft.tasks
        if t.owner.value is TaskOwner.client and t.owner.status is not FieldStatus.missing
    ]
    return MessageFacts(
        client_name=client_name,
        case_title=case_title,
        case_number=case_number,
        outcome=draft.outcome.value,
        next_date=draft.next_date.value,
        next_purpose=draft.next_purpose.value,
        client_tasks=tasks,
    )


def format_hearing_date(d: date, language: Language) -> str:
    return format_date(d, DATE_FORMAT, locale=LOCALES[language])


def _render(facts: MessageFacts, language: Language, tasks: list[str], purpose: str | None) -> str:
    template = _env.get_template(f"{language.value}/update.txt.j2")
    body = template.render(
        client_name=facts.client_name,
        case_label=facts.case_label,
        outcome=facts.outcome.value,
        held_on=format_hearing_date(facts.held_on, language) if facts.held_on else None,
        next_date=format_hearing_date(facts.next_date, language) if facts.next_date else None,
        purpose=purpose,
        tasks=tasks,
    )
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def _purpose_for(facts: MessageFacts, language: Language) -> tuple[str | None, list[str]]:
    """Purpose shown only with a next date; reserved/disposed say it in the outcome line."""
    p = facts.next_purpose
    if not p or not facts.next_date or facts.outcome not in {Outcome.adjourned, Outcome.heard}:
        return None, []
    if language is Language.en:
        return p[:1].lower() + p[1:], []
    known = translate_purpose(p, language)
    if known:
        return known, []
    return p, [f"Purpose kept in English (no translation): '{p}'."]


async def _tasks_for(
    facts: MessageFacts, language: Language, translator: Translator | None
) -> tuple[list[str], bool, list[str]]:
    lines: list[str] = []
    flags: list[str] = []
    translated = False
    for task in facts.client_tasks:
        line = translate_task(task, language)
        if line is None and translator is not None:
            try:
                line = await translator.translate(task, source=Language.en, target=language)
                translated = True
            except ProviderError:
                line = None
        if line is None:
            line = task.rstrip(".") + "."
            flags.append(f"Task kept in English (no translation): '{task}'.")
        lines.append(line)
    return lines, translated, flags


def validate_message(body: str, facts: MessageFacts, language: Language) -> list[str]:
    """Problems that mean the message no longer matches the confirmed facts.

    Run again after the lawyer edits the text, or after machine translation.
    """
    problems: list[str] = []
    scan = body
    for label in (facts.case_number, facts.case_title):
        if label:
            scan = scan.replace(label, " ")  # "O.S. 412 of 2025" is not a date
    if facts.held_on:
        scan = scan.replace(format_hearing_date(facts.held_on, language), " ")  # the hearing day
    if facts.next_date:
        want = format_date(facts.next_date, "d MMMM y", locale=LOCALES[language])
        if want not in body:
            problems.append(f"Next date '{want}' is missing or changed.")
        years = set(re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", scan))
        if years - {str(facts.next_date.year)}:
            problems.append(f"Message mentions another year: {', '.join(sorted(years))}.")
    elif re.search(r"(?<!\d)(?:19|20)\d{2}(?!\d)", scan):
        problems.append("Message mentions a date, but no next date was confirmed.")
    if facts.client_name and facts.client_name.split()[0] not in body:
        problems.append("Client's name is missing.")
    return problems


async def draft_client_message(
    facts: MessageFacts, language: Language, translator: Translator | None = None
) -> ClientMessageDraft:
    tasks, translated, flags = await _tasks_for(facts, language, translator)
    purpose, purpose_flags = _purpose_for(facts, language)
    body = _render(facts, language, tasks, purpose)
    gloss = None
    if language is not Language.en:
        en_tasks = [t.rstrip(".") + "." for t in facts.client_tasks]
        gloss = _render(facts, Language.en, en_tasks, _purpose_for(facts, Language.en)[0])
    flags += purpose_flags + validate_message(body, facts, language)
    return ClientMessageDraft(
        language=language,
        body=body,
        gloss_en=gloss,
        source="translated" if translated else "template",
        flags=flags,
    )
