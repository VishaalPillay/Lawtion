"""Payment rules (zero-key) and the Hindi/Tamil money words behind them. Fictional lines."""

from datetime import date

import pytest

from lawtion.domain.schemas import FieldStatus, InputLanguage, PaymentDraft, PaymentMethod
from lawtion.understand.extract.payment import draft
from lawtion.understand.normalise import analysis_view, find_amounts, parse_amount

TODAY = date(2026, 12, 10)


def _rupees(text: str) -> list[int]:
    return [a.paise // 100 for a in find_amounts(analysis_view(text).latin, spoken=True)]


@pytest.mark.parametrize(
    ("said", "rupees"),
    [
        ("pandrah hazaar", 15_000),
        ("दो लाख", 200_000),
        ("dedh hazaar", 1_500),
        ("ढाई हजार", 2_500),
        ("साढ़े तीन हज़ार", 3_500),
        ("paune do hazaar", 1_750),
        ("sava teen sau", 325),
        ("do laakh pachaas hazaar", 250_000),
        ("ஏழாயிரம் ரூபாய்", 7_000),
        ("ரெண்டாயிரத்து ஐநூறு", 2_500),
        ("இருபத்தஞ்சாயிரம்", 25_000),
        ("oru latsam", 100_000),
        ("ettunooru", 800),
        ("5 aayiram", 5_000),
    ],
)
def test_hindi_and_tamil_money_words(said: str, rupees: int) -> None:
    assert _rupees(said) == [rupees]
    assert parse_amount(said) == rupees * 100


@pytest.mark.parametrize("said", ["do din baad", "aaru maasam", "saath", "uske saath gaye"])
def test_ordinary_words_that_are_also_numbers_are_not_money(said: str) -> None:
    assert _rupees(said) == []


def test_the_router_keeps_the_english_reading_until_the_model_is_retrained() -> None:
    assert find_amounts(analysis_view("pandrah hazaar").latin) == []


def _card(text: str, lang: InputLanguage = InputLanguage.en) -> PaymentDraft:
    return draft(text, lang, TODAY)


@pytest.mark.parametrize(
    ("text", "lang", "name", "rupees", "method"),
    [
        ("Murugan paid 2,000 by UPI", InputLanguage.en, "Murugan", 2_000, PaymentMethod.upi),
        ("Received 5000 cash from Selvi", InputLanguage.en, "Selvi", 5_000, PaymentMethod.cash),
        ("Cheque for 30000 received from Sudhir garu.", InputLanguage.en, "Sudhir", 30_000,
         PaymentMethod.cheque),
        ("UPI from Mr. Ansari, Rs. 20000", InputLanguage.en, "Ansari", 20_000, PaymentMethod.upi),
        ("Dhanapal's wife paid 800 rupees by cash", InputLanguage.en, "Dhanapal", 800,
         PaymentMethod.cash),
        ("सुनीता ने 2500 रुपये नकद दिए", InputLanguage.hi, "सुनीता", 2_500, PaymentMethod.cash),
        ("कमल के भाई ने 40 हज़ार फोनपे किए", InputLanguage.hi, "कमल", 40_000, PaymentMethod.upi),
        ("Aaj Gaurav ki taraf se ₹12,000 aaya NEFT se", InputLanguage.hi_en, "Gaurav", 12_000,
         PaymentMethod.bank),
        ("Ramu Baghel se 20k mile Paytm se", InputLanguage.hi_en, "Ramu Baghel", 20_000,
         PaymentMethod.upi),
        ("முருகன் இரண்டாயிரம் ரூபாய் ரொக்கமாக கொடுத்தார்", InputLanguage.ta, "முருகன்", 2_000,
         PaymentMethod.cash),
        ("2500 கேஷா ரஹீமாகிட்ட இருந்து", InputLanguage.ta, "ரஹீமா", 2_500, PaymentMethod.cash),
        ("ஸ்வப்னா 15000 ரூபாய் செக் மூலமா அனுப்பினாங்க", InputLanguage.ta, "ஸ்வப்னா", 15_000,
         PaymentMethod.cheque),
        ("Lakshmi kitta irundhu 1,000 cash vaanginen", InputLanguage.ta_en, "Lakshmi", 1_000,
         PaymentMethod.cash),
    ],
)  # fmt: skip
def test_a_payment_is_read_from_what_was_said(
    text: str, lang: InputLanguage, name: str, rupees: int, method: PaymentMethod
) -> None:
    card = _card(text, lang)
    assert (card.client_name.value, card.client_name.status) == (name, FieldStatus.inferred)
    assert (card.amount_paise.value, card.amount_paise.status) == (rupees * 100, FieldStatus.ok)
    assert (card.method.value, card.method.status) == (method, FieldStatus.ok)
    for field in (card.client_name, card.amount_paise, card.method):
        assert field.evidence
        assert field.evidence in text


def test_two_amounts_are_flagged_not_picked() -> None:
    card = _card("Harjinder ne pehle 25000 diye the, ab 2k aur diye UPI pe", InputLanguage.hi_en)
    assert (card.amount_paise.value, card.amount_paise.status) == (None, FieldStatus.ambiguous)
    assert "₹25,000" in (card.amount_paise.note or "")
    assert "₹2,000" in (card.amount_paise.note or "")


def test_two_ways_of_paying_are_flagged() -> None:
    card = _card("Kumar paid 5000, part cash and part UPI")
    assert (card.method.value, card.method.status) == (None, FieldStatus.ambiguous)


def test_a_phone_number_is_not_an_amount() -> None:
    card = _card("சங்கீதா (81770 23124) 1000 ரூபாய் போன்பே ல அனுப்பினாங்க", InputLanguage.ta)
    assert card.amount_paise.value == 100_000


def test_the_day_is_read_only_when_said() -> None:
    assert _card("Received 5000 cash from Selvi yesterday").occurred_on.value == date(2026, 12, 9)
    assert _card("Anand nethu 20000 NEFT pannaru", InputLanguage.ta_en).occurred_on.value == (
        date(2026, 12, 9)
    )
    assert _card("Murugan paid 2,000 by UPI").occurred_on.status is FieldStatus.missing
    # Hindi "kal" is yesterday or tomorrow: not read.
    kal = _card("अनिल ने कल 7000 दिए", InputLanguage.hi)
    assert kal.occurred_on.status is FieldStatus.missing
    # The payment was today; the hearing was yesterday.
    assert _card("Paid 2000 for yesterday's hearing").occurred_on.status is FieldStatus.missing


@pytest.mark.parametrize(
    "text",
    [
        "Fee received. 45,000. cheque.",  # no name said
        "Salma madam balance two thousand paid",  # an amount is not a name
        "Payment came by UPI",
        "Court se lautte hue 7500 mile",  # a place is not a name
    ],
)
def test_no_name_is_made_up(text: str) -> None:
    card = _card(text)
    assert card.client_name.value in (None, "Salma")


def test_a_name_after_an_opening_sentence() -> None:
    assert _card("Fee received. Meena. 45,000. cheque.").client_name.value == "Meena"


def test_nothing_is_read_from_a_line_with_no_payment_words() -> None:
    card = _card("Matter adjourned")
    for field in (card.client_name, card.amount_paise, card.method, card.occurred_on):
        assert field.status is FieldStatus.missing


def test_a_day_opening_the_line_is_passed_over_for_the_name() -> None:
    assert _card("நேத்து கலா ஐயாயிரம் கொடுத்தாங்க", InputLanguage.ta).client_name.value == "கலா"
    assert _card("Yesterday Ravi 2,000 GPay").client_name.value == "Ravi"


def test_an_account_is_where_money_landed_not_how_it_was_sent() -> None:
    assert _card("Ravi paid 3000 by GPay, came in my account").method.value is PaymentMethod.upi
    card = _card("Ravi 3000 அக்கவுண்ட்ல போட்டாரு", InputLanguage.ta_en)
    assert card.method.value is PaymentMethod.bank
    assert card.client_name.value == "Ravi"
