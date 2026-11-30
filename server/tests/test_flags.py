"""Every review warning names its field, so the web doesn't match wording."""

from datetime import date
from pathlib import Path

import pytest
import yaml

from lawtion.domain.flags import DraftField, flag_field
from lawtion.domain.schemas import HearingDraft, Language
from lawtion.extraction.rules import extract_rules

FIXTURES = sorted((Path(__file__).parents[2] / "fixtures" / "eval").glob("*.yaml"))


@pytest.mark.parametrize(
    ("text", "field"),
    [
        ("Next date 22 Jan 2027 guessed (no 'adjourned to'): check it.", DraftField.next_date),
        ("Two possible next dates (14 Jan, 15 Jan): pick one.", DraftField.next_date),
        ("Year not said for the next date: assumed 2027.", DraftField.next_date),
        ("AI suggested 09 Feb 2027 but it isn't in the transcript.", DraftField.next_date),
        ("Disposed, so no next hearing: the AI's date was left out.", DraftField.next_date),
        ("Rules and AI disagree on next purpose: pick one.", DraftField.next_purpose),
        ("Outcome read by the trained model: check it.", DraftField.outcome),
        ("Rules and the trained model disagree on the outcome: pick one.", DraftField.outcome),
        ("AI check unavailable right now: showing the rules result.", None),
    ],
)
def test_flag_field(text: str, field: DraftField | None) -> None:
    assert flag_field(text) == field


def test_draft_sends_warnings_with_fields() -> None:
    d = HearingDraft(
        transcript="x",
        hearing_date=date(2026, 11, 30),
        flags=["Year not said for the next date: assumed 2027.", "AI check unavailable."],
    )
    body = d.model_dump(mode="json")
    assert body["warnings"] == [
        {"field": "next_date", "text": "Year not said for the next date: assumed 2027."},
        {"field": None, "text": "AI check unavailable."},
    ]
    # Sent back in a correction request, the list is rebuilt from flags, not trusted.
    body["warnings"] = [{"field": "outcome", "text": "stale"}]
    again = HearingDraft.model_validate(body).model_dump(mode="json")
    assert again["warnings"] == d.model_dump(mode="json")["warnings"]


@pytest.mark.parametrize("path", FIXTURES, ids=[p.stem for p in FIXTURES])
def test_every_fixture_warning_is_placed(path: Path) -> None:
    case = yaml.safe_load(path.read_text(encoding="utf-8"))
    d = extract_rules(
        case["transcript"], today=case["today"], language=Language(case["input_language"])
    )
    for w in d.model_dump(mode="json")["warnings"]:
        assert w["field"] is not None, w["text"]
