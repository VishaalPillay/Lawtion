"""Without an AI key, a question goes straight to its answer only with a question cue, a sure
model, or advice (always refused). A bare fragment gets the two buttons instead."""

import pytest

from lawtion.domain.schemas import Intent
from lawtion.understand.normalise import analysis_view
from lawtion.understand.route import load_intent_model, route

MODEL = load_intent_model()
pytestmark = pytest.mark.skipif(MODEL is None, reason="no intent model shipped")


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


def test_a_court_word_like_argue_does_not_turn_an_update_into_advice() -> None:
    view = analysis_view("Abdul case IA argue panniten order Friday")
    assert route(view, model=load_intent_model()).intent is not Intent.question
