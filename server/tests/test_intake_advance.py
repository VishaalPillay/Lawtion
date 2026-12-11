"""Whether an advance was paid is only ever what the lawyer said: naming an advance is not
paying it. Fictional names."""

from datetime import date

import pytest

from lawtion.domain.schemas import AdvanceStatus, FieldStatus, InputLanguage, NewCaseDraft
from lawtion.understand import llm
from lawtion.understand.extract.new_case import draft
from lawtion.understand.normalise import analysis_view

TODAY = date(2026, 12, 10)
PAID, NOT_PAID, NOT_SAID = AdvanceStatus.paid, AdvanceStatus.not_paid, AdvanceStatus.not_said


def _card(text: str) -> NewCaseDraft:
    return draft(text, InputLanguage.en, TODAY)


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("advance 5000 paid", PAID),
        ("he gave 5000 as advance", PAID),
        ("5000 advance received in cash", PAID),
        ("advance 5000 kuduthaar", PAID),
        ("advance 5000 diya", PAID),
        ("advance 5000 de diya", PAID),
        ("advance 5000, paid by UPI", PAID),
        ("an advance of 5000 and he paid it today", PAID),
        ("advance 5000 paid, balance later", PAID),
        ("advance 5000 hasn't been paid", NOT_PAID),
        ("advance 5000 not paid yet", NOT_PAID),
        ("he will pay the advance of 5000", NOT_PAID),
        ("yet to pay 5000 advance", NOT_PAID),
        ("advance 5000 innum kudukala", NOT_PAID),
        ("advance 5000 abhi nahi diya", NOT_PAID),
        ("advance 5000 baad mein dega", NOT_PAID),
        ("advance 5000 to be collected", NOT_PAID),
        ("advance 5000 diya jayega", NOT_PAID),
        ("court fee paid, advance 5000 pending", NOT_PAID),
        ("advance 5000", NOT_SAID),
    ],
)
def test_paid_or_not_is_read_from_the_words(text: str, status: AdvanceStatus) -> None:
    card = _card(text)
    assert card.advance_status.value is status
    flagged = status is NOT_SAID
    assert (card.advance_status.status is FieldStatus.ambiguous) is flagged


@pytest.mark.parametrize(
    "text",
    [
        "advance 5000 tay kar diya",  # fixed it, didn't pay it
        "once the advance 5000 is received I will file",
        "advance 5000, client gave the documents",
        "advance 5000, he gave me his Aadhaar",
        "advance 5000 gave the documents also",
        "advance 5000 received notice from the other side",
        "advance 5000 shayad de diya hoga",
        "advance 5000 kuduthidunga",  # please give it
        "advance 5000 kuduthaa file pannalaam",  # if they give
        "advance 5000 vaanginaa dhaan file",
        "advance 5000 kuduthuduren nu sonnaaru",  # said they will give
        "I asked for 20000 advance, he gave 5000",
        "half the advance 5000 paid",
        "did he pay the advance 5000?",
        "naya client mila advance 5000 tay hua",
    ],
)
def test_never_paid_without_a_plain_report(text: str) -> None:
    assert _card(text).advance_status.value is not PAID


def test_no_advance_no_status() -> None:
    card = _card("New client Ravi, anticipatory bail, client paid the court fee")
    assert (card.advance_status.value, card.advance_status.status) == (None, FieldStatus.missing)
    assert card.advance_paise.value is None


def test_not_paid_without_an_amount_is_still_said() -> None:
    card = _card("New client Ravi, advance not paid yet")
    assert card.advance_paise.value is None
    assert card.advance_status.value is NOT_PAID


def _with_ai(text: str, **spans: str) -> NewCaseDraft:
    return llm.apply_new_case(
        _card(text), llm.SpanNewCase.model_validate(spans), analysis_view(text), TODAY, []
    )


def test_the_ai_points_and_our_rule_reads() -> None:
    text = "advance 5000. Phone 98000 00031. He paid it in cash."
    assert _card(text).advance_status.value is NOT_SAID  # the verb is two sentences away
    found = _with_ai(text, advance_paid_span="He paid it in cash").advance_status
    assert (found.value, found.status) == (PAID, FieldStatus.inferred)


@pytest.mark.parametrize(
    ("text", "span"),
    [
        ("advance 5000. Phone 98000 00031. Once it is received I file.", "it is received"),
        ("advance 5000. Phone 98000 00031.", "he paid it"),  # never said
        ("advance 5000, agreed.", "agreed"),
    ],
)
def test_the_ai_cannot_make_it_paid(text: str, span: str) -> None:
    assert _with_ai(text, advance_paid_span=span).advance_status.value is NOT_SAID
