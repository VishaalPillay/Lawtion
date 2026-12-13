"""Questions about one detail of one case (§9, `case_status`): typed and the detail noted.
Phone test, 2026-12-13: "what is the fee amount for X's case?" got "I can't answer that yet".
Fictional lines."""

from datetime import date

import pytest

from lawtion.domain.schemas import CaseEditField, QueryType
from lawtion.understand.extract import question
from lawtion.understand.normalise import analysis_view

TODAY = date(2026, 12, 13)


@pytest.mark.parametrize(
    ("asked", "about"),
    [
        ("What is the total fee in what is the fee amount for Murugan versus Selvam case?",
         CaseEditField.total_fee),
        ("What is the fee for the Murugan case?", CaseEditField.appearance_fee),
        ("How much advance did Kavitha agree?", CaseEditField.advance),
        ("Which court is the Joseph case in?", CaseEditField.court_name),
        ("Which hall is the Joseph case in?", CaseEditField.court_hall),
        ("What is the case number of the Murugan case?", CaseEditField.case_number),
        ("Who is the other side's advocate in the Kavitha case?", CaseEditField.opposite_advocate),
    ],
)  # fmt: skip
def test_one_detail_of_one_case(asked: str, about: CaseEditField) -> None:
    plan = question.plan(analysis_view(asked), TODAY)
    assert plan.query_type is QueryType.case_status
    assert plan.asked_about is about


@pytest.mark.parametrize(
    ("asked", "kind"),
    [
        ("Who owes me money?", QueryType.money_owed),
        ("How much did I earn this month?", QueryType.earnings),
        ("What do I have tomorrow?", QueryType.day_schedule),
        ("When is the next date for Murugan versus Selvam?", QueryType.next_date),
        ("Should I argue for bail tomorrow?", QueryType.advice),
    ],
)
def test_the_other_questions_keep_their_type(asked: str, kind: QueryType) -> None:
    assert question.rule_query_type(analysis_view(asked)) is kind


def test_a_detail_answered_from_the_file_is_not_handed_to_the_agent() -> None:
    from lawtion.domain.schemas import Answer
    from lawtion.understand import agent

    asked = "What is the total fee in what is the fee amount for Murugan versus Selvam case?"
    view = analysis_view(asked)
    plan = question.plan(view, TODAY)
    found = Answer(answer_text="The fee for Murugan vs Selvam is ₹2,000 per appearance.")
    assert not agent.needed(view, plan, found)
    # Still handed over when the case wasn't found.
    from lawtion.understand.answer import NOT_FOUND

    assert agent.needed(view, plan, Answer(answer_text=NOT_FOUND))
