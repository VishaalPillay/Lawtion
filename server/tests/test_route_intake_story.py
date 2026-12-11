"""A client being taken on goes to the new-case card without the words "new case", and a lone
next-date word ("no case order yet", "a protection order") doesn't make it a hearing."""

import pytest

from lawtion.domain.schemas import Intent
from lawtion.understand.normalise import analysis_view
from lawtion.understand.route import LABELS, route


class Model:
    def __init__(self, top: str, p: float) -> None:
        self.top, self.p = top, p

    def predict_proba(self, text: str) -> dict[str, float]:
        rest = (1 - self.p) / (len(LABELS) - 1)
        return {label: self.p if label == self.top else rest for label in LABELS}


SURE_NEW, UNSURE_NEW = Model("new_case", 0.97), Model("new_case", 0.5)


@pytest.mark.parametrize("ai_available", [False, True])
@pytest.mark.parametrize(
    "text",
    [
        "Wants a protection order, fee 5000",
        "I have not filed it, so there is no case order or number",
    ],
)
def test_a_lone_order_word_does_not_hold_back_a_sure_model(text: str, ai_available: bool) -> None:
    routed = route(analysis_view(text), model=SURE_NEW, ai_available=ai_available)
    assert routed.intent is Intent.new_case
    assert routed.flags


@pytest.mark.parametrize(
    "text",
    [
        "no order today, the case was adjourned",  # an outcome
        "orders on 14th January",  # a date
        "client directed to pay 2000 as per the order",  # a duty
    ],
)
def test_a_real_hearing_is_still_never_overruled(text: str) -> None:
    assert route(analysis_view(text), model=SURE_NEW).intent is not Intent.new_case


@pytest.mark.parametrize("ai_available", [False, True])
@pytest.mark.parametrize(
    "text",
    [
        "My client is Arun Prakash and the opposing party is Selvam Raj, 2500 per appearance",
        "My client is Meena Das versus Ravi Teja, she wants damages",
        "Kavitha came to me for a complaint against her neighbour",
        "Mera client hai Anil Kumar, Rakesh ke khilaf",
    ],
)
def test_the_story_of_a_new_client(text: str, ai_available: bool) -> None:
    routed = route(analysis_view(text), model=UNSURE_NEW, ai_available=ai_available)
    assert routed.intent is Intent.new_case


@pytest.mark.parametrize(
    "text",
    [
        "My client is paying the fee today",  # no other side, no terms
        "My client is Selvam versus Murugan, adjourned",
        "My client is Selvam versus Murugan, next hearing 5th January",
        "My client is Selvam, should we go against the other side?",
    ],
)
def test_not_every_mention_of_a_client_is_a_new_one(text: str) -> None:
    assert route(analysis_view(text), model=Model("hearing_update", 0.5)).intent is not (
        Intent.new_case
    )


def test_a_model_sure_of_a_payment_beats_the_story() -> None:
    view = analysis_view("My client is Selvam versus Murugan, he paid 5000 rupees")
    assert route(view, model=Model("payment", 0.97)).intent is Intent.payment
