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
