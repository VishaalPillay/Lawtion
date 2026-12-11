"""Case matching when the lawyer says a party's name in Tamil or Hindi script. The names
are compared in the Latin view, and by a strict sound key that only Tamil and Hindi input
uses (Tamil writes one letter for k/g, t/d, p/b). Fictional names."""

from uuid import UUID

import pytest

from lawtion.domain.schemas import CaseMatchStatus
from lawtion.matching import CaseRecord, match_case
from lawtion.matching.cases import sound_key

ROSTER = [
    ("Selvi Murugan", "Rajendran"),
    ("Gopal", "Revathi"),
    ("Bharathi", "Kannan"),
    ("Deepak Chauhan", "Union Bank"),
    ("Fatima Begum", "Shakeel Ahmed"),
    ("Meenakshi", "Sundaram"),
    ("Rajesh Sharma", "Sunita Devi"),
    ("Selvam", "Ponnusamy"),
    ("Kamala", "Arjun"),
]
CASES = [
    CaseRecord(id=UUID(int=i + 1), title=f"{p} vs {r}", petitioner=p, respondent=r)
    for i, (p, r) in enumerate(ROSTER)
]


def matched(text: str) -> UUID | None:
    found = match_case(text, CASES)
    return found.case_id if found.status is CaseMatchStatus.matched else None


@pytest.mark.parametrize(
    ("text", "case"),
    [
        ("செல்வி வழக்கு இன்னைக்கு ஒத்திவைச்சாங்க", 1),
        ("கோபால் கேஸ் ஜனவரி 14க்கு", 2),
        ("பாரதி வழக்குல சாட்சி வரல", 3),
        ("दीपक का केस आज टल गया", 4),
        ("फ़ातिमा का केस आज टल गया", 5),
        ("மீனாட்சி வழக்கு தள்ளிப்போச்சு", 6),
        ("राजेश का केस आज टल गया", 7),
        ("செல்வம் வழக்கு இன்னைக்கு", 8),  # Selvam, not Selvi
    ],
)
def test_a_name_in_script_finds_its_case(text: str, case: int) -> None:
    assert matched(text) == UUID(int=case)


@pytest.mark.parametrize(
    "text",
    [
        "பரமசிவம் வழக்கு இன்னைக்கு ஒத்திவைச்சாங்க",  # not on the roster
        "हरीश का केस आज टल गया",
    ],
)
def test_a_name_not_on_the_roster_finds_nothing(text: str) -> None:
    assert matched(text) is None


def test_different_names_keep_different_sounds() -> None:
    for a, b in [("selvi", "selva"), ("kamal", "kamala"), ("ram", "ramu"), ("mani", "mano")]:
        assert sound_key(a) != sound_key(b)
    for a, b in [
        ("gopal", "kopaal"),
        ("bharathi", "paarati"),
        ("deepak", "tiipak"),
        ("lakshmi", "latsumi"),  # லட்சுமி
        ("lakshmanan", "latsumanan"),  # லட்சுமணன்
    ]:
        assert sound_key(a) == sound_key(b)


def test_english_input_is_matched_as_before() -> None:
    # The sound key is for script input only: typed "Kopal" is not Gopal.
    assert matched("Kopal case adjourned") is None
    assert matched("Gopal case adjourned") == UUID(int=2)


@pytest.mark.parametrize(
    ("said", "case"),
    [
        ("Selvy case adjourned", 1),  # spellings of one name still match
        ("Selvee case adjourned", 1),
        ("Gopaal case adjourned", 2),
    ],
)
def test_spellings_of_one_name_match(said: str, case: int) -> None:
    assert matched(said) == UUID(int=case)


@pytest.mark.parametrize(("said", "not_case"), [("Selva case adjourned", 1), ("Kamal case", 9)])
def test_a_different_final_vowel_is_another_person(said: str, not_case: int) -> None:
    # Selva is not Selvi (it may be Selvam's short name), Kamal is not Kamala.
    assert matched(said) != UUID(int=not_case)


def test_lakshmi_in_tamil_script_finds_her_case() -> None:
    cases = [
        CaseRecord(id=UUID(int=1), title="Lakshmi vs Prakash", petitioner="Lakshmi Devi",
                   respondent="Prakash"),
        CaseRecord(id=UUID(int=2), title="Ganesh vs Mohan", petitioner="Ganesh",
                   respondent="Mohan"),
    ]  # fmt: skip
    found = match_case("லட்சுமி கேஸ் பிப்ரவரி பத்துக்கு adjourn ஆயிடுச்சு", cases)
    assert (found.status, found.case_id) == (CaseMatchStatus.matched, UUID(int=1))
