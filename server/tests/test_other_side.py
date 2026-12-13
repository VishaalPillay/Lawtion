"""The new-case card's other side (plan step 4): allegations by their usual names, whose phone
is whose, their advocate; and the AI's pointing grounded the same way. Fictional lines."""

from datetime import date

import pytest

from lawtion.domain.schemas import CaseType, FieldStatus, InputLanguage
from lawtion.understand.extract import new_case, other_side
from lawtion.understand.llm import allegations_field
from lawtion.understand.normalise import analysis_view

TODAY = date(2026, 12, 13)


@pytest.mark.parametrize(
    ("words", "label"),
    [
        ("he attacked my client", "Assault"),
        ("they threatened him", "Criminal intimidation"),
        ("wants his money back", "Recovery of money"),
        ("not returning the money", "Recovery of money"),
        ("the cheque bounced", "Cheque bounce"),
        ("dhamki di", "Criminal intimidation"),
        ("panam thiruppi tharala", "Recovery of money"),
        ("a heart attack last year", None),
        ("he came to court", None),
    ],
)
def test_the_label_table(words: str, label: str | None) -> None:
    assert other_side.label_for(words) == label


def test_allegations_keep_the_words_said_as_evidence() -> None:
    card = new_case.draft(
        "New client Murugan, his neighbour Selvam attacked him and threatened him.",
        InputLanguage.en,
        TODAY,
    )
    assert card.allegations.value == ["Assault", "Criminal intimidation"]
    assert card.allegations.status is FieldStatus.inferred
    assert card.allegations.evidence == "attacked, threatened"
    # All criminal and nothing else said the type: criminal, to check.
    assert (card.case_type.value, card.case_type.status) == (
        CaseType.criminal,
        FieldStatus.inferred,
    )


def test_criminal_and_civil_together_mark_the_type_for_checking() -> None:
    card = new_case.draft(
        "New client Arun, they are not returning his money and they threatened him, civil suit.",
        InputLanguage.en,
        TODAY,
    )
    assert set(card.allegations.value or []) == {"Recovery of money", "Criminal intimidation"}
    assert card.case_type.status is FieldStatus.ambiguous
    assert card.case_type.note == other_side.MIXED_NOTE


def test_phones_go_to_whoever_was_named_before_them() -> None:
    card = new_case.draft(
        "New client Murugan, assault. Client phone 98400 12345, opposite party number "
        "97890 11111, their advocate Ravi Kumar, 99400 22222.",
        InputLanguage.en,
        TODAY,
    )
    assert card.client_phone.value == "+919840012345"
    assert card.opposite_party_phone.value == "+919789011111"
    assert card.opposite_advocate_phone.value == "+919940022222"
    assert card.opposite_advocate.value == "Ravi Kumar"
    assert card.opposite_party_phone.status is FieldStatus.inferred


def test_a_number_after_a_full_stop_is_the_clients() -> None:
    card = new_case.draft(
        "Pudhu client Selvi, husband Kannan mela maintenance case. Phone 98000 00023.",
        InputLanguage.ta_en,
        TODAY,
    )
    assert card.client_phone.value == "+919800000023"
    assert card.opposite_party_phone.value is None


def test_two_numbers_for_one_person_are_never_picked() -> None:
    card = new_case.draft(
        "New client Ravi, phone 98400 12345 or 98400 54321.", InputLanguage.en, TODAY
    )
    assert card.client_phone.status is FieldStatus.ambiguous
    assert card.client_phone.value is None


def test_no_advocate_name_without_a_capitalised_name() -> None:
    card = new_case.draft(
        "New client Ravi, their advocate is not known yet.", InputLanguage.en, TODAY
    )
    assert card.opposite_advocate.value is None


BASE = "Murugan versus Selvam. My client is Murugan. Criminal case against Selvam."


@pytest.mark.parametrize(
    ("words", "advocate"),
    [
        ("Opposing Party advocate name is Raghavan", "Raghavan"),
        ("opposing party advocate name is raghavan", "Raghavan"),  # typed, no capitals
        ("The opposing party's advocate is Raghavan Iyer", "Raghavan Iyer"),
        ("The advocate for the opposing party is Raghavan", "Raghavan"),
        ("Opposite side advocate Raghavan", "Raghavan"),
        ("Their advocate is Mr Raghavan", "Mr Raghavan"),
        ("saamne waale ka vakil Sharma hai", "Sharma"),
    ],
)
def test_the_other_sides_advocate_however_it_is_said(words: str, advocate: str) -> None:
    card = new_case.draft(f"{BASE} {words}", InputLanguage.en, TODAY)
    assert card.opposite_advocate.value == advocate
    assert card.opposite_advocate.status is FieldStatus.inferred
    assert card.respondent.value == "Selvam"  # their advocate never becomes the other side


@pytest.mark.parametrize(
    "words",
    [
        "their advocate is changed",
        "their advocate is absent today",
        "opposing party advocate is not known",
        "opposing party advocate phone number is 98400 55555",
    ],
)
def test_no_advocate_name_from_words_that_are_not_one(words: str) -> None:
    card = new_case.draft(f"{BASE} {words}", InputLanguage.en, TODAY)
    assert card.opposite_advocate.value is None


def test_the_ais_allegation_words_must_have_been_said() -> None:
    view = analysis_view("New client Kumar, the builder cheated him and kept the deposit.")
    got = allegations_field(view, ["cheated him", "kept the deposit", "forged documents"])
    assert got.value == ["Cheating", "kept the deposit"]  # "forged documents" was never said
    assert got.status is FieldStatus.inferred


def test_the_other_side_said_in_the_passive_is_still_the_other_side() -> None:
    """Phone test, 2026-12-13: "was attacked by X" left both parties empty."""
    card = new_case.draft(
        "My client Sanjay was attacked by Suresh with a knife and wants to file a case.",
        InputLanguage.en,
        TODAY,
    )
    assert (card.petitioner.value, card.respondent.value) == ("Sanjay", "Suresh")


def test_arrested_by_the_police_names_no_party() -> None:
    card = new_case.draft("My client Arun was arrested by the police.", InputLanguage.en, TODAY)
    assert card.respondent.value is None


def test_a_fee_for_the_first_appearance_only_is_flagged() -> None:
    said = (
        "My client Sanjay against Suresh. 1500 per appearance and 20000 advance. Actually no, "
        "1500 is only for the first one. I'll update the later appearances later on."
    )
    card = new_case.draft(said, InputLanguage.en, TODAY)
    assert card.fee.appearance_fee_paise.value == 150000
    assert card.fee.kind.status is FieldStatus.ambiguous
    assert "first appearance" in (card.fee.kind.note or "")
