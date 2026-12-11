"""The eval harness: the example files are well formed, the scoring is honest, and `--ai`
shows what the LLM adds. No scores are gated here. Fake LLMs only."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
import structlog

from lawtion.domain.schemas import (
    Extracted,
    FieldStatus,
    InputLanguage,
    Intent,
    PaymentDraft,
    UnderstandResult,
)
from lawtion.eval import cli, understanding
from lawtion.eval.lines import PaymentLine, SetName, load
from lawtion.providers.base import ProviderError

FIXTURES = Path(__file__).parents[2] / "fixtures" / "eval"


@pytest.fixture(autouse=True)
def _restore_logging() -> Iterator[None]:
    """`main()` quietens the logs for its report: put them back for the other tests."""
    before = structlog.get_config()
    yield
    structlog.configure(**before)


def payment_line(**expected: object) -> PaymentLine:
    raw = {"id": "x", "lang": "en", "text": "Murugan paid 2,000", "expected": expected}
    return PaymentLine.model_validate_json(json.dumps(raw))


def paid(**fields: Extracted[object]) -> UnderstandResult:
    draft = PaymentDraft.model_validate({"transcript": "t", **fields})
    return UnderstandResult(intent=Intent.payment, confidence=0.9, payment=draft)


def said(value: object) -> Extracted[object]:
    return Extracted(value=value, status=FieldStatus.ok)


def outcomes(line: PaymentLine, result: UnderstandResult) -> dict[str, bool]:
    return {c.metric: c.ok for c in understanding.score(line, result)}


@pytest.mark.parametrize("name", list(SetName))
def test_each_set_has_example_lines_in_all_five_languages(name: SetName) -> None:
    lines = load(FIXTURES / name.value, name)
    assert len(lines) >= 10
    assert {line.lang for line in lines} == set(InputLanguage)


def test_a_misspelt_key_is_an_error_not_a_skipped_check(tmp_path: Path) -> None:
    (tmp_path / "a.jsonl").write_text(
        '{"id": "x", "lang": "en", "text": "t", "expected": {"ammount": 5}}', encoding="utf-8"
    )
    with pytest.raises(SystemExit, match=r"a\.jsonl:1"):
        load(tmp_path, SetName.payment)


def test_an_id_used_twice_is_an_error(tmp_path: Path) -> None:
    line = '{"id": "x", "lang": "en", "text": "t", "intent": "payment"}'
    (tmp_path / "a.jsonl").write_text(f"{line}\n# a comment\n\n{line}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="used twice"):
        load(tmp_path, SetName.intent)


def test_rupees_are_compared_with_the_drafts_paise() -> None:
    line = payment_line(amount=2000)
    assert outcomes(line, paid(amount_paise=said(200_000)))["amount"]
    assert not outcomes(line, paid(amount_paise=said(2000)))["amount"]


def test_a_value_the_line_never_said_counts_as_invented() -> None:
    line = payment_line(client_name="Murugan")
    result = outcomes(line, paid(client_name=said("Murugan"), amount_paise=said(500_000)))
    assert result["client_name"]
    assert not result["nothing invented"]


def test_today_is_the_default_day_not_an_invention() -> None:
    line = payment_line(client_name="Murugan")
    assert outcomes(line, paid(occurred_on=said(line.today)))["nothing invented"]
    assert not outcomes(line, paid(occurred_on=said(date(2026, 1, 1))))["nothing invented"]


def test_the_wrong_card_misses_every_expected_field() -> None:
    line = payment_line(amount=2000)
    result = outcomes(line, UnderstandResult(intent=Intent.question, confidence=0.9))
    assert (result["right card"], result["amount"]) == (False, False)


@pytest.mark.parametrize(
    ("want", "got"),
    [("Selvi", "Selvi's"), ("லட்சுமி", "லட்சுமி,"), ("सुनीता वर्मा", "सुनीता  वर्मा।")],
)
def test_names_compare_in_any_script(want: str, got: str) -> None:
    assert understanding.words(want) == understanding.words(got)


def test_vowel_signs_are_not_dropped_when_comparing() -> None:
    assert understanding.words("மீனா") != understanding.words("மன")


class PaymentReader:
    """A fake AI that reads the one thing every payment line here says."""

    name, model = "fake", "fake-1"

    async def complete_json(self, *, user: str, **_: object) -> str:
        spans: dict[str, object] = {
            "client_name_span": "Murugan" if "Murugan" in user else None,
            "candidate_index": None,
            "amount_span": "2,000" if "2,000" in user else None,
            "method": None,
            "method_evidence": None,
            "date_span": None,
            "note_span": None,
        }
        return json.dumps(spans)


async def test_ai_run_shows_what_it_fixed() -> None:
    # The rules read the amount and the method here, but not the name: the AI adds it.
    lines = [
        line.model_copy(update={"text": "2,000 came by UPI, it was Murugan"})
        for line in load(FIXTURES / "payment", SetName.payment)
        if line.id == "en-upi"
    ]
    llm = understanding.CountingLlm(PaymentReader())
    rules = await understanding.run(lines, llm=None)
    ai = await understanding.run(lines, llm=llm)
    text = understanding.report("payment", len(lines), rules, ai)
    assert "rules + LLM" in text
    assert "Fixed by the AI: en-upi (client_name)" in text
    assert "Broken by the AI: nothing" in text
    assert llm.summary() == "AI calls: 1, failed: 0"


@pytest.mark.parametrize("name", list(SetName))
def test_each_set_reports_without_a_key(name: SetName, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["--set", name.value])
    out = capsys.readouterr().out
    assert f"LAWTION {name.value} eval" in out
    assert all(f"    {language.value} " in out for language in InputLanguage)


def test_the_hearing_set_is_still_the_default_and_split_by_language(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["--min", "100"])
    out = capsys.readouterr().out
    assert "LAWTION extraction eval (rules + classifiers)" in out
    assert "by input language" in out
    assert "    ta_en " in out
    assert "    hi_en " in out


class DeadLlm:
    name, model = "dead", "dead-1"

    async def complete_json(self, **_: object) -> str:
        raise ProviderError("dead chat call failed: HTTPStatusError")


def test_ai_flag_compares_and_says_when_the_ai_failed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "get_llm", lambda _s: DeadLlm())
    monkeypatch.setattr(cli, "get_live_llm", lambda _s: DeadLlm())
    cli.main(["--ai-always"])
    cli.main(["--set", "payment", "--ai"])
    out = capsys.readouterr().out
    assert out.count("rules + LLM") >= 2
    assert out.count("x dead chat call failed: HTTPStatusError") == 2
    assert "got no answer from the AI" in out


def test_ai_flag_without_a_key_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "get_live_llm", lambda _s: None)
    with pytest.raises(SystemExit, match="no LLM configured"):
        cli.main(["--set", "intent", "--ai"])


def test_gates_are_only_for_the_hearing_set() -> None:
    with pytest.raises(SystemExit):
        cli.main(["--set", "intent", "--min", "90"])
