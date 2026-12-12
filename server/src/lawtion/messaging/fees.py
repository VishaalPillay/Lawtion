"""The polite payment reminder for a hearing's unpaid appearance fee.

Built only from the case's client, its number, the hearing's day and the fee charged: no
case facts. Never sent from here: the lawyer reads it, edits it if they like, and shares it
themselves.
"""

from datetime import date

from babel.numbers import format_decimal
from pydantic import BaseModel, Field

from lawtion.domain.schemas import Language
from lawtion.messaging.render import format_hearing_date, template_text


class FeeReminderFacts(BaseModel):
    client_name: str | None = None
    case_label: str | None = None
    hearing_date: date
    amount_paise: int


class FeeReminderDraft(BaseModel):
    language: Language
    body: str
    gloss_en: str | None = None
    flags: list[str] = Field(default_factory=list)


def format_rupees(paise: int) -> str:
    """₹1,00,000 the Indian way; paise only when there are some (₹1,250.50)."""
    rupees, rest = divmod(paise, 100)
    if rest:
        return "₹" + format_decimal(paise / 100, format="#,##,##0.00", locale="en_IN")
    return "₹" + format_decimal(rupees, format="#,##,##0", locale="en_IN")


def _render(facts: FeeReminderFacts, language: Language) -> str:
    return template_text(
        f"{language.value}/fee_reminder.txt.j2",
        client_name=facts.client_name,
        case_label=facts.case_label,
        hearing_date=format_hearing_date(facts.hearing_date, language),
        amount=format_rupees(facts.amount_paise),
    )


def validate_fee_reminder(body: str, facts: FeeReminderFacts, language: Language) -> list[str]:
    """Problems that mean the reminder no longer matches the fee and the hearing."""
    problems: list[str] = []
    if format_rupees(facts.amount_paise) not in body:
        problems.append(f"Amount '{format_rupees(facts.amount_paise)}' is missing or changed.")
    if format_hearing_date(facts.hearing_date, language) not in body:
        problems.append("The hearing's date is missing or changed.")
    if facts.client_name and facts.client_name.split()[0] not in body:
        problems.append("Client's name is missing.")
    return problems


def draft_fee_reminder(facts: FeeReminderFacts, language: Language) -> FeeReminderDraft:
    body = _render(facts, language)
    gloss = _render(facts, Language.en) if language is not Language.en else None
    return FeeReminderDraft(
        language=language,
        body=body,
        gloss_en=gloss,
        flags=validate_fee_reminder(body, facts, language),
    )
