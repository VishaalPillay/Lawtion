"""Choosing providers from settings: speech engine per language, LLM main and backup, the
mic's deadline, strict mode and the shared HTTP clients. Keys here are made up."""

import asyncio
import json
from datetime import date
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from lawtion.config import Settings
from lawtion.domain.schemas import CaseSummary, InputLanguage
from lawtion.main import create_app
from lawtion.providers import http
from lawtion.providers.base import BudgetLlm, FallbackLlm, ProviderError
from lawtion.providers.elevenlabs import ElevenLabsStreamingStt
from lawtion.providers.factory import (
    get_live_llm,
    get_llm,
    llm_extra,
    stt_chain,
    stt_engines,
    stt_model_for,
)
from lawtion.providers.openai_compat import OpenAICompatLlm
from lawtion.providers.registry import get_capabilities
from lawtion.speech.keyterms import session_keyterms


def make(**values: Any) -> Settings:
    return Settings(_env_file=None, env="test", **values)  # pyright: ignore[reportCallIssue]


# --- Speech engine per language ----------------------------------------------------------


def test_each_language_tries_its_route_then_the_provider_then_the_fallback() -> None:
    s = make(stt_route="ta_en:elevenlabs, hi:groq", stt_provider="sarvam", stt_fallback="groq")
    assert stt_chain(s, InputLanguage.ta_en) == ["elevenlabs", "sarvam", "groq"]
    assert stt_chain(s, InputLanguage.hi) == ["groq", "sarvam"]
    assert stt_chain(s, InputLanguage.en) == ["sarvam", "groq"]


def test_browser_turns_server_speech_off_unless_a_language_is_routed() -> None:
    s = make(stt_provider="browser", stt_route="ta:sarvam", sarvam_api_key="k")
    assert stt_engines(s, InputLanguage.en) == []
    assert [e.name for e in stt_engines(s, InputLanguage.ta)] == ["sarvam"]


@pytest.mark.parametrize("route", ["ta:whisper", "tamil:sarvam", "ta"])
def test_a_bad_route_fails_at_start_up(route: str) -> None:
    with pytest.raises(ValidationError, match="LAWTION_STT_ROUTE"):
        make(stt_route=route)


def test_blank_values_in_env_mean_unset() -> None:
    s = make(stt_route="", llm_fallback="", stt_fallback="", elevenlabs_api_key="")
    assert (s.stt_route, s.llm_fallback, s.stt_fallback, s.elevenlabs_api_key) == (None,) * 4


def test_each_engine_has_its_own_model() -> None:
    s = make(stt_provider="groq", stt_model="whisper-x", sarvam_stt_model="saaras:v4")
    assert stt_model_for(s, "groq") == "whisper-x"  # LAWTION_STT_MODEL is the provider's
    assert stt_model_for(s, "sarvam") == "saaras:v4"
    assert stt_model_for(s, "elevenlabs") is None


def test_capabilities_name_the_engine_for_each_language() -> None:
    s = make(
        stt_route="ta_en:elevenlabs,hi:groq",
        sarvam_api_key="k",
        elevenlabs_api_key="k",
        groq_api_key="k",
        groq_stt_model="whisper-x",
    )
    caps = get_capabilities(s)
    assert {lang: c.provider for lang, c in caps.stt_languages.items()} == {
        InputLanguage.en: "sarvam",
        InputLanguage.hi: "groq",
        InputLanguage.ta: "sarvam",
        InputLanguage.ta_en: "elevenlabs",
        InputLanguage.hi_en: "sarvam",
    }


def test_an_adapter_not_ready_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ElevenLabsStreamingStt, "ready", False)
    s = make(stt_route="ta_en:elevenlabs", sarvam_api_key="k", elevenlabs_api_key="k")
    status = get_capabilities(s).stt_languages[InputLanguage.ta_en]
    assert status.provider == "sarvam"
    assert status.detail == "elevenlabs: adapter not built yet; using sarvam"


def test_capabilities_without_keys_say_why_for_each_language() -> None:
    caps = get_capabilities(make())
    assert set(caps.stt_languages) == set(InputLanguage)
    for status in caps.stt_languages.values():
        assert (status.provider, status.configured) == ("browser", False)
        assert status.detail == "sarvam: key not set; using browser"


def test_keyterms_put_the_open_case_and_todays_names_first() -> None:
    def case(name: str, next_date: date | None) -> CaseSummary:
        return CaseSummary(
            id=uuid4(),
            case_number=f"O.S. {name}",
            title=name,
            petitioner=name,
            respondent=f"{name} other",
            status="active",
            next_date=next_date,
        )

    today = date(2026, 12, 10)
    later, due, opened = case("Later", None), case("Due", today), case("Open", None)
    terms = session_keyterms([later, due, opened], today=today, case_id=opened.id)
    assert terms[:3] == ["Open", "Open other", "O.S. Open"]
    assert terms.index("Due") < terms.index("vakalat") < terms.index("Later")


# --- LLM main and backup -----------------------------------------------------------------

TWO_VENDORS = {
    "llm_provider": "groq",
    "llm_model": "openai/gpt-oss-120b",
    "groq_api_key": "k",
    "llm_fallback": "gemini",
    "llm_fallback_model": "gemini-3.5-flash-lite",
    "gemini_api_key": "k",
}


def test_the_backup_vendor_backs_the_main_one() -> None:
    llm = get_llm(make(**TWO_VENDORS))
    assert isinstance(llm, FallbackLlm)
    assert llm.name == "groq"


def test_the_mic_has_one_deadline_for_both() -> None:
    llm = get_live_llm(make(**TWO_VENDORS, llm_timeout_s=1.5))
    assert isinstance(llm, BudgetLlm)
    assert llm.budget_s == 1.5


def test_no_key_or_llm_off_means_no_llm() -> None:
    assert get_llm(make()) is None
    assert get_live_llm(make(**{**TWO_VENDORS, "llm_provider": "none"})) is None


def test_gemini_flash_lite_thinks_as_little_as_it_can() -> None:
    assert llm_extra("gemini-3.5-flash-lite") == {"reasoning_effort": "minimal"}


class SlowLlm:
    model = "m"

    def __init__(self, name: str, seconds: float, reply: str | Exception = "{}") -> None:
        self.name, self.seconds, self.reply = name, seconds, reply

    async def complete_json(self, **_: object) -> str:
        await asyncio.sleep(self.seconds)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


async def ask(llm: BudgetLlm) -> tuple[str, float]:
    loop = asyncio.get_running_loop()
    start = loop.time()
    try:
        out = await llm.complete_json(system="s", user="u", schema={})
    except ProviderError as e:
        out = f"failed: {e}"
    return out, loop.time() - start


async def test_a_slow_main_leaves_time_for_the_backup() -> None:
    llm = BudgetLlm([SlowLlm("main", 5), SlowLlm("backup", 0.01, "from backup")], 0.5)
    out, spent = await ask(llm)
    assert out == "from backup"
    assert spent < 0.5


async def test_both_slow_means_a_miss_at_the_deadline() -> None:
    out, spent = await ask(BudgetLlm([SlowLlm("main", 5), SlowLlm("backup", 5)], 0.3))
    assert out == "failed: backup took too long"
    assert spent < 0.6


async def test_a_quick_failure_hands_over_at_once() -> None:
    main = SlowLlm("main", 0, ProviderError("429"))
    out, _ = await ask(BudgetLlm([main, SlowLlm("backup", 0, "ok")], 2.0))
    assert out == "ok"


# --- Strict mode and the schema name -----------------------------------------------------


@pytest.mark.parametrize(
    ("vendor", "model", "strict_sent"),
    [
        ("groq", "openai/gpt-oss-20b", True),
        ("openai", "any", True),
        ("groq", "llama-x", False),
        ("gemini", "gemini-3.5-flash-lite", False),
    ],
)
async def test_strict_is_sent_only_where_it_is_supported(
    vendor: str, model: str, strict_sent: bool
) -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    llm = OpenAICompatLlm(
        name=vendor, api_key="k", model=model, transport=httpx.MockTransport(handler)
    )
    await llm.complete_json(system="s", user="u", schema={}, name="understanding", strict=True)
    await llm.complete_json(system="s", user="u", schema={})
    sent = [b["response_format"]["json_schema"] for b in bodies]
    assert (sent[0]["name"], sent[0]["strict"]) == ("understanding", strict_sent)
    assert (sent[1]["name"], sent[1]["strict"]) == ("hearing_extraction", False)


# --- Shared HTTP clients -----------------------------------------------------------------


async def test_calls_share_one_client_per_vendor() -> None:
    http.open_clients()
    try:
        async with http.client("groq") as first, http.client("sarvam") as other:
            assert first is not other
        async with http.client("groq") as again:
            assert again is first
    finally:
        await http.close_clients()
    assert first.is_closed


def test_the_app_opens_and_closes_them() -> None:
    with TestClient(create_app()):
        assert set(http._shared) == set(http.VENDORS)  # pyright: ignore[reportPrivateUsage]
    assert not http._shared  # pyright: ignore[reportPrivateUsage]
