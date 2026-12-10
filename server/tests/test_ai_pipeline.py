"""Corrections, grounding, merge, LLM extraction and provider clients, all offline (fakes)."""

import json
from datetime import date

import httpx
import pytest
from pydantic import SecretStr

from lawtion.config import Settings
from lawtion.corrections import apply_correction
from lawtion.domain.schemas import (
    ExtractionSource,
    ExtractRequest,
    FieldStatus,
    Language,
    Outcome,
    TaskOwner,
)
from lawtion.extraction.pipeline import extract
from lawtion.extraction.rules import extract_rules
from lawtion.providers.base import ProviderError
from lawtion.providers.factory import get_llm, get_stt, get_translator, llm_extra
from lawtion.providers.openai_compat import OpenAICompatLlm
from lawtion.providers.registry import get_capabilities
from lawtion.providers.sarvam import SarvamStt, SarvamTranslator, audio_frame

TODAY = date(2026, 11, 28)
TEXT = (
    "Ramesh versus Suresh, rental dispute. Matter adjourned to 14th January. "
    "Opposite party has to file their reply."
)


def base_draft():
    return extract_rules(TEXT, today=TODAY, language=Language.en)


# --- Corrections -----------------------------------------------------------------------


def test_correct_date() -> None:
    r = apply_correction(base_draft(), "change the date to 15th January", today=TODAY)
    assert r.changed == ["next_date"]
    assert r.draft.next_date.value == date(2027, 1, 15)
    assert r.draft.next_date.evidence == "change the date to 15th January"


def test_correct_date_not_x_but_y() -> None:
    r = apply_correction(base_draft(), "not the 14th, make it 16th January", today=TODAY)
    assert r.draft.next_date.value == date(2027, 1, 16)


def test_correct_outcome() -> None:
    r = apply_correction(base_draft(), "change the outcome to heard", today=TODAY)
    assert r.changed == ["outcome"]
    assert r.draft.outcome.value is Outcome.heard


def test_correct_purpose() -> None:
    r = apply_correction(base_draft(), "purpose is evidence of PW2", today=TODAY)
    assert r.draft.next_purpose.value == "Evidence of PW2"


def test_add_and_remove_task() -> None:
    added = apply_correction(
        base_draft(), "add task for client: bring the rent receipts", today=TODAY
    )
    assert added.changed == ["tasks"]
    assert added.draft.tasks[-1].owner.value is TaskOwner.client
    assert added.draft.tasks[-1].description == "Bring the rent receipts"
    removed = apply_correction(added.draft, "remove the rent receipts task", today=TODAY)
    assert all("receipts" not in t.description for t in removed.draft.tasks)


def test_spoken_task_sentence_is_added() -> None:
    r = apply_correction(base_draft(), "I need to file the memo of appearance", today=TODAY)
    assert r.draft.tasks[-1].owner.value is TaskOwner.lawyer


TWO_TASKS = TEXT + " Client has to bring the original sale deed."


def owners(r):
    return [t.owner.value for t in r.draft.tasks]


def test_change_owner_of_the_only_task() -> None:
    r = apply_correction(base_draft(), "change owner to client", today=TODAY)
    assert r.understood
    assert r.changed == ["tasks"]
    assert owners(r) == [TaskOwner.client]
    assert r.draft.tasks[0].owner.status is FieldStatus.ok
    assert r.draft.tasks[0].owner.evidence == "change owner to client"


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("change the owner of task 2 to me", [TaskOwner.opposite_party, TaskOwner.lawyer]),
        ("the sale deed task is mine", [TaskOwner.opposite_party, TaskOwner.lawyer]),
        ("the reply is the client's job", [TaskOwner.client, TaskOwner.client]),
        ("assign the first task to the client", [TaskOwner.client, TaskOwner.client]),
        ("make the last one for the other side", [TaskOwner.opposite_party] * 2),
        ("reassign the reply to me", [TaskOwner.lawyer, TaskOwner.client]),
    ],
)
def test_change_owner_picks_the_task(said: str, want: list[TaskOwner]) -> None:
    d = extract_rules(TWO_TASKS, today=TODAY, language=Language.en)
    assert [t.owner.value for t in d.tasks] == [TaskOwner.opposite_party, TaskOwner.client]
    r = apply_correction(d, said, today=TODAY)
    assert r.understood, said
    assert owners(r) == want


@pytest.mark.parametrize(
    "said",
    [
        "hmm the counter is actually for the junior to chase, not them",
        "the counter is for me to chase",
        "change owner of the counter task to me",
    ],
)
def test_change_owner_spoken_loosely(said: str) -> None:
    d = extract_rules(
        "Matter adjourned to 14th January. I will draft the written arguments. "
        "Opposite party has to file their counter.",
        today=TODAY,
        language=Language.en,
    )
    r = apply_correction(d, said, today=TODAY)
    assert r.understood, said
    assert [t.owner.value for t in r.draft.tasks] == [TaskOwner.lawyer, TaskOwner.lawyer]


def test_change_owner_asks_which_task_when_unclear() -> None:
    d = extract_rules(TWO_TASKS, today=TODAY, language=Language.en)
    r = apply_correction(d, "change owner to client", today=TODAY)
    assert not r.understood
    assert r.message
    assert "Which task" in r.message
    assert r.draft == d


def test_owner_words_do_not_hijack_other_corrections() -> None:
    assert apply_correction(base_draft(), "change it to 15th January", today=TODAY).changed == [
        "next_date"
    ]
    assert apply_correction(base_draft(), "change the outcome to heard", today=TODAY).changed == [
        "outcome"
    ]
    added = apply_correction(base_draft(), "add task for client: bring the deed", today=TODAY)
    assert owners(added)[-1] is TaskOwner.client


def test_not_understood_keeps_draft() -> None:
    d = base_draft()
    r = apply_correction(d, "hmm okay", today=TODAY)
    assert not r.understood
    assert r.draft == d


# --- LLM extraction, grounding, merge --------------------------------------------------


class FakeLlm:
    name = "fake"
    model = "fake-1"

    def __init__(self, payload: dict[str, object] | str) -> None:
        self.payload = payload
        self.calls = 0

    async def complete_json(
        self, *, system: str, user: str, schema: dict[str, object], **_: object
    ) -> str:
        self.calls += 1
        if isinstance(self.payload, str):
            return self.payload
        return json.dumps(self.payload)


GOOD = {
    "outcome": "adjourned",
    "outcome_evidence": "Matter adjourned",
    "next_date": "2027-01-14",
    "next_date_evidence": "14th January",
    "year_spoken": False,
    "next_purpose": "Reply",
    "next_purpose_evidence": "file their reply",
    "tasks": [
        {
            "owner": "opposite_party",
            "description": "File reply",
            "evidence": "Opposite party has to file their reply",
        }
    ],
}


async def test_no_consent_means_no_ai_call() -> None:
    llm = FakeLlm(GOOD)
    draft = await extract(ExtractRequest(transcript=TEXT, today=TODAY), llm=llm, ai_consent=False)
    assert llm.calls == 0
    assert draft.extraction_source is ExtractionSource.rules


async def test_agreeing_llm_merges_cleanly() -> None:
    draft = await extract(
        ExtractRequest(transcript=TEXT, today=TODAY),
        llm=FakeLlm(GOOD),
        ai_consent=True,
        llm_policy="always",
    )
    assert draft.extraction_source is ExtractionSource.merged
    assert draft.next_date.value == date(2027, 1, 14)
    assert draft.outcome.status is FieldStatus.ok
    assert len([t for t in draft.tasks if t.owner.value is TaskOwner.opposite_party]) == 1


async def test_invented_date_is_flagged_not_trusted() -> None:
    bad = {**GOOD, "next_date": "2027-01-15", "next_date_evidence": "15th January"}
    draft = await extract(
        ExtractRequest(transcript=TEXT, today=TODAY),
        llm=FakeLlm(bad),
        ai_consent=True,
        llm_policy="always",
    )
    assert draft.next_date.value == date(2027, 1, 14)  # the rules value stays
    assert draft.next_date.status is FieldStatus.ambiguous
    assert any("isn't in the transcript" in f or "disagree" in f for f in draft.flags)


async def test_ai_fills_a_gap_the_rules_missed() -> None:
    # Two dates and no posting words: the rules can't tell which is the next date.
    text = (
        "Ramesh versus Suresh. Client meets me on 3rd January. "
        "The bench gave a short date, the twelfth of January."
    )
    payload = {
        "next_date": "2027-01-12",
        "next_date_evidence": "the twelfth of January",
        "year_spoken": False,
    }
    draft = await extract(
        ExtractRequest(transcript=text, today=TODAY),
        llm=FakeLlm(payload),
        ai_consent=True,
        llm_policy="always",
    )
    assert draft.next_date.value == date(2027, 1, 12)
    assert "AI only" in (draft.next_date.note or "")


async def test_garbage_json_falls_back_to_rules() -> None:
    draft = await extract(
        ExtractRequest(transcript=TEXT, today=TODAY),
        llm=FakeLlm("not json"),
        ai_consent=True,
        llm_policy="always",
    )
    assert draft.extraction_source is ExtractionSource.rules
    assert any("AI check unavailable" in f for f in draft.flags)


# --- Provider clients (httpx MockTransport, no network) ---------------------------------


async def test_openai_compat_client_sends_schema() -> None:
    seen: dict[str, object] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        seen["auth"] = req.headers["authorization"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    llm = OpenAICompatLlm(
        name="sarvam", api_key="k", model="m", transport=httpx.MockTransport(handler)
    )
    assert await llm.complete_json(system="s", user="u", schema={"type": "object"}) == "{}"
    assert seen["url"] == "https://api.sarvam.ai/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["response_format"]["type"] == "json_schema"


async def test_openai_compat_http_error_is_provider_error() -> None:
    llm = OpenAICompatLlm(
        name="openai",
        api_key="k",
        model="m",
        transport=httpx.MockTransport(lambda r: httpx.Response(500)),
    )
    with pytest.raises(ProviderError):
        await llm.complete_json(system="s", user="u", schema={})


def _flaky(statuses: list[httpx.Response]) -> tuple[httpx.MockTransport, list[int]]:
    calls: list[int] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(1)
        return statuses[min(len(calls), len(statuses)) - 1]

    return httpx.MockTransport(handler), calls


async def test_openai_compat_retries_a_short_rate_limit_once() -> None:
    ok = httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
    busy = httpx.Response(429, headers={"retry-after": "0"})
    transport, calls = _flaky([busy, ok])
    llm = OpenAICompatLlm(name="groq", api_key="k", model="m", transport=transport)
    assert await llm.complete_json(system="s", user="u", schema={}) == "{}"
    assert len(calls) == 2


async def test_openai_compat_does_not_wait_on_a_long_rate_limit() -> None:
    transport, calls = _flaky([httpx.Response(429, headers={"retry-after": "340"})])
    llm = OpenAICompatLlm(name="groq", api_key="k", model="m", transport=transport)
    with pytest.raises(ProviderError):
        await llm.complete_json(system="s", user="u", schema={})
    assert len(calls) == 1  # a daily limit: fail now, the rules result stands


async def test_openai_compat_retries_only_once() -> None:
    transport, calls = _flaky([httpx.Response(429, headers={"retry-after": "0"})])
    llm = OpenAICompatLlm(name="groq", api_key="k", model="m", transport=transport)
    with pytest.raises(ProviderError):
        await llm.complete_json(system="s", user="u", schema={})
    assert len(calls) == 2


def test_groq_from_settings_with_low_reasoning_for_gpt_oss() -> None:
    s = Settings(llm_provider="groq", llm_model="openai/gpt-oss-20b", groq_api_key=SecretStr("k"))
    llm = get_llm(s)
    assert isinstance(llm, OpenAICompatLlm)
    assert llm.name == "groq"
    assert llm_extra("openai/gpt-oss-20b") == {"reasoning_effort": "low"}
    assert llm_extra("gpt-4o-mini") == {}


async def test_sarvam_translate() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        assert req.headers["api-subscription-key"] == "k"
        assert body["target_language_code"] == "ta-IN"
        assert "model" not in body  # Sarvam's default unless env sets one
        return httpx.Response(200, json={"translated_text": " வணக்கம் "})

    t = SarvamTranslator("k", transport=httpx.MockTransport(handler))
    assert await t.translate("Hello", source=Language.en, target=Language.ta) == "வணக்கம்"


async def test_sarvam_stt() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert b"ta-IN" in req.content
        return httpx.Response(200, json={"request_id": "x", "transcript": "ஜனவரி 8"})

    stt = SarvamStt("k", transport=httpx.MockTransport(handler))
    assert await stt.transcribe(b"RIFF", language=Language.ta, mime="audio/wav") == "ஜனவரி 8"


def test_realtime_audio_frame() -> None:
    frame = json.loads(audio_frame(b"\x00\x01"))
    assert frame == {"event": "audio_input", "audio": "AAE="}


# --- Factory and capabilities ----------------------------------------------------------


def test_zero_keys_gives_no_providers() -> None:
    s = Settings(env="test", sarvam_api_key=None, openai_api_key=None, gemini_api_key=None)
    assert get_llm(s) is None
    assert get_stt(s) is None
    assert get_translator(s) is None


def test_llm_needs_a_model_id() -> None:
    key = SecretStr("k")
    s = Settings(env="test", openai_api_key=key, llm_provider="openai", llm_model=None)
    assert get_llm(s) is None
    assert "model not set" in (get_capabilities(s).llm.detail or "")
    s2 = Settings(env="test", openai_api_key=key, llm_provider="openai", llm_model="some-model")
    llm = get_llm(s2)
    assert llm is not None
    assert llm.model == "some-model"


# --- End to end: spoken update -> rules -> confirmed facts -> Tamil message -------------


async def test_transcript_to_tamil_message() -> None:
    from lawtion.messaging import draft_client_message, facts_from_draft

    draft = extract_rules(
        "Ramesh versus Suresh. Adjourned to 14th January. Client should bring the original "
        "rent receipts. Opposite party has to file their reply.",
        today=TODAY,
        language=Language.en,
    )
    facts = facts_from_draft(draft, client_name="Ramesh Kumar", case_title="Ramesh vs Suresh")
    assert facts.client_tasks == ["Bring the original rent receipts"]
    msg = await draft_client_message(facts, Language.ta)
    assert "14 ஜனவரி 2027" in msg.body
    assert "அசல் வாடகை ரசீதுகள் கொண்டு வரவும்." in msg.body
    assert "reply" not in msg.body.lower()


# --- Corrections: LLM fallback -------------------------------------------------------


async def test_ai_correction_used_only_when_rules_fail() -> None:
    from lawtion.corrections import correct

    llm = FakeLlm({"field": "next_date", "next_date": "2027-01-21"})
    understood = await correct(
        base_draft(), "change the date to 15th January", today=TODAY, llm=llm, ai_consent=True
    )
    assert llm.calls == 0  # the rule grammar handled it
    assert understood.draft.next_date.value == date(2027, 1, 15)

    r = await correct(
        base_draft(), "shift it to the 21st of jan", today=TODAY, llm=llm, ai_consent=True
    )
    assert llm.calls == 1
    assert r.changed == ["next_date"]
    assert r.draft.next_date.value == date(2027, 1, 21)


async def test_ai_correction_cannot_invent_a_date() -> None:
    from lawtion.corrections import correct

    llm = FakeLlm({"field": "next_date", "next_date": "2027-02-09"})  # not what was said
    r = await correct(
        base_draft(), "shift it to the 21st of jan", today=TODAY, llm=llm, ai_consent=True
    )
    assert not r.understood
    assert r.draft.next_date.value == date(2027, 1, 14)  # unchanged


async def test_ai_correction_needs_consent() -> None:
    from lawtion.corrections import correct

    llm = FakeLlm({"field": "outcome", "outcome": "heard"})
    r = await correct(
        base_draft(), "hmm make that the other one", today=TODAY, llm=llm, ai_consent=False
    )
    assert llm.calls == 0
    assert not r.understood


async def test_ai_correction_can_change_an_owner() -> None:
    from lawtion.corrections import correct

    llm = FakeLlm({"field": "set_owner", "task_index": 1, "owner": "client"})
    r = await correct(
        base_draft(), "hmm let my fellow handle that bit", today=TODAY, llm=llm, ai_consent=True
    )
    assert r.changed == ["tasks"]
    assert r.draft.tasks[0].owner.value is TaskOwner.client
    assert r.draft.tasks[0].owner.status is FieldStatus.inferred  # amber: the AI read it


async def test_ai_correction_removes_a_task_only_when_asked() -> None:
    from lawtion.corrections import correct

    llm = FakeLlm({"field": "remove_task", "task_index": 1})
    kept = await correct(
        base_draft(), "hmm that bit is for the junior", today=TODAY, llm=llm, ai_consent=True
    )
    assert len(kept.draft.tasks) == 1
    gone = await correct(
        base_draft(), "scratch the reply bit, not needed", today=TODAY, llm=llm, ai_consent=True
    )
    assert gone.draft.tasks == []


# --- Text-to-speech -----------------------------------------------------------------------


async def test_sarvam_tts_decodes_audio_and_chunks_long_text() -> None:
    import base64

    from lawtion.providers.sarvam import SarvamTts, split_for_tts

    sent: list[dict[str, object]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        sent.append(body)
        assert req.headers["api-subscription-key"] == "k"
        return httpx.Response(200, json={"audios": [base64.b64encode(b"RIFF....").decode()]})

    tts = SarvamTts("k", transport=httpx.MockTransport(handler))
    clips = await tts.synthesize("நாளை இரண்டு வழக்குகள் உள்ளன.", language=Language.ta)
    assert clips == [b"RIFF...."]
    assert sent[0]["language_code"] == "ta-IN"
    assert "model" not in sent[0]  # Sarvam's default unless configured

    long = " ".join(f"Hearing number {i} is in hall four." for i in range(200))
    chunks = split_for_tts(long)
    assert len(chunks) > 1
    assert all(len(c) <= 2500 for c in chunks)
    assert all(c.endswith(".") for c in chunks)  # cut at sentence ends
    assert " ".join(chunks) == long


async def test_sarvam_tts_error_is_provider_error() -> None:
    from lawtion.providers.sarvam import SarvamTts

    tts = SarvamTts("k", transport=httpx.MockTransport(lambda r: httpx.Response(429)))
    with pytest.raises(ProviderError):
        await tts.synthesize("hello", language=Language.en)


async def test_ai_date_is_dropped_for_a_disposed_case() -> None:
    text = (
        "Bail granted to my client in the Vignesh case, petition disposed. "
        "He must report to the police station every Monday."
    )
    payload = {
        "outcome": "disposed",
        "outcome_evidence": "petition disposed",
        "next_date": "2026-11-30",
        "next_date_evidence": "every Monday",
        "year_spoken": False,
    }
    draft = await extract(
        ExtractRequest(transcript=text, today=TODAY),
        llm=FakeLlm(payload),
        ai_consent=True,
        llm_policy="always",
    )
    assert draft.outcome.value is Outcome.disposed
    assert draft.next_date.value is None
    assert any("no next hearing" in f for f in draft.flags)
