"""Without an AI key, a question goes straight to its answer only with a question cue, a sure
model, or advice (always refused). A bare fragment gets the two buttons instead. A sure model
never answers a stated next date as a question."""

import pytest

from lawtion.domain.schemas import Intent, QueryType
from lawtion.understand.extract.question import query_type
from lawtion.understand.normalise import analysis_view
from lawtion.understand.route import LABELS, load_intent_model, route

MODEL = load_intent_model()
pytestmark = pytest.mark.skipif(MODEL is None, reason="no intent model shipped")


class SureQuestion:
    def predict_proba(self, text: str) -> dict[str, float]:
        return {label: 0.97 if label == "question" else 0.0075 for label in LABELS}


@pytest.mark.parametrize(
    "text",
    [
        "I have an update on Selvam's case. The next date has been changed to 1st January 2027.",
        "Arun Prakash matter, the date has been moved to 12th January.",
        "Selvam case next date January 5 kku maathitaanga",
        "Arun ke case ki agli date 12 January kar di gayi hai",
    ],
)
def test_a_stated_date_is_never_answered_as_a_question(text: str) -> None:
    routed = route(analysis_view(text), model=SureQuestion())
    assert routed.intent is Intent.unclear
    assert routed.buttons[0] is Intent.hearing_update


@pytest.mark.parametrize(
    "text",
    [
        "Selvam next date",  # no date said
        "Selvam next date eppo",
        "Selvam ki agli date kab hai",
        "Was Selvam's case posted to Monday",
        "Selvam case January 5 kku post aachaa",
        "is the next date 12th January",
        "செல்வம் கேஸ் ஜனவரி 5 அடுத்த தேதி மாத்திட்டாங்களா",
        "right so is Selvam's next date in February",
    ],
)
def test_asking_about_a_date_is_still_answered(text: str) -> None:
    assert route(analysis_view(text), model=SureQuestion()).intent is Intent.question


@pytest.mark.parametrize("text", ["next date", "அடுத்த தேதி", "अगली तारीख"])
def test_a_bare_fragment_asks_which(text: str) -> None:
    assert route(analysis_view(text), model=MODEL).intent is Intent.unclear


@pytest.mark.parametrize(
    "text",
    [
        "What do I have tomorrow?",
        "நாளைக்கு எனக்கு என்ன கேஸ் இருக்கு?",
        "kaun kaun paise baaki hai?",
        "ஜட்ஜ் ஜாமீன் குடுப்பாரா?",
        "judge sahab Prakash ko bail denge kya?",
    ],
)
def test_real_questions_and_advice_still_go_to_the_question_path(text: str) -> None:
    assert route(analysis_view(text), model=MODEL).intent is Intent.question


def test_asking_a_cases_next_day_is_a_next_date_question() -> None:
    view = analysis_view("When is Selvam next day?")
    assert route(view, model=MODEL).intent is Intent.question
    assert query_type(view) is QueryType.next_date


def test_a_court_word_like_argue_does_not_turn_an_update_into_advice() -> None:
    view = analysis_view("Abdul case IA argue panniten order Friday")
    assert route(view, model=load_intent_model()).intent is not Intent.question
