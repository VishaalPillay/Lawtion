"""The case number, court and hall, read the same on the new-case card and the change card
(D62). Phone test, 2026-12-13: adding them by voice did nothing or asked "payment or
hearing?". Fictional lines."""

from datetime import date

import pytest

from lawtion.domain.schemas import CaseEditField, InputLanguage
from lawtion.understand.extract import case_details, case_edit, new_case
from lawtion.understand.normalise import analysis_view

TODAY = date(2026, 12, 13)
BASE = "Murugan versus Selvam. My client is Murugan. Criminal case against Selvam."


@pytest.mark.parametrize(
    ("said", "number", "hall", "court"),
    [
        ("Case number is OS 123 of 2026", "OS 123 of 2026", None, None),
        ("The case number is 456 of 2026.", "456 of 2026", None, None),
        ("Add case number CC 789/2026", "CC 789/2026", None, None),
        ("Court hall is 4", None, "Hall 4", None),
        ("Hall number twelve", None, "Hall 12", None),
        ("Court is Principal District Court Chennai", None, None,
         "Principal District Court Chennai"),
        ("The court name is Saidapet Magistrate Court", None, None, "Saidapet Magistrate Court"),
        ("Case is in court hall 3 of the City Civil Court", None, "Hall 3", "City Civil Court"),
    ],
)  # fmt: skip
def test_added_by_voice_on_the_new_case_card(
    said: str, number: str | None, hall: str | None, court: str | None
) -> None:
    card = new_case.draft(f"{BASE} {said}", InputLanguage.en, TODAY)
    assert card.case_number.value == number
    assert card.court_hall.value == hall
    assert card.court_name.value == court
    assert (card.petitioner.value, card.respondent.value) == ("Murugan", "Selvam")


@pytest.mark.parametrize(
    ("said", "field", "new"),
    [
        ("Case number is OS 123 of 2026", CaseEditField.case_number, "OS 123 of 2026"),
        ("Add case number CC 789/2026 to the Murugan case", CaseEditField.case_number,
         "CC 789/2026"),
        ("Case number for the Murugan case is OS 77 of 2026", CaseEditField.case_number,
         "OS 77 of 2026"),
        ("Court hall is 4", CaseEditField.court_hall, "Hall 4"),
        ("Hall number twelve", CaseEditField.court_hall, "Hall 12"),
        ("Set court hall 3 for Joseph case", CaseEditField.court_hall, "Hall 3"),
        ("Change the hall to 5 in Kavitha's case", CaseEditField.court_hall, "Hall 5"),
        ("The court name is Saidapet Magistrate Court", CaseEditField.court_name,
         "Saidapet Magistrate Court"),
        ("Change the court for the Murugan case to Egmore Magistrate Court",
         CaseEditField.court_name, "Egmore Magistrate Court"),
        ("Change the case number from OS 12 of 2025 to OS 21 of 2025", CaseEditField.case_number,
         "OS 21 of 2025"),
    ],
)  # fmt: skip
def test_said_about_a_saved_case(said: str, field: CaseEditField, new: str) -> None:
    assert case_edit.asks_to_change(analysis_view(said))
    card = case_edit.draft(said, InputLanguage.en)
    assert card.field.value is field
    assert card.new_value.value == new


@pytest.mark.parametrize(
    "said",
    [
        "New client Arun versus Selvam, case number 412 of 2026, fee 2000 per appearance",
        "Murugan case adjourned, court hall is 4, next date 5th January",
        "Murugan paid 2000, case number 412",
        "What is the case number of the Murugan case?",
        "Which court is the Murugan case in?",
    ],
)
def test_intake_hearings_payments_and_questions_are_not_changes(said: str) -> None:
    assert not case_edit.asks_to_change(analysis_view(said))


def test_a_case_number_needs_a_digit() -> None:
    assert case_details.case_number("Case number is not known yet") is None


@pytest.mark.parametrize(("said", "hall"), [("4", "Hall 4"), ("four", "Hall 4"), ("iv", "Hall IV")])
def test_halls_are_kept_as_the_diary_keeps_them(said: str, hall: str) -> None:
    assert case_details.hall_value(said) == hall
