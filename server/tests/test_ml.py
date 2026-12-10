"""Trained classifiers: the plain-Python model, the combine rules, and the pipeline routing."""

import json
from datetime import date

import pytest

from lawtion.domain.schemas import (
    ExtractionSource,
    ExtractRequest,
    FieldStatus,
    Language,
    Outcome,
)
from lawtion.extraction import classifier, combine
from lawtion.extraction.classifier import LinearModel, features, load, train
from lawtion.extraction.combine import NONE, apply_ml, decide_outcome, decide_owner
from lawtion.extraction.pipeline import extract
from lawtion.extraction.rules import extract_rules

TOY = [
    ("matter adjourned to next week", "adjourned"),
    ("case got pushed to the 14th", "adjourned"),
    ("posted to monday for counter", "adjourned"),
    ("judge on leave, new date given", "adjourned"),
    ("suit dismissed with costs", "disposed"),
    ("case settled and closed", "disposed"),
    ("petition allowed today", "disposed"),
    ("appeal dismissed", "disposed"),
]


def test_features_are_normalised() -> None:
    f = features("Adjourned to 14th January")
    assert "w:adjourned" in f
    assert "w:xmonthx" in f  # month names collapse to one feature
    assert "w:xnumx" in f
    assert abs(sum(v * v for v in f.values()) - 1) < 1e-9  # L2-normalised


def test_train_predict_and_roundtrip(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = train("toy", TOY, ["adjourned", "disposed"], epochs=60, min_count=1)
    assert model.predict("the matter was pushed to friday")[0] == "adjourned"
    assert model.predict("the suit was dismissed")[0] == "disposed"
    p = model.proba("anything")
    assert abs(sum(p.values()) - 1) < 1e-9
    # JSON round trip gives the same predictions
    monkeypatch.setattr(classifier, "MODELS_DIR", tmp_path)
    (tmp_path / "toy.json").write_text(model.to_json(), encoding="utf-8")
    load.cache_clear()
    loaded = load("toy")
    assert isinstance(loaded, LinearModel)
    assert loaded.predict("case settled")[0] == model.predict("case settled")[0]
    assert load("does-not-exist") is None
    load.cache_clear()


def test_training_is_deterministic() -> None:
    a = train("t", TOY, ["adjourned", "disposed"], min_count=1)
    b = train("t", TOY, ["adjourned", "disposed"], min_count=1)
    assert json.loads(a.to_json()) == json.loads(b.to_json())


@pytest.mark.parametrize(
    ("rules", "ml", "p", "value", "status"),
    [
        ("adjourned", "adjourned", 0.99, "adjourned", FieldStatus.ok),
        ("adjourned", "disposed", 0.60, "adjourned", FieldStatus.ok),  # model unsure: rules win
        ("adjourned", "disposed", 0.95, "adjourned", FieldStatus.ambiguous),  # ask the lawyer
        (None, "heard", 0.75, "heard", FieldStatus.inferred),  # fill the gap, highlighted
        (None, "heard", 0.40, None, FieldStatus.missing),  # too unsure: leave blank
    ],
)
def test_decide_outcome(
    rules: str | None, ml: str, p: float, value: str | None, status: FieldStatus
) -> None:
    d = decide_outcome(rules, ml, p)
    assert (d.value, d.status) == (value, status)


def test_decide_owner() -> None:
    assert decide_owner("client", "client", 0.9).status is FieldStatus.ok
    assert decide_owner("client", "opposite_party", 0.95).status is FieldStatus.ambiguous
    new = decide_owner(None, "lawyer", 0.9)
    assert (new.value, new.status) == ("lawyer", FieldStatus.inferred)
    assert decide_owner(None, NONE, 0.99).value is None
    assert decide_owner(None, "client", 0.5).value is None


class Fixed:
    """A stand-in model that always predicts one label."""

    def __init__(self, label: str, p: float) -> None:
        self.label, self.p = label, p

    def predict(self, text: str) -> tuple[str, float]:
        return self.label, self.p

    def proba(self, text: str) -> dict[str, float]:
        return {self.label: self.p}


def _with_models(monkeypatch: pytest.MonkeyPatch, outcome: object, owner: object) -> None:
    monkeypatch.setattr(combine, "_models", lambda: (outcome, owner))


def test_model_fills_outcome_rules_missed(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_models(monkeypatch, Fixed("adjourned", 0.9), None)
    text = "Ganesh versus Kala, the matter got pushed to the 14th."
    draft, unsure = apply_ml(extract_rules(text, today=date(2026, 12, 1), language=Language.en))
    assert draft.outcome.value is Outcome.adjourned
    assert draft.outcome.status is FieldStatus.inferred
    assert draft.outcome.evidence
    assert draft.outcome.evidence in text
    assert unsure  # inferred outcome: worth a second opinion if an LLM is available


def test_confident_disagreement_is_flagged(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_models(monkeypatch, Fixed("disposed", 0.97), None)
    d = extract_rules(
        "Matter adjourned to 14th January.", today=date(2026, 12, 1), language=Language.en
    )
    draft, unsure = apply_ml(d)
    assert draft.outcome.value is Outcome.adjourned  # rules value kept...
    assert draft.outcome.status is FieldStatus.ambiguous  # ...but the lawyer is asked
    assert unsure


def test_model_adds_task_rules_missed(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_models(monkeypatch, None, Fixed("client", 0.93))
    d = extract_rules(
        "Posted to 14th January 2027. Original deed from the client.",
        today=date(2026, 12, 1),
        language=Language.en,
    )
    draft, _ = apply_ml(d)
    added = [t for t in draft.tasks if t.owner.status is FieldStatus.inferred]
    assert added
    assert added[0].evidence == "Original deed from the client."


def test_no_model_files_is_a_no_op(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_models(monkeypatch, None, None)
    d = extract_rules(
        "Adjourned to 14th January 2027.", today=date(2026, 12, 1), language=Language.en
    )
    draft, unsure = apply_ml(d)
    assert draft == d
    assert not unsure


class CountingLlm:
    name, model = "fake", "fake"

    def __init__(self) -> None:
        self.calls = 0

    async def complete_json(
        self, *, system: str, user: str, schema: dict[str, object], **_: object
    ) -> str:
        self.calls += 1
        return "{}"


async def test_llm_skipped_when_rules_and_model_are_sure(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_models(monkeypatch, Fixed("adjourned", 0.99), None)
    llm = CountingLlm()
    req = ExtractRequest(transcript="Adjourned to 14th January 2027.", today=date(2026, 12, 1))
    draft = await extract(req, llm=llm, ai_consent=True)
    assert llm.calls == 0
    assert draft.extraction_source is ExtractionSource.rules


async def test_llm_called_when_unsure(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_models(monkeypatch, Fixed("heard", 0.3), None)
    llm = CountingLlm()
    req = ExtractRequest(transcript="Something happened in court today.", today=date(2026, 12, 1))
    await extract(req, llm=llm, ai_consent=True)
    assert llm.calls == 1


@pytest.mark.parametrize(
    "text",
    [
        "Advocates boycott today. Gopal versus Revathi adjourned to 6.1.2027.",
        "Ravi versus Kumar got adjourned. I did not note down the next date.",
        "Priya versus Dinesh, the injunction application. Adjourned to 14th January 2027.",
    ],
)
def test_model_never_turns_news_into_a_task(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    _with_models(monkeypatch, None, Fixed("client", 0.99))
    draft, _ = apply_ml(extract_rules(text, today=date(2026, 12, 1), language=Language.en))
    assert not [t for t in draft.tasks if t.owner.status is FieldStatus.inferred]


def test_could_be_task() -> None:
    assert combine.could_be_task("Original deed from the client.")
    assert combine.could_be_task("Client has to come today to sign")
    assert not combine.could_be_task("Advocates boycott today")
    assert not combine.could_be_task("I did not note down the next date")
    assert not combine.could_be_task("Priya vs. Dinesh, the injunction application")
