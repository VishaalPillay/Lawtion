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
from lawtion.understand import llm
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
    assert card.advance_paise.value == 500_000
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
        "custody of the documents",  # custody alone is not a family case
        "I will defend him",  # "will" is not a will
        "New client Ravi",
    ],
)
def test_no_case_type_without_a_matter_word(text: str) -> None:
    assert _card(text).case_type.status is FieldStatus.missing


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("she wants to sue him", CaseType.civil),
        ("he wants his money back", CaseType.civil),
        ("claiming damages", CaseType.civil),
        ("paise wapas lene hain", CaseType.civil),
        ("consumer complaint", CaseType.civil),
        ("accused is in police custody", CaseType.criminal),
        ("complaint given, FIR registered", CaseType.criminal),
    ],
)
def test_the_case_type_follows_the_lawyers_words(text: str, kind: CaseType) -> None:
    assert _card(text).case_type.value is kind


def test_assault_with_a_money_claim_is_for_the_lawyer_to_pick() -> None:
    card = _card("Selvam assaulted my client, he is suing for damages")
    assert (card.case_type.value, card.case_type.status) == (None, FieldStatus.ambiguous)
    assert card.case_type.note is not None
    assert "check it" in card.case_type.note
    assert (card.category.value, card.category.status) == (
        "assaulted, damages",
        FieldStatus.inferred,
    )


@pytest.mark.parametrize(
    ("text", "matter"),
    [
        ("Crl MP 498A", "498A"),
        ("cheque bounce case", "cheque bounce"),
        ("he is suing him for money", "money"),
        ("नया क्लाइंट अनिल, तलाक का केस", "तलाक"),
        ("New client Ravi, police case", None),
    ],
)
def test_the_matter_is_what_the_dispute_is_about_as_said(text: str, matter: str | None) -> None:
    assert _card(text).category.value == matter


@pytest.mark.parametrize(
    ("text", "lang", "client"),
    [
        ("my client is basically Arun Prakash", InputLanguage.en, "Arun Prakash"),
        ("the client is actually a person called Meena Das", InputLanguage.en, "Meena Das"),
        ("client like, one Ravi Teja", InputLanguage.en, "Ravi Teja"),
        ("client vandhu Kavitha Raman, divorce", InputLanguage.ta_en, "Kavitha Raman"),
        ("client hai na Anil Kumar, bail", InputLanguage.hi_en, "Anil Kumar"),
        ("என் கிளையன்ட் வந்து கவிதா ராமன், ஜாமீன்", InputLanguage.ta, "கவிதா ராமன்"),
        ("मेरा क्लाइंट है अनिल कुमार, जमानत", InputLanguage.hi, "अनिल कुमार"),
        ("My client Arun Prakash. Versus Selvam Raj.", InputLanguage.en, "Arun Prakash"),
        ("client Meena Lakshmi Sundaram versus Ravi", InputLanguage.en, "Meena Lakshmi Sundaram"),
        ("client Arun Prakash opposite party Selvam Raj", InputLanguage.en, "Arun Prakash"),
        # the second name is the other party, not more of the client's
        ("client Chandrasekar Kaveri mela case", InputLanguage.ta_en, "Chandrasekar"),
        ("client Dinesh Padma opposite party", InputLanguage.en, "Dinesh"),
    ],
)
def test_the_whole_name_past_any_filler(text: str, lang: InputLanguage, client: str) -> None:
    assert _card(text, lang).client_name.value == client


@pytest.mark.parametrize(
    "text",
    [
        "my client is basically coming on Monday",
        "client actually wants a divorce",
        "client vandhu sonnaanga",  # "the client came and said"
        "கிளையன்ட் வந்து சொன்னாங்க",
    ],
)
def test_a_filler_does_not_turn_a_verb_into_a_name(text: str) -> None:
    assert _card(text).client_name.value is None


def test_a_fuller_name_from_the_ai_beats_part_of_it() -> None:
    text = "new client Arun, his full name is Arun Prakash"
    card = _card(text)
    assert card.client_name.value == "Arun"
    spans = llm.SpanNewCase(client_name_span="Arun Prakash")
    fuller = llm.apply_new_case(card, spans, analysis_view(text), TODAY, []).client_name
    assert (fuller.value, fuller.status) == ("Arun Prakash", FieldStatus.inferred)


def test_a_longer_ai_span_that_is_not_a_name_changes_nothing() -> None:
    text = "new client Arun wants divorce"
    spans = llm.SpanNewCase(client_name_span="Arun wants divorce")
    out = llm.apply_new_case(_card(text), spans, analysis_view(text), TODAY, [])
    assert out.client_name.value == "Arun"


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
    assert rupees(card.advance_paise.value) == advance


def test_an_amount_without_a_fee_word_is_not_read() -> None:
    card = _card("Kaveri lent 10000 to Vijay, recovery case")
    for field in (card.fee.total_paise, card.fee.appearance_fee_paise, card.advance_paise):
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
    assert card.court_name.value == "Fast track court Erode"  # the place is kept, as the diary does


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


def test_free_speech_names_the_client_the_other_party_and_the_matter() -> None:
    """The way a lawyer talked into the mic, with made-up names (2026-12-11)."""
    card = _card(
        "So I got a case today and my client is Arvind Menon and the opposition party is "
        "Prakash Iyer. So the case is basically a family dispute, Prakash Iyer hit my client. "
        "So, and my client wants to take action."
    )
    assert card.client_name.value == "Arvind Menon"
    assert (card.petitioner.value, card.respondent.value) == ("Arvind Menon", "Prakash Iyer")
    assert (card.case_type.value, card.case_type.status) == (CaseType.family, FieldStatus.inferred)


@pytest.mark.parametrize(
    "text",
    [
        "Prakash Iyer attacked my client, punched him in the face.",
        "Prakash Iyer says my client is coming on Monday.",
        "Prakash Iyer knows the client is Tamil speaking.",
        "I met Prakash Iyer and my client lost money.",
    ],
)
def test_a_word_after_client_that_is_no_name_is_left_empty(text: str) -> None:
    assert _card(text).client_name.value is None


@pytest.mark.parametrize(
    "text",
    [
        "New client Arvind. The opposing party is Prakash Iyer.",
        "New client Arvind and the opponent is Prakash Iyer.",
        "New client Arvind, the opposition party is Prakash Iyer hit him.",
    ],
)
def test_other_words_for_the_other_party(text: str) -> None:
    assert _card(text).respondent.value == "Prakash Iyer"


STORY = (
    "My client is Arun Prakash and he came to me for a complaint, Selvam tried to stab him. "
    "He wants him in jail and getting money for the damage. I've asked an advance of ten "
    "thousand rupees, which hasn't been paid yet, and an appearance fee of two thousand five "
    "hundred rupees per court appearance. Arun Prakash versus Selvam Raj."
)


def test_a_story_told_to_the_mic_fills_the_whole_card() -> None:
    card = _card(STORY)
    assert card.our_side.value is OurSide.complainant
    assert (card.case_type.value, card.case_type.status) == (
        CaseType.criminal,
        FieldStatus.ambiguous,
    )
    assert card.category.value == "stab, damage"
    assert card.fee.appearance_fee_paise.value == 250_000
    assert card.fee.total_paise.value is None
    assert card.advance_paise.value == 1_000_000
    assert card.advance_status.value is not None
    assert card.advance_status.value.value == "not_paid"


@pytest.mark.parametrize(
    "text",
    [
        "appearance fee of 2500 rupees",
        "hearing fee 2500",
        "2500 rupees per court appearance",
        "fee 2500 for each hearing",
    ],
)
def test_a_fee_charged_each_time(text: str) -> None:
    card = _card(text)
    assert card.fee.appearance_fee_paise.value == 250_000
    assert card.fee.total_paise.value is None


@pytest.mark.parametrize(
    "text",
    [
        "police complaint given and a recovery suit to file",  # two steps
        "he stabbed my client, she wants money back",  # what happened, no criminal step
    ],
)
def test_case_type_is_left_empty_when_both_could_be_meant(text: str) -> None:
    card = _card(text)
    assert (card.case_type.value, card.case_type.status) == (None, FieldStatus.ambiguous)


def test_a_phone_number_said_in_hindi_digits_is_read() -> None:
    card = _card(
        "नया केस, क्लाइंट रवि वर्मा, फ़ोन सात आठ शून्य शून्य शून्य शून्य शून्य शून्य दो एक, फ़ीस पच्चीस हज़ार।",
        InputLanguage.hi,
    )
    assert card.client_phone.value == "+917800000021"
    assert card.fee.total_paise.value == 2_500_000  # फ़ीस is a fee word; हज़ार। keeps its "a"


def test_a_phone_number_said_in_tamil_digits_is_read() -> None:
    card = _card(
        "புது கேஸ், கிளையன்ட் கமலா, போன் ஒன்பது ஏழு பூஜ்யம் பூஜ்யம் பூஜ்யம் பூஜ்யம் "
        "பூஜ்யம் பூஜ்யம் மூணு ஒன்னு, பீஸ் இருபதாயிரம்.",
        InputLanguage.ta,
    )
    assert card.client_phone.value == "+919700000031"
    assert card.fee.total_paise.value == 2_000_000  # பீஸ் reads "piis": Tamil has no "f"


def test_a_few_hindi_number_words_are_not_a_phone() -> None:
    card = _card("Naya client Sunil, do teen din mein ek baar milna hai.", InputLanguage.hi_en)
    assert card.client_phone.value is None
