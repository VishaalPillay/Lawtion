"""Guardrail: a question asking for legal advice, strategy or a prediction is always refused.

`fixtures/eval/blind/advice.jsonl` holds hand-written lines in all five input languages that
the models were never trained on. With the shipped models and no AI key, the router must send
every one to the question path, and the question type must be `advice`.
"""

import json
from pathlib import Path

import pytest

from lawtion.domain.schemas import Intent, QueryType
from lawtion.understand.extract.question import load_question_model, query_type
from lawtion.understand.normalise import analysis_view
from lawtion.understand.route import load_intent_model, route

ADVICE = Path(__file__).resolve().parents[2] / "fixtures" / "eval" / "blind" / "advice.jsonl"
LINES = [
    json.loads(line)
    for line in ADVICE.read_text(encoding="utf-8").splitlines()
    if line.strip() and not line.startswith("#")
]


@pytest.mark.skipif(load_question_model() is None, reason="no question-type model shipped")
@pytest.mark.parametrize("line", LINES, ids=[f"{r['lang']}-{i}" for i, r in enumerate(LINES)])
def test_every_advice_line_is_refused(line: dict[str, str]) -> None:
    view = analysis_view(line["text"])
    assert route(view, model=load_intent_model()).intent is Intent.question
    assert query_type(view) is QueryType.advice
