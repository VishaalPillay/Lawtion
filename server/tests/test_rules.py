"""Rule extractor: holdout phrasings (not in fixtures/eval) and the honesty invariants."""

from datetime import date
from pathlib import Path

import pytest
import yaml

from lawtion.domain.schemas import FieldStatus, HearingDraft, Language, Outcome, TaskOwner
from lawtion.extraction.rules import extract_rules

TUE = date(2026, 12, 1)  # a Tuesday
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "eval"


def run(text: str, today: date = TUE) -> HearingDraft:
    return extract_rules(text, today=today, language=Language.en)


def owners(d: HearingDraft) -> list[TaskOwner | None]:
    return [t.owner.value for t in d.tasks]


@pytest.mark.parametrize(
    ("text", "today", "want"),
    [
        ("Adjourned for 10 days.", TUE, date(2026, 12, 11)),
        ("Posted to next week Tuesday.", date(2026, 12, 2), date(2026, 12, 8)),
        ("Posted to Monday for hearing.", TUE, date(2026, 12, 7)),
        ("Next hearing on 4/1.", TUE, date(2027, 1, 4)),
        ("Agli date 15 January hai.", TUE, date(2027, 1, 15)),
        ("Next date Jan 5 kku pottirukaanga.", TUE, date(2027, 1, 5)),
        ("Judge will pass orders on 21st December.", TUE, date(2026, 12, 21)),
        (
            "I have to file the vakalat for the second respondent. Posted to 9th.",
            TUE,
            date(2026, 12, 9),
        ),
        (
            "Respondent was directed to pay costs within four weeks. Posted to 8th January.",
            TUE,
            date(2027, 1, 8),
        ),
        (
            "Client has to pay 5.5 thousand rent arrears. Adjourned to 10th Jan.",
            TUE,
            date(2027, 1, 10),
        ),
    ],
)
def test_next_date_holdout(text: str, today: date, want: date) -> None:
    assert run(text, today).next_date.value == want


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (
            "Matter was not adjourned, it was heard fully and reserved for judgment.",
            Outcome.order_reserved,
        ),
        (
            "Witness did not turn up, so the case is adjourned to 7th Jan for evidence.",
            Outcome.adjourned,
        ),
        ("Fine of 2.5 lakhs imposed. Disposed.", Outcome.disposed),
        ("Adjourned sine die.", Outcome.adjourned),
        ("Next hearing on 4/1.", Outcome.adjourned),
    ],
)
def test_outcome_holdout(text: str, want: Outcome) -> None:
    assert run(text).outcome.value == want


def test_no_date_is_never_invented() -> None:
    d = run("Adjourned sine die.")
    assert d.next_date.value is None
    assert d.next_date.status is FieldStatus.missing
    assert any("Next date not found" in f for f in d.flags)


def test_decimal_amount_is_not_a_date() -> None:
    assert run("Fine of 2.5 lakhs imposed. Disposed.").next_date.value is None


def test_disposed_with_posting_is_ambiguous() -> None:
    d = run("IA disposed, main suit posted to 5th January for trial.")
    assert d.outcome.status is FieldStatus.ambiguous
    assert d.next_date.value == date(2027, 1, 5)
    assert d.next_purpose.value == "Trial"


def test_sunday_is_flagged() -> None:
    d = run("Adjourned to 3rd January.")  # 3 Jan 2027 is a Sunday
    assert d.next_date.status is FieldStatus.ambiguous
    assert any("Sunday" in f for f in d.flags)


def test_year_inferred_vs_spoken() -> None:
    assert run("Adjourned to 14th January.").next_date.status is FieldStatus.inferred
    assert run("Adjourned to 14th January 2027.").next_date.status is FieldStatus.ok


def test_negated_task_is_dropped() -> None:
    assert run("My client need not come next time. Adjourned to 15th January.").tasks == []


def test_imperative_note_and_implied_client_task() -> None:
    d = run("Ask the client to bring the original title deed. Posted to 20th January.")
    assert owners(d) == [TaskOwner.lawyer, TaskOwner.client]
    client = d.tasks[1]
    assert client.owner.status is FieldStatus.inferred
    assert client.description == "Bring the original title deed"


def test_purpose_inferred_from_opposite_party_task() -> None:
    d = run("The defendant should file written statement. Adjourned to 12th January.")
    assert owners(d) == [TaskOwner.opposite_party]
    assert d.next_purpose.value == "Written statement by opposite party"
    assert d.next_purpose.status is FieldStatus.inferred


def test_passive_direction_becomes_direction_and_task() -> None:
    d = run("Respondent was directed to pay costs within four weeks. Posted to 8th January.")
    assert [x.value for x in d.directions] == [
        "Respondent was directed to pay costs within four weeks"
    ]
    assert owners(d) == [TaskOwner.opposite_party]


def test_judge_is_not_a_task_owner() -> None:
    assert run("Judge will pass orders on 21st December.").tasks == []


def _norm(s: str) -> str:
    return " ".join(s.split()).lower()


@pytest.mark.parametrize("path", sorted(FIXTURES.glob("*.yaml")), ids=lambda p: p.stem)
def test_every_value_has_evidence_from_the_transcript(path: Path) -> None:
    """Guardrail: nothing on the confirm card may be untraceable to what was said."""
    case = yaml.safe_load(path.read_text(encoding="utf-8"))
    d = extract_rules(
        case["transcript"],
        today=date.fromisoformat(str(case["today"])),
        language=Language(case.get("input_language", "en")),
    )
    transcript = _norm(d.transcript)
    fields = [d.outcome, d.next_date, d.next_purpose, *d.directions, *(t.owner for t in d.tasks)]
    for f in fields:
        if f.status is FieldStatus.missing:
            assert f.value is None
            continue
        assert f.evidence, f"{path.stem}: value {f.value!r} has no evidence"
        assert _norm(f.evidence) in transcript, f"{path.stem}: evidence {f.evidence!r} not said"


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Matter got pushed to 12th January because they wanted time.", date(2027, 1, 12)),
        ("Bench didn't sit, the suit is shifted to next Friday.", date(2026, 12, 4)),
        ("PW3 examined today, cross pending, next date 6th.", date(2026, 12, 6)),
        ("Bail fully argued, orders tomorrow.", date(2026, 12, 2)),
        ("Malar vs Gopi case la vaaitha January 15 pottaanga.", date(2027, 1, 15)),
    ],
)
def test_everyday_posting_phrases(text: str, want: date) -> None:
    got = extract_rules(text, today=date(2026, 12, 1), language=Language.en).next_date
    assert got.value == want


def test_lone_future_date_is_offered_amber_not_sure() -> None:
    text = "Ramesh versus Suresh. The bench gave a short date, the twelfth of January."
    got = extract_rules(text, today=date(2026, 12, 1), language=Language.en).next_date
    assert got.value == date(2027, 1, 12)
    assert got.status is FieldStatus.inferred


def test_two_unmarked_dates_stay_blank() -> None:
    text = "Client meets me on 3rd January. The bench gave a short date, the twelfth of January."
    got = extract_rules(text, today=date(2026, 12, 1), language=Language.en).next_date
    assert got.value is None


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("PW3 was examined today, cross is still pending, next date 6th.", Outcome.heard),
        ("PW2 was cross-examined today, matter posted to 10th December.", Outcome.heard),
        ("Evidence of DW1 recorded today, next date 15th January.", Outcome.heard),
        ("PW1 was not examined as he was absent, adjourned to 10th December.", Outcome.adjourned),
        ("Witness did not turn up, matter adjourned to 10th December.", Outcome.adjourned),
        ("Matter not adjourned, heard in full today.", Outcome.heard),
    ],
)
def test_witness_examined_is_heard_and_negation_stays_in_its_clause(
    text: str, want: Outcome
) -> None:
    assert extract_rules(text, today=date(2026, 12, 1), language=Language.en).outcome.value == want


def test_part_heard_evidence_keeps_the_side() -> None:
    text = "Plaintiff side evidence part heard. Next date is 12th Feb."
    got = extract_rules(text, today=date(2026, 12, 1), language=Language.en).next_purpose
    assert got.value == "Plaintiff evidence"


def test_diary_shorthand_owner_to_verb() -> None:
    d = run(
        "Adjourned to 22nd January. Opposite party to file their counter. "
        "Client to bring the rent receipts."
    )
    assert [(t.owner.value, t.description) for t in d.tasks] == [
        (TaskOwner.opposite_party, "File their counter"),
        (TaskOwner.client, "Bring the rent receipts"),
    ]
    assert not run("Matter posted to 14th January.").tasks


def test_judge_on_leave_went_over_is_adjourned() -> None:
    d = extract_rules(
        "Ramesh Suresh matter, judge was on leave so it went over, come back on the "
        "twenty second of January.",
        today=date(2026, 11, 30),
        language=Language.en,
    )
    assert d.outcome.value is Outcome.adjourned
    assert d.next_date.value == date(2027, 1, 22)


# --- Real voice notes, as Groq Whisper wrote them (recorded for the demo, fictional cases) --


def test_vs_with_a_full_stop_is_not_a_sentence_end() -> None:
    d = run(
        "Anita Sharma vs. Bright Builders. Arguments over orders reserved, "
        "I need to file written submission."
    )
    assert d.outcome.value is Outcome.order_reserved
    assert [(t.owner.value, t.description) for t in d.tasks] == [
        (TaskOwner.lawyer, "File written submission")
    ]


def test_heard_in_a_part_is_heard() -> None:
    d = run("Lakshmi Karthik Matter. Heard in a part today. The next date is 8th December.")
    assert d.outcome.value is Outcome.heard
    assert d.next_date.value == date(2026, 12, 8)


def test_tanglish_bring_as_whisper_spells_it() -> None:
    d = run(
        "Ramesh Suresh Case Law Next Day January 18th, Kudunth Thanga, "
        "Client Rent Receipts, Kudunthu Varunam,"
    )
    assert [(t.owner.value, t.description) for t in d.tasks] == [
        (TaskOwner.client, "Bring rent receipts")
    ]


def test_hindi_client_task_in_devanagari() -> None:
    d = extract_rules(
        "राजेश का केस अगली तारीख बीस जनवरी। क्लाइंट को रसीदें लाने हैं।",
        today=date(2026, 12, 11),
        language=Language.hi,
    )
    assert [(t.owner.value, t.description) for t in d.tasks] == [(TaskOwner.client, "Bring रसीदें")]


def test_hinglish_plural_client_task() -> None:
    d = extract_rules(
        "Client ko rent receipts laane hain.", today=date(2026, 12, 11), language=Language.en
    )
    assert [(t.owner.value, t.description) for t in d.tasks] == [
        (TaskOwner.client, "Bring rent receipts")
    ]


def test_hinglish_task_with_no_subject_is_the_lawyers() -> None:
    d = extract_rules(
        "Sunil wale case mein hearing ho gayi, next date 5 March, vakalat file karna hai.",
        today=date(2026, 12, 11),
        language=Language.en,
    )
    assert [(t.owner.value, t.description) for t in d.tasks] == [(TaskOwner.lawyer, "File vakalat")]


def test_hinglish_file_task_for_someone_else_is_not_the_lawyers() -> None:
    d = extract_rules(
        "Opposite party se reply file karna hai.", today=date(2026, 12, 11), language=Language.en
    )
    assert all(t.owner.value is not TaskOwner.lawyer for t in d.tasks)
