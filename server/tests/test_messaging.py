"""Client messages: right facts, right language, never anything unconfirmed."""

import json
from datetime import date

import pytest
from pydantic import SecretStr

from lawtion.config import Settings
from lawtion.domain.schemas import (
    DraftTask,
    Extracted,
    FieldStatus,
    HearingDraft,
    Language,
    Outcome,
    TaskOwner,
)
from lawtion.messaging import (
    MessageFacts,
    draft_client_message,
    facts_from_draft,
    validate_message,
)
from lawtion.messaging.phrases import translate_task
from lawtion.providers.base import ProviderError
from lawtion.providers.factory import get_translator
from lawtion.providers.llm_translate import LlmTranslator
from lawtion.providers.registry import get_capabilities

FACTS = MessageFacts(
    client_name="Ramesh Kumar",
    case_title="Ramesh vs Suresh",
    outcome=Outcome.adjourned,
    next_date=date(2027, 1, 14),
    client_tasks=["Bring original rent receipts"],
)


async def test_tamil_message_with_gloss() -> None:
    msg = await draft_client_message(FACTS, Language.ta)
    assert "14 ஜனவரி 2027" in msg.body
    assert "வியாழன்" in msg.body  # weekday always shown
    assert "ஒத்திவைக்கப்பட்டது" in msg.body
    assert "அசல் வாடகை ரசீதுகள் கொண்டு வரவும்." in msg.body
    assert msg.source == "template"
    assert msg.flags == []
    assert msg.gloss_en
    assert "Thursday, 14 January 2027" in msg.gloss_en


async def test_hindi_message() -> None:
    msg = await draft_client_message(FACTS, Language.hi)
    assert "गुरुवार, 14 जनवरी 2027" in msg.body
    assert "मूल किराया रसीदें लेकर आएँ।" in msg.body
    assert msg.flags == []


async def test_english_has_no_gloss() -> None:
    msg = await draft_client_message(FACTS, Language.en)
    assert msg.gloss_en is None
    assert "Next hearing: Thursday, 14 January 2027." in msg.body


async def test_unknown_task_stays_english_and_is_flagged() -> None:
    facts = FACTS.model_copy(update={"client_tasks": ["Find the old municipal survey map"]})
    msg = await draft_client_message(facts, Language.ta)
    assert "Find the old municipal survey map." in msg.body
    assert any("kept in English" in f for f in msg.flags)


class FakeTranslator:
    name = "fake"

    async def translate(self, text: str, *, source: Language, target: Language) -> str:
        return f"[{target.value}] {text}"


class BrokenTranslator:
    name = "broken"

    async def translate(self, text: str, *, source: Language, target: Language) -> str:
        raise ProviderError("down")


async def test_translator_used_only_for_unknown_tasks() -> None:
    facts = FACTS.model_copy(
        update={"client_tasks": ["Bring original rent receipts", "Find the survey map"]}
    )
    msg = await draft_client_message(facts, Language.ta, translator=FakeTranslator())
    assert "[ta] Find the survey map" in msg.body
    assert "அசல் வாடகை ரசீதுகள்" in msg.body
    assert msg.source == "translated"


async def test_broken_translator_falls_back() -> None:
    facts = FACTS.model_copy(update={"client_tasks": ["Find the survey map"]})
    msg = await draft_client_message(facts, Language.ta, translator=BrokenTranslator())
    assert "Find the survey map." in msg.body
    assert msg.source == "template"


async def test_reserved_and_disposed_wording() -> None:
    reserved = FACTS.model_copy(update={"outcome": Outcome.order_reserved, "client_tasks": []})
    assert "order is expected on" in (await draft_client_message(reserved, Language.en)).body
    disposed = FACTS.model_copy(
        update={"outcome": Outcome.disposed, "next_date": None, "client_tasks": []}
    )
    body = (await draft_client_message(disposed, Language.ta)).body
    assert "முடித்து வைக்கப்பட்டது" in body
    assert "அடுத்த விசாரணை:" not in body


async def test_purpose_line_matches_web_preview() -> None:
    facts = FACTS.model_copy(update={"next_purpose": "Arguments"})
    ta = await draft_client_message(facts, Language.ta)
    assert "அடுத்த விசாரணை: வியாழன், 14 ஜனவரி 2027. நோக்கம்: வாதம்." in ta.body
    assert ta.gloss_en
    assert "Purpose: arguments." in ta.gloss_en
    hi = await draft_client_message(facts, Language.hi)
    assert "उद्देश्य: बहस।" in hi.body
    assert "• मूल किराया रसीदें लेकर आएँ।" in hi.body


async def test_unknown_purpose_stays_english_and_is_flagged() -> None:
    facts = FACTS.model_copy(update={"next_purpose": "Marking of exhibits"})
    msg = await draft_client_message(facts, Language.ta)
    assert "நோக்கம்: Marking of exhibits." in msg.body
    assert any("Purpose kept in English" in f for f in msg.flags)


async def test_case_number_year_is_not_a_wrong_date() -> None:
    facts = FACTS.model_copy(update={"case_number": "O.S. No. 412 of 2025"})
    msg = await draft_client_message(facts, Language.ta)
    assert "O.S. No. 412 of 2025" in msg.body
    assert msg.flags == []


def test_validator_catches_edited_date() -> None:
    body = "வணக்கம் Ramesh Kumar, அடுத்த விசாரணை: 15 ஜனவரி 2027."
    problems = validate_message(body, FACTS, Language.ta)
    assert any("missing or changed" in p for p in problems)


def test_validator_catches_extra_year() -> None:
    body = "Dear Ramesh, Next hearing: Thursday, 14 January 2027. Last time was 2025."
    assert any("another year" in p for p in validate_message(body, FACTS, Language.en))


@pytest.mark.parametrize(
    ("task", "ta"),
    [
        ("Bring the original sale deed", "அசல் கிரையப் பத்திரம் கொண்டு வரவும்."),
        ("Bring Aadhaar copy", "ஆதார் நகல் கொண்டு வரவும்."),
        (
            "Bring her salary slips and the bank passbook",
            "சம்பளச் சீட்டுகள் மற்றும் வங்கி பாஸ்புக் கொண்டு வரவும்.",
        ),
        ("Be present in person", "அடுத்த விசாரணையில் நேரில் ஆஜராகவும்."),
        ("Come in person with his ID proof", "அடையாளச் சான்று உடன் நேரில் ஆஜராகவும்."),
        ("Attend the counselling session", "ஆலோசனை அமர்வில் கலந்துகொள்ளவும்."),
    ],
)
def test_phrase_lexicon_tamil(task: str, ta: str) -> None:
    assert translate_task(task, Language.ta) == ta


def _confirmed_draft(outcome: Outcome | None) -> HearingDraft:
    ok = FieldStatus.ok
    return HearingDraft(
        transcript="(confirmed by the lawyer)",
        hearing_date=date(2026, 11, 28),
        outcome=Extracted(value=outcome, status=ok) if outcome else Extracted(),
        next_date=Extracted(value=date(2027, 1, 14), status=ok),
        tasks=[
            DraftTask(
                owner=Extracted(value=TaskOwner.client, status=ok),
                description="Bring the original rent receipts",
            ),
            DraftTask(
                owner=Extracted(value=TaskOwner.opposite_party, status=ok),
                description="File their reply",
            ),
        ],
    )


async def test_only_client_tasks_reach_the_client() -> None:
    facts = facts_from_draft(
        _confirmed_draft(Outcome.adjourned),
        client_name="Ramesh Kumar",
        case_title="Ramesh vs Suresh",
    )
    assert facts.client_tasks == ["Bring the original rent receipts"]  # not the OP's task
    msg = await draft_client_message(facts, Language.ta)
    assert "14 ஜனவரி 2027" in msg.body
    assert "reply" not in msg.body.lower()


def test_unconfirmed_outcome_is_refused() -> None:
    with pytest.raises(ValueError, match="Outcome"):
        facts_from_draft(_confirmed_draft(None))


# --- A hearing recorded on a later day names its own day, never "today" ---

LATE = FACTS.model_copy(update={"hearing_date": date(2026, 11, 27), "today": date(2026, 11, 30)})


async def test_later_recording_names_the_hearing_day() -> None:
    en = await draft_client_message(LATE, Language.en)
    assert "The hearing on Friday, 27 November 2026 was adjourned." in en.body
    assert "today" not in en.body.lower()
    assert en.flags == []  # the hearing's own year is not "another year"
    ta = await draft_client_message(LATE, Language.ta)
    assert "அன்று நடந்த விசாரணை ஒத்திவைக்கப்பட்டது." in ta.body
    assert "இன்று" not in ta.body
    assert ta.flags == []
    assert ta.gloss_en
    assert "The hearing on Friday, 27 November 2026" in ta.gloss_en
    hi = await draft_client_message(LATE, Language.hi)
    assert "की सुनवाई स्थगित हो गई।" in hi.body
    assert "आज" not in hi.body
    assert hi.flags == []


async def test_same_day_still_says_today() -> None:
    same = FACTS.model_copy(
        update={"hearing_date": date(2026, 11, 30), "today": date(2026, 11, 30)}
    )
    assert "Today's hearing was adjourned." in (await draft_client_message(same, Language.en)).body


@pytest.mark.parametrize("outcome", [Outcome.heard, Outcome.disposed])
async def test_later_recording_other_outcomes(outcome: Outcome) -> None:
    facts = LATE.model_copy(update={"outcome": outcome, "next_date": None})
    en = await draft_client_message(facts, Language.en)
    assert "on Friday, 27 November 2026" in en.body
    assert en.flags == []


# --- Groq / OpenAI / Gemini translation (LlmTranslator) --------------------------------


class AnswerLlm:
    """A chat model that answers every translation with `answer`."""

    name = "groq"
    model = "fake"

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.calls: list[str] = []

    async def complete_json(
        self, *, system: str, user: str, schema: dict[str, object], **_: object
    ) -> str:
        self.calls.append(system)
        return json.dumps({"translation": self.answer})


@pytest.mark.parametrize(
    ("language", "answer"),
    [(Language.ta, "பழைய நகராட்சி அளவை வரைபடத்தை கண்டுபிடிக்கவும்"),
     (Language.hi, "पुराना नगरपालिका सर्वे नक्शा ढूंढें")],
)  # fmt: skip
async def test_llm_translator_fills_unknown_tasks(language: Language, answer: str) -> None:
    llm = AnswerLlm(answer)
    facts = FACTS.model_copy(update={"client_tasks": ["Find the old municipal survey map"]})
    msg = await draft_client_message(facts, language, translator=LlmTranslator(llm))
    assert answer in msg.body
    assert msg.source == "translated"
    assert not any("kept in English" in f for f in msg.flags)
    assert ("Tamil" if language is Language.ta else "Hindi") in llm.calls[0]


@pytest.mark.parametrize(
    "answer",
    ["Find the old municipal survey map", "", "ஆவணம் 3 கொண்டு வாருங்கள்"],
    ids=["wrong script", "empty", "number changed"],
)
async def test_llm_translator_bad_answers_stay_english(answer: str) -> None:
    facts = FACTS.model_copy(update={"client_tasks": ["Bring document 2 and the survey map"]})
    msg = await draft_client_message(
        facts, Language.ta, translator=LlmTranslator(AnswerLlm(answer))
    )
    assert "Bring document 2 and the survey map." in msg.body
    assert any("kept in English" in f for f in msg.flags)


async def test_llm_translator_not_called_for_english_or_known_tasks() -> None:
    llm = AnswerLlm("unused")
    t = LlmTranslator(llm)
    await draft_client_message(FACTS, Language.en, translator=t)
    await draft_client_message(FACTS, Language.ta, translator=t)  # rent receipts: lexicon
    assert llm.calls == []


def test_groq_translator_from_settings() -> None:
    s = Settings(
        env="test", translator="groq", groq_api_key=SecretStr("k"),
        llm_provider="groq", llm_model="openai/gpt-oss-20b",
    )  # fmt: skip
    assert isinstance(get_translator(s), LlmTranslator)
    assert get_capabilities(s).translate.configured
    no_model = Settings(env="test", translator="groq", groq_api_key=SecretStr("k"), llm_model=None)
    assert get_translator(no_model) is None
    assert "model not set" in (get_capabilities(no_model).translate.detail or "")


async def test_fallback_translator_tries_the_next_one() -> None:
    from lawtion.providers.llm_translate import FallbackTranslator

    t = FallbackTranslator([BrokenTranslator(), LlmTranslator(AnswerLlm("வரைபடம் கொண்டு வாருங்கள்"))])
    facts = FACTS.model_copy(update={"client_tasks": ["Find the survey map"]})
    msg = await draft_client_message(facts, Language.ta, translator=t)
    assert "வரைபடம் கொண்டு வாருங்கள்" in msg.body


def test_sarvam_first_groq_as_backup_from_settings() -> None:
    from lawtion.providers.llm_translate import FallbackTranslator

    s = Settings(
        env="test", translator="sarvam", translate_fallback="groq",
        sarvam_api_key=SecretStr("s"), groq_api_key=SecretStr("g"),
        llm_provider="groq", llm_model="openai/gpt-oss-20b",
    )  # fmt: skip
    t = get_translator(s)
    assert isinstance(t, FallbackTranslator)
    assert t.name == "sarvam+groq"
