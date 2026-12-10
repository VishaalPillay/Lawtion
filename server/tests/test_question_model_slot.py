"""The question-type model slot (§8.8): a model can choose the query type, but never override
the advice rule, and a low-confidence guess leaves the keyword rules in charge."""

from dataclasses import dataclass

import pytest

from lawtion.domain.schemas import QueryType
from lawtion.extraction import classifier
from lawtion.understand.extract import question
from lawtion.understand.normalise import analysis_view


@dataclass
class FakeModel:
    label: str
    p: float

    def predict_proba(self, text: str) -> dict[str, float]:
        rest = (1 - self.p) / (len(question.LABELS) - 1)
        return {lab: (self.p if lab == self.label else rest) for lab in question.LABELS}


def test_labels_are_every_query_type() -> None:
    assert set(question.LABELS) == {t.value for t in QueryType}


def test_no_model_file_means_rules_only() -> None:
    view = analysis_view("Who owes me money?")
    assert question.query_type(view) is question.rule_query_type(view) is QueryType.money_owed


def test_confident_model_decides() -> None:
    view = analysis_view("Murugan kitta evvalavu baaki?")
    assert question.query_type(view, FakeModel("money_owed", 0.9)) is QueryType.money_owed


def test_unsure_model_leaves_rules_in_charge() -> None:
    view = analysis_view("Who owes me money?")
    assert question.query_type(view, FakeModel("earnings", 0.4)) is QueryType.money_owed


@pytest.mark.parametrize("label", ["day_schedule", "unknown", "earnings"])
def test_model_never_overrides_advice(label: str) -> None:
    view = analysis_view("Will the judge grant bail tomorrow?")
    assert question.query_type(view, FakeModel(label, 0.99)) is QueryType.advice


def test_model_can_add_advice() -> None:
    view = analysis_view("namma jeyippoma?")
    assert question.query_type(view, FakeModel("advice", 0.8)) is QueryType.advice


def test_rules_only_when_model_disabled() -> None:
    view = analysis_view("Who owes me money?")
    assert question.query_type(view, None) is QueryType.money_owed


def test_wrong_labels_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    bad = classifier.LinearModel(name="question_type", classes=["a", "b"], weights={}, bias=[0, 0])
    monkeypatch.setattr(classifier, "load", lambda name: bad)
    question.load_question_model.cache_clear()
    try:
        assert question.load_question_model() is None
    finally:
        question.load_question_model.cache_clear()
