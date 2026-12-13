"""Changing one detail of a case by voice (D62): what to change, the new value as said, and
the old one if said. Fictional lines."""

import pytest

from lawtion.domain.schemas import CaseEditField, FieldStatus, InputLanguage
from lawtion.understand.extract import case_edit
from lawtion.understand.normalise import analysis_view


@pytest.mark.parametrize(
    ("said", "field", "new"),
    [
        ("Change the client's phone number in the Murugan case to 98400 12345",
         CaseEditField.client_phone, "+919840012345"),
        ("Correct the advocate name in Kavitha's case to Raghavan",
         CaseEditField.opposite_advocate, "Raghavan"),
        ("Change the advocate name to Raghavan in the Murugan case",
         CaseEditField.opposite_advocate, "Raghavan"),
        ("In Joseph's case their advocate is now Suresh Babu",
         CaseEditField.opposite_advocate, "Suresh Babu"),
        ("Update the court hall for the Selvam case to Hall 4", CaseEditField.court_hall, "Hall 4"),
        ("Change case number of Murugan case to OS 123 of 2026",
         CaseEditField.case_number, "OS 123 of 2026"),
        ("Change the opposite party phone in Kavitha's case to 97000 11111",
         CaseEditField.opposite_party_phone, "+919700011111"),
        ("change the client name in ravi case to ravi kumar",
         CaseEditField.client_name, "Ravi Kumar"),
        ("Change the respondent's name in the Murugan case to Selvam Raj",
         CaseEditField.respondent, "Selvam Raj"),
    ],
)  # fmt: skip
def test_what_changes_and_to_what(said: str, field: CaseEditField, new: str) -> None:
    assert case_edit.asks_to_change(analysis_view(said))
    card = case_edit.draft(said, InputLanguage.en)
    assert card.field.value is field
    assert card.new_value.value == new


def test_the_other_side_waits_for_the_case_and_keeps_the_old_name() -> None:
    said = "Change the opposing party's name in Murugan versus Selvam case 2 from Selvam to Ravi."
    card = case_edit.draft(said, InputLanguage.en)
    assert card.field.value is None
    assert card.field.status is FieldStatus.ambiguous  # petitioner or respondent: from the case
    assert card.new_value.value == "Ravi"
    assert card.said_old_value.value == "Selvam"


@pytest.mark.parametrize(
    "said",
    [
        "Next date changed to 5th January in the Murugan case",
        "Murugan case adjourned, client to change his address",
        "What is the advocate's name in the Murugan case?",
        "Murugan paid 2000 by GPay",
        "New client Arun, phone 98400 12345, against Selvam",
        "Selvam case posted to 4th, change of advocate filed",
    ],
)
def test_hearings_questions_and_intake_are_not_changes(said: str) -> None:
    assert not case_edit.asks_to_change(analysis_view(said))


def test_a_number_that_isnt_a_mobile_is_flagged_not_saved() -> None:
    card = case_edit.draft("Change the client's phone in Ravi's case to 12345", InputLanguage.en)
    assert card.new_value.value is None
    assert card.new_value.status is not FieldStatus.ok


def test_a_first_name_said_finds_the_party_by_its_full_name() -> None:
    from uuid import uuid4

    from lawtion.domain.schemas import CaseSummary, OurSide

    case = CaseSummary(
        id=uuid4(),
        case_number=None,
        title="Lakshmi vs Karthik",
        petitioner="Lakshmi Narayanan",
        respondent="Karthik Narayanan",
        our_side=OurSide.respondent,  # even against what our side would suggest
    )
    said = "Change the opposing party's name in Lakshmi versus Karthik from Karthik to Kumar."
    card = case_edit.resolve_side(case_edit.draft(said, InputLanguage.en), case)
    assert card.field.value is CaseEditField.respondent
    assert card.field.status is FieldStatus.ok
    assert card.current_value == "Karthik Narayanan"


# --- Fees and the advance (phone test, 2026-12-13: read as a payment) ----------------------


@pytest.mark.parametrize(
    ("said", "field", "paise", "old"),
    [
        ("I want you to change the fee amount in Murugan's case from 1500 to 2000 per appearance.",
         CaseEditField.appearance_fee, 200_000, "₹1,500"),
        ("Increase the appearance fee for Murugan case to 3000 rupees",
         CaseEditField.appearance_fee, 300_000, None),
        ("Change the advance in Kavitha's case to 25,000", CaseEditField.advance, 2_500_000, None),
        ("Change the total fee for Joseph case to 40000", CaseEditField.total_fee, 4_000_000,
         None),
    ],
)  # fmt: skip
def test_a_fee_change_is_read_with_its_amounts(
    said: str, field: CaseEditField, paise: int, old: str | None
) -> None:
    assert case_edit.asks_to_change(analysis_view(said))
    card = case_edit.draft(said, InputLanguage.en)
    assert card.field.value is field
    assert card.new_amount_paise.value == paise
    assert card.said_old_value.value == old


def test_the_fee_said_plainly_takes_the_kind_the_case_has() -> None:
    from datetime import date
    from uuid import uuid4

    from lawtion.domain.schemas import CaseSummary, FeeAgreementOut, FeeKind

    case = CaseSummary(
        id=uuid4(),
        case_number=None,
        title="Murugan vs Selvam",
        petitioner="Murugan",
        respondent="Selvam",
        fee=FeeAgreementOut(
            kind=FeeKind.per_appearance,
            appearance_fee_paise=150_000,
            effective_from=date(2026, 12, 1),
        ),
    )
    said = "Change the fee in the Murugan case to 2500"
    card = case_edit.resolve_side(case_edit.draft(said, InputLanguage.en), case)
    assert card.field.value is CaseEditField.appearance_fee
    assert card.field.status is FieldStatus.inferred
    assert card.current_value == "₹1,500"


@pytest.mark.parametrize(
    "said",
    [
        "Murugan paid 2000 by GPay",
        "Murugan paid the advance of 20000",
        "New client Arun, fee 2000 per appearance",
        "What is the fee amount for Murugan versus Selvam case?",
    ],
)
def test_payments_intake_and_questions_about_fees_are_not_changes(said: str) -> None:
    assert not case_edit.asks_to_change(analysis_view(said))
