"""Tamil and Hindi dates (ARCHITECTURE §8.7, normalisers): in their own script, in the Latin
view the engine reads, and as typed. Words that could mean two days stay unread."""

from datetime import date

import pytest

from lawtion.extraction.dates import find_dates
from lawtion.understand.normalise import analysis_view

TODAY = date(2026, 12, 10)  # a Thursday


def read(text: str) -> list[tuple[str, date]]:
    return [(c.kind, c.value) for c in find_dates(text, TODAY)]


@pytest.mark.parametrize(
    ("text", "kind", "value"),
    [
        ("செல்வி வழக்கு ஜனவரி 14ஆம் தேதிக்கு ஒத்திவைக்கப்பட்டது", "absolute", date(2027, 1, 14)),
        ("अगली तारीख सोमवार", "weekday", date(2026, 12, 14)),
        ("லட்சுமி கேஸ் வியாழக்கிழமை வருது", "weekday", date(2026, 12, 17)),
        ("அடுத்த வியாழக்கிழமை வாய்தா", "weekday", date(2026, 12, 17)),
        ("agle hafte somvaar", "weekday", date(2026, 12, 14)),
        ("கேஸ் நாளை மறுநாள்", "tomorrow", date(2026, 12, 12)),
        ("கேஸ் 14ம் தேதி", "day_only", date(2026, 12, 14)),
        ("எல்லா கேஸும் ஜனவரி 8க்கு", "absolute", date(2027, 1, 8)),
        ("வெள்ளிக்கிழமை வாய்தா", "weekday", date(2026, 12, 11)),
        ("केस 14 तारीख को लगा है", "day_only", date(2026, 12, 14)),
        ("நாளைக்கு கேஸ் இருக்கு", "tomorrow", date(2026, 12, 11)),
        ("Prabhu case adutha vaaram ku pottanga", "duration", date(2026, 12, 17)),
        ("case naalannikku", "tomorrow", date(2026, 12, 12)),
        ("Anil ka case agle hafte", "duration", date(2026, 12, 17)),
    ],
)
def test_reads_the_date_in_the_script_and_in_the_latin_view(
    text: str, kind: str, value: date
) -> None:
    assert read(text) == [(kind, value)]
    assert read(analysis_view(text).latin) == [(kind, value)]


@pytest.mark.parametrize(
    "text",
    [
        "kal mere kaun se kes hain?",  # kal: yesterday or tomorrow
        "parson ki date",  # parson: the day before yesterday or after tomorrow
        "velli vaangi kuduthaar",  # velli alone is also "silver"
        "திங்கள் சம்பளம்",  # thingal alone is also "month"
        "வியாழன் கிரகம்",  # viyaazhan alone is also Jupiter
        "Selvi case 3 tarikaa se",  # tarikaa is "way", not tarikh
        "me and my client went",  # "me" is not May
        "मैं कोर्ट गया",
    ],
)
def test_words_that_could_mean_two_things_stay_unread(text: str) -> None:
    assert read(text) == []
    assert read(analysis_view(text).latin) == []


def test_a_day_alone_is_inferred_and_says_so() -> None:
    (cand,) = find_dates("14 तारीख", TODAY)
    assert cand.inferred
    assert cand.notes


def test_a_time_is_not_a_day() -> None:
    assert read("hearing in March, 10am in court 3") == []


@pytest.mark.parametrize("text", ["agle somvaar", "அடுத்த வியாழக்கிழமை", "next Monday"])
def test_next_weekday_is_inferred_in_every_language(text: str) -> None:
    (cand,) = find_dates(text, TODAY)
    assert cand.inferred


def test_the_models_read_only_the_words_they_were_trained_with() -> None:
    """Growing the date tables must not shift the models' features without a retrain."""
    from lawtion.extraction.classifier import features

    assert not any(f.startswith("w:xmonthx") for f in features("janavari 8kku"))
    assert any(f.startswith("w:xmonthx") for f in features("january 8"))


@pytest.mark.parametrize(
    ("text", "value"),
    [
        # Day numbers as words, next to a month or a date word
        ("अगली तारीख चौदह जनवरी", date(2027, 1, 14)),
        ("naii taariikh athaarah maarcha", date(2027, 3, 18)),
        ("det 21 maarcha।", date(2027, 3, 21)),
        ("अगली सुनवाई चार तारीख", date(2027, 1, 4)),
        ("aadesh ke lie ikkiis taariikh", date(2026, 12, 21)),
        ("அடுத்த தேதி பதினைந்தாம் தேதி ஜனவரி", date(2027, 1, 15)),
        ("புது தேதி மார்ச் ஆறு", date(2027, 3, 6)),
        ("ஒத்தி வச்சாங்க இருபத்தெட்டாம் தேதிக்கு", date(2026, 12, 28)),
        ("இருபத்தி நாலாம் தேதி கேஸ்", date(2026, 12, 24)),
        ("irupatti naalaam teti", date(2026, 12, 24)),
        # A date word, then the day
        ("ekatarafaa sunavaaii kii det 25", date(2026, 12, 25)),
        ("அடுத்த தடவை, தேதி 12", date(2026, 12, 12)),
        ("client ko batana hai ki agli date 10 hai", date(2027, 1, 10)),
        # Hindi "on the Nth"
        ("aaj Govind ka matter nahi chala, 22 ko", date(2026, 12, 22)),
        ("रोशन लाल का मामला अब 5 को", date(2027, 1, 5)),
        # A bare ordinal at the end of a clause
        ("Thomas case adjourn 16th", date(2026, 12, 16)),
        ("summons serve aagala, hearing 11 th", date(2026, 12, 11)),
        ("defence evidence ku 5th, client ku sollanum", date(2027, 1, 5)),
    ],
)
def test_reads_days_said_as_words_and_bare_days(text: str, value: date) -> None:
    for view in (text, analysis_view(text).latin):
        assert [c.value for c in find_dates(view, TODAY)] == [value], view


@pytest.mark.parametrize(
    "text",
    [
        "ek tareekh mili",  # "a date", not the 1st
        "पहली तारीख पर आना",  # the first hearing, or the 1st?
        "stay 4 vaaram",  # how long a stay lasts is not the next date
        "chaar hafte mein jama karna",
        "date 10 days baad",
        "next date 11 baje",
        "the 2nd petitioner absent",
        "3rd week January la",
        "1st respondent ku notice",
        "11 baje aana hai",
        "first date 26 12 2026",  # a spaced date is not the 26th of this month
    ],
)
def test_lookalikes_are_not_a_day(text: str) -> None:
    for view in (text, analysis_view(text).latin):
        assert all(c.kind != "day_only" for c in find_dates(view, TODAY)), view


def test_a_weekday_and_its_day_are_one_date() -> None:
    found = find_dates("Tasks due Tuesday the 5th", TODAY)
    assert [(c.value, c.clash) for c in found] == [(date(2027, 1, 5), None)]
    found = find_dates("Adjourned to Monday the 15th.", TODAY)  # 15 Dec 2026 is a Tuesday
    assert [(c.value, c.clash) for c in found] == [
        (date(2026, 12, 15), "15 Dec 2026 is a Tuesday, but Monday was said.")
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Adjourned to Tuesday, 12 January for evidence.",
        "Next date is Tuesday 12th January.",
        "posted to 12 January, Tuesday",
        "agli date Tuesday ko 12 Jan lagi hai",
        "next date Tuesday 12th January",
    ],
)
def test_a_weekday_said_with_its_date_is_one_date(text: str) -> None:
    # Not "next Tuesday" (15 Dec) as a second date: 12 Jan 2027 is a Tuesday.
    found = find_dates(text, TODAY)
    assert [(c.value, c.clash) for c in found] == [(date(2027, 1, 12), None)]


def test_a_weekday_that_does_not_fit_its_date_is_flagged_not_guessed() -> None:
    from lawtion.domain.schemas import FieldStatus
    from lawtion.extraction.rules import extract_next_date

    found = find_dates("Adjourned to Monday, 12 January.", TODAY)
    assert [c.value for c in found] == [date(2027, 1, 12)]
    assert found[0].clash == "12 Jan 2027 is a Tuesday, but Monday was said."
    field, _, flags = extract_next_date("Adjourned to Monday, 12 January.", TODAY, None)
    assert field.status is FieldStatus.ambiguous
    assert any("but Monday was said" in f for f in flags)


@pytest.mark.parametrize(
    "text",
    [
        "Adjourned to the 2nd week of January.",  # a week, not the 2nd
        "Adjourned to Monday week",  # the Monday after next, not this one
        "Adjourned to Friday after next",
        "Adjourned to 31st February",  # no such day: unread, not moved to this month
    ],
)
def test_vague_or_impossible_dates_are_left_for_the_lawyer(text: str) -> None:
    from lawtion.extraction.rules import extract_next_date

    field, _, flags = extract_next_date(text, TODAY, None)
    assert field.value is None
    assert any("not found" in f for f in flags)


@pytest.mark.parametrize(
    "text",
    ["Adjourned to Monday or Tuesday", "agli date Monday ya Tuesday", "12th or 13th January"],
)
def test_two_dates_offered_are_ambiguous(text: str) -> None:
    found = find_dates(text, TODAY)
    assert len(found) == 1
    assert (found[0].clash or "").startswith("Two dates said")


def test_tamil_illa_is_not_or() -> None:
    found = find_dates("Murugan case naalaikku illa Jan 14 ku adjourn", TODAY)
    assert all(c.clash is None for c in found)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("pona date 5th, ippo 20th January ku pottanga", date(2027, 1, 20)),
        ("pichli date 5 ko thi, ab 20 January ko", date(2027, 1, 20)),
        ("पिछली तारीख 5 को थी, अब 20 जनवरी को", date(2027, 1, 20)),
        ("court ku pona appo judge 20th January ku pottanga", date(2027, 1, 20)),  # "went"
    ],
)
def test_the_previous_date_is_not_the_next_one(text: str, value: date) -> None:
    from lawtion.extraction.rules import extract_next_date

    field, _, _ = extract_next_date(text, TODAY, None)
    assert field.value == value


def test_a_date_corrected_while_speaking_is_the_later_one_flagged() -> None:
    from lawtion.domain.schemas import FieldStatus
    from lawtion.extraction.rules import extract_next_date

    field, _, flags = extract_next_date(
        "Adjourned to 14 January, actually 15 January.", TODAY, None
    )
    assert field.value == date(2027, 1, 15)
    assert field.status is FieldStatus.ambiguous
    assert any("Corrected while speaking" in f for f in flags)


# --- From the code review of the 2026-12-11 changes ------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "accused 2 ko bail mila",  # a person, not the 2nd
        "धारा 12 को हटाया",  # a section
        "A 2 ko bail mila",
        "जज ने दो तारीखें दीं",  # "two dates", not the 2nd
        "Adjourned to 2nd or 3rd week of January",
        "1st and 2nd accused absent",
    ],
)
def test_counts_are_not_days(text: str) -> None:
    assert find_dates(text, TODAY) == []


def test_two_dates_offered_stay_ambiguous_from_the_ai_too() -> None:
    from lawtion.domain.schemas import FieldStatus
    from lawtion.extraction.grounding import date_supported
    from lawtion.understand.llm import date_field

    view = analysis_view("agli date Monday ya Tuesday")
    field = date_field(view, "Monday ya Tuesday", TODAY)
    assert field.status is FieldStatus.ambiguous  # the AI's span offers two dates
    # Either date the lawyer offered is grounded in what was said
    for day in (date(2026, 12, 14), date(2026, 12, 15)):
        assert date_supported(day, "Monday ya Tuesday", view.original, TODAY)


def test_a_voice_correction_with_two_dates_is_ambiguous() -> None:
    from lawtion.corrections.grammar import _set_date
    from lawtion.domain.schemas import FieldStatus, HearingDraft

    draft = HearingDraft(transcript="x", hearing_date=TODAY)
    assert _set_date(draft, "change the next date to Monday or Tuesday", TODAY)
    assert draft.next_date.status is FieldStatus.ambiguous
