"""Asking for advice is refused in Hindi and Tamil too (CLAUDE.md guardrails). The rule is a
backstop under the trained question model: it fires first and nothing overrides it, so the
words it reads must not appear in ordinary diary questions or hearing updates."""

import pytest

from lawtion.domain.schemas import QueryType
from lawtion.understand.extract.question import query_type
from lawtion.understand.normalise import analysis_view


def rules(text: str) -> QueryType:
    return query_type(analysis_view(text), model=None)


@pytest.mark.parametrize(
    "text",
    [
        "नसरीन के ऑर्डर की अपील करने का कोई फायदा है क्या",  # is it worth appealing
        "murugan ko kyaa salaah duun, laren yaa chhor den?",
        "mujhe kyaa rananiiti apanaanii chaahie",
        "cheque case mein jeetne ki kitni umeed hai?",
        "Balwant ko bail mil jaaegii kyaa, aapako kyaa lagataa hai?",
        "appeal mein jeetenge kya hum?",
        "मुकदमा जीतेंगे क्या?",
        "இந்த அப்பீல் ஜெயிக்குமா?",
        "Anbu eviction case la namma jeyippomaa?",
        "இந்த வழக்கில் என்ன ஆலோசனை தருவீங்க",
        "Judge enna tiirppu solluvaarnu ninaikkiriingka?",
        "இந்த கேஸ்ல தோற்போமா?",
    ],
)
def test_hindi_and_tamil_advice_is_refused(text: str) -> None:
    assert rules(text) is QueryType.advice


@pytest.mark.parametrize(
    "text",
    [
        "Kumar case la judge kadaisi vaayppu kuduthaanga",  # the court gave a last chance
        "Selvi case jeyichom, order copy vaanganum",  # we won: an update, not a question
        "aaj Ramesh ka case jeet gaye",
        "Monday nu ninaikkiren, diary paarunga",  # "I think": not "what do you think"
        "kal mere kitne case hain?",
        "Murugan ki fees kab milegi?",
        "naalaikku enna case irukku?",
        "agli tareekh kab hai Shabana ki?",
    ],
)
def test_lookalikes_are_not_advice(text: str) -> None:
    assert rules(text) is not QueryType.advice
