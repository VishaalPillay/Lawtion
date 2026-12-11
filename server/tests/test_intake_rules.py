"""New-case (intake) rules, zero-key. Fictional names and phone numbers."""

from datetime import date

import pytest

from lawtion.domain.schemas import (
    CaseType,
    FeeKind,
    FieldStatus,
    InputLanguage,
    Language,
    NewCaseDraft,
    OurSide,
)
from lawtion.understand.extract.new_case import draft
from lawtion.understand.normalise import analysis_view, latin_words

TODAY = date(2026, 12, 10)


def _card(text: str, lang: InputLanguage = InputLanguage.en) -> NewCaseDraft:
    return draft(text, lang, TODAY)


def test_a_full_intake_is_read() -> None:
    card = _card(
        "New client Ravi Kumar, phone 98000 00031, divorce from Meena Kumar. Fee agreed "
        "20,000, advance 5,000. Next date 21st December. Send his messages in Tamil."
    )
    assert (card.client_name.value, card.client_name.status) == ("Ravi Kumar", FieldStatus.inferred)
    assert card.client_phone.value == "+919800000031"
    assert (card.petitioner.value, card.respondent.value) == ("Ravi Kumar", "Meena Kumar")
    assert (card.our_side.value, card.our_side.status) == (OurSide.petitioner, FieldStatus.inferred)
    assert (card.case_type.value, card.case_type.status) == (CaseType.family, FieldStatus.inferred)
    assert card.fee.total_paise.value == 2_000_000
    assert card.advance_paid_paise.value == 500_000
    assert card.fee.kind.value is FeeKind.fixed
    assert card.next_date.value == date(2026, 12, 21)
    assert card.client_language.value is Language.ta


@pytest.mark.parametrize(
    ("text", "lang", "client"),
    [
        ("Sir, new vakalat from Rani, NI Act 138 case.", InputLanguage.en, "Rani"),
        ("Arjun is my new client, land dispute against Venu.", InputLanguage.en, "Arjun"),
        ("I have been engaged by Manoj in a bail application", InputLanguage.en, "Manoj"),
        ("नया क्लाइंट, डेविड मैथ्यू जी, फोन 98000 00032", InputLanguage.hi, "डेविड मैथ्यू"),
        ("तौसीफ़ की तरफ से बेदखली फाइल करना है", InputLanguage.hi, "तौसीफ़"),
        ("புது கிளையன்ட் தினேஷ்", InputLanguage.ta, "தினேஷ்"),
        ("ஷீலா புது கிளையன்ட் - ஜாமீன் மனு", InputLanguage.ta, "ஷீலா"),
        ("Vakalat vaangiten Poongodi-kitte irundhu, MACT claim", InputLanguage.ta_en, "Poongodi"),
        ("naya matter Wasim, NDPS", InputLanguage.hi_en, "Wasim"),
    ],
)
def test_the_client_is_read_next_to_a_client_word(
    text: str, lang: InputLanguage, client: str
) -> None:
    assert _card(text, lang).client_name.value == client


@pytest.mark.parametrize(
    "text",
    [
        "vakalat sign ki, toh ab ye mera naya client hai",  # a verb, a pronoun: not names
        "Mamta ji ka phone aaya tha, vakalat sign ki",
        "New case, cheque bounce",
    ],
)
def test_no_client_is_made_up(text: str) -> None:
    assert _card(text, InputLanguage.hi_en).client_name.value is None


@pytest.mark.parametrize(
    ("text", "lang", "pet", "res"),
    [
        ("Case taken: Tamilselvi versus Shree Ganesh Agencies, bail", InputLanguage.en,
         "Tamilselvi", "Shree Ganesh Agencies"),
        ("புது வழக்கு, மீனா எதிர் தேவராஜ், குடும்ப வழக்கு", InputLanguage.ta, "மீனா", "தேவராஜ்"),
        ("नया क्लाइंट सुनीता वर्मा, पति राजेश वर्मा के खिलाफ तलाक का केस", InputLanguage.hi,
         "सुनीता वर्मा", "राजेश वर्मा"),
        ("Pudhu client Selvi, husband Kannan mela maintenance case", InputLanguage.ta_en,
         "Selvi", "Kannan"),
        ("new client imran sir raghavan opposite party encroachment suit", InputLanguage.en,
         "imran", "raghavan"),
    ],
)  # fmt: skip
def test_the_parties(text: str, lang: InputLanguage, pet: str, res: str) -> None:
    card = _card(text, lang)
    assert (card.petitioner.value, card.respondent.value) == (pet, res)


def test_the_case_is_against_the_brother_not_the_client() -> None:
    # "Karthikeyan's younger brother: a police case on him" — not a case against Karthikeyan.
    card = _card("கார்த்திகேயன் தம்பி மேல போலீஸ் கேஸ்", InputLanguage.ta)
    assert card.respondent.value is None


def test_a_client_who_got_a_notice_is_not_taken_as_filing() -> None:
    card = _card("New client Faizal, notice from Srinivas, against him, I will defend")
    assert card.petitioner.value is None


def test_the_name_after_other_party_stops_at_a_comma() -> None:
    card = _card("New sale deed suit, Kavitha is the other party, language Marathi.")
    assert card.respondent.value == "Kavitha"


def test_our_side_when_said() -> None:
    card = _card("Devi versus Sundaram, money suit, we are for the plaintiff.")
    assert (card.our_side.value, card.our_side.status) == (OurSide.petitioner, FieldStatus.ok)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("anticipatory bail", CaseType.criminal),
        ("cheque bounce case", CaseType.criminal),
        ("child custody petition", CaseType.family),
        ("घरेलू हिंसा का केस", CaseType.family),
        ("ஜீவனாம்சம் கேஸ்", CaseType.family),
        ("eviction ka case", CaseType.civil),
        ("வாடகை வழக்கு", CaseType.civil),
    ],
)
def test_the_case_type_from_what_the_matter_is(text: str, kind: CaseType) -> None:
    card = _card(text)
    assert (card.case_type.value, card.case_type.status) == (kind, FieldStatus.inferred)


@pytest.mark.parametrize(
    "text",
    [
        "accused is in police custody",  # custody alone is not a family case
        "I will defend him",  # "will" is not a will
        "New client Ravi",
    ],
)
def test_no_case_type_without_a_matter_word(text: str) -> None:
    assert _card(text).case_type.status is FieldStatus.missing


def test_words_of_two_kinds_of_case_are_flagged() -> None:
    card = _card("domestic violence case in the rent control court")
    assert (card.case_type.value, card.case_type.status) == (None, FieldStatus.ambiguous)


@pytest.mark.parametrize(
    ("text", "lang", "total", "appearance", "advance"),
    [
        ("Total fees 10,000, advance 3,000 kuduthaanga", InputLanguage.ta_en, 10_000, None,
         3_000),
        ("Arul versus Vetri Finance, per appearance 1,500 rupees", InputLanguage.en, None,
         1_500, None),
        ("fee 3000 rupees, Rs. 1200 advance by Paytm", InputLanguage.en, 3_000, None, 1_200),
        # "tay" belongs to the 2,500 nearest it; the 500 has no fee word of its own
        ("फीस पच्चीस सौ तय हुई, 500 आज ले ली", InputLanguage.hi, 2_500, None, None),
        ("fee irubadhu aayiram, ezhaayirathu ainooru ruba advance", InputLanguage.ta_en,
         20_000, None, 7_500),
    ],
)  # fmt: skip
def test_each_amount_takes_its_nearest_fee_word(
    text: str, lang: InputLanguage, total: int | None, appearance: int | None,
    advance: int | None,
) -> None:  # fmt: skip
    card = _card(text, lang)
    rupees = lambda paise: None if paise is None else paise // 100  # noqa: E731
    assert rupees(card.fee.total_paise.value) == total
    assert rupees(card.fee.appearance_fee_paise.value) == appearance
    assert rupees(card.advance_paid_paise.value) == advance


def test_an_amount_without_a_fee_word_is_not_read() -> None:
    card = _card("Kaveri lent 10000 to Vijay, recovery case")
    for field in (card.fee.total_paise, card.fee.appearance_fee_paise, card.advance_paid_paise):
        assert field.status is FieldStatus.missing


def test_a_lone_date_is_not_taken_as_the_next_hearing() -> None:
    assert _card("Recovery suit, petition to be filed on 20/1").next_date.value is None
    assert _card("Hearing 18 December ko", InputLanguage.hi_en).next_date.value == date(
        2026, 12, 18
    )


def test_two_phone_numbers_are_flagged() -> None:
    card = _card("New client Ravi, 98000 00031, his brother 98000 00032")
    assert (card.client_phone.value, card.client_phone.status) == (None, FieldStatus.ambiguous)


def test_court_and_case_number_as_said() -> None:
    card = _card("HMOP 628/2024, Fast track court Erode")
    assert card.case_number.value == "HMOP 628/2024"
    assert card.court_name.value == "Fast track court"


def test_punctuation_does_not_change_a_hindi_word() -> None:
    assert latin_words(analysis_view("नया क्लाइंट, डेविड")) == ["nayaa", "klaaint,", "devid"]


def test_a_firm_keeps_its_sri_and_a_person_loses_their_title() -> None:
    assert _card("Recovery suit, Rani versus Sri Muthu Agencies").respondent.value == (
        "Sri Muthu Agencies"
    )
    assert _card("Recovery suit, Rani versus Mr Kannan").respondent.value == "Kannan"


def test_a_relative_word_is_not_part_of_the_name() -> None:
    card = _card("கலா தன் கணவர் மணி மேல வழக்கு போடணும்னு வந்தாங்க", InputLanguage.ta)
    assert card.respondent.value == "மணி"
    # "against the uncle": no name was said, so none is put in
    assert _card("Naya case, mama ke khilaf", InputLanguage.hi_en).respondent.value is None


def test_land_in_hindi_script_is_civil() -> None:
    card = _card("रेखा की जमीन का मामला, फीस 5000", InputLanguage.hi)
    assert card.case_type.value is CaseType.civil


@pytest.mark.parametrize(
    ("said", "lang", "client"),
    [
        ("Irfan ka naya MACT claim case, fees 4000", InputLanguage.hi_en, "Irfan"),
        ("Took on Leela's eviction petition, opposite party is Ravi.", InputLanguage.en, "Leela"),
        ("I accepted Thomas sir's consumer complaint.", InputLanguage.en, "Thomas"),
        ("रेणु शर्मा की प्रॉपर्टी की फाइल आज खोली", InputLanguage.hi, "रेणु शर्मा"),
        ("गीता के लिए नया केस, इंजंक्शन", InputLanguage.hi, "गीता"),
        ("Kiran has engaged me for a partition suit.", InputLanguage.en, "Kiran"),
        ("Arul walked in wanting an eviction petition.", InputLanguage.en, "Arul"),
        ("नया मुवक्किल फ़रज़ाना, डिवोर्स का केस", InputLanguage.hi, "फ़रज़ाना"),
    ],
)
def test_the_client_from_whose_case_it_is(said: str, lang: InputLanguage, client: str) -> None:
    assert _card(said, lang).client_name.value == client


@pytest.mark.parametrize(
    ("said", "lang"),
    [
        # the kind of case, not a person
        ("cheque bounce ka naya case", InputLanguage.hi_en),
        ("रिकवरी का केस, फीस 5000", InputLanguage.hi),
        # the other side
        ("Rekha ke khilaf naya case", InputLanguage.hi_en),
        # a relative whose name wasn't said
        ("Srinivas's brother came to file a sale deed suit", InputLanguage.en),
        # a case "for sending a notice"
        ("मैंने नोटिस भेजने के लिए केस ले लिया", InputLanguage.hi),
    ],
)
def test_no_client_is_made_up_from_other_words(said: str, lang: InputLanguage) -> None:
    assert _card(said, lang).client_name.value is None


def test_hindi_script_divorce_and_recovery_and_cheating_have_a_kind() -> None:
    assert _card("डिवोर्स का केस", InputLanguage.hi).case_type.value is CaseType.family
    assert _card("रिकवरी का केस", InputLanguage.hi).case_type.value is CaseType.civil
    assert _card("naya client Faisal, cheating", InputLanguage.hi_en).case_type.value is (
        CaseType.criminal
    )
