"""Rate limits never slow or break the mic: a key and model that answered 429 cools down
and is skipped at once, the backup key or model takes over, a repeated prompt costs no
call, and a busy AI leaves the rules result standing. Keys here are made up."""

import asyncio
from typing import Any

import httpx
import pytest

from lawtion.config import Settings
from lawtion.providers.base import BudgetLlm, FallbackLlm, RateLimitedError
from lawtion.providers.factory import get_live_llm, get_llm
from lawtion.providers.openai_compat import OpenAICompatLlm

OK = {"choices": [{"message": {"content": '{"ok": true}'}}]}


def make(**values: Any) -> Settings:
    return Settings(_env_file=None, env="test", **values)  # pyright: ignore[reportCallIssue]


def vendor(replies: list[httpx.Response]) -> tuple[httpx.MockTransport, list[str]]:
    """A fake vendor answering `replies` in turn (the last one repeats); records each key."""
    keys: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        keys.append(req.headers["authorization"].removeprefix("Bearer "))
        return replies[min(len(keys), len(replies)) - 1]

    return httpx.MockTransport(handler), keys


def busy(retry_after: str) -> httpx.Response:
    return httpx.Response(429, headers={"retry-after": retry_after})


def llm(transport: httpx.MockTransport, **kw: Any) -> OpenAICompatLlm:
    return OpenAICompatLlm(
        name="groq", api_key=kw.pop("key", "k"), model=kw.pop("model", "m"),
        transport=transport, **kw,
    )  # fmt: skip


async def ask(model: Any, user: str = "u") -> str:
    return await model.complete_json(system="s", user=user, schema={})


# --- Cool-down ---------------------------------------------------------------------------


async def test_a_daily_limit_is_not_asked_again() -> None:
    transport, sent = vendor([busy("3600")])
    groq = llm(transport)
    with pytest.raises(RateLimitedError):
        await ask(groq)
    with pytest.raises(RateLimitedError):
        await ask(groq, "another line")
    assert len(sent) == 1  # the second line never reached the vendor


async def test_the_cool_down_ends_and_the_vendor_is_asked_again() -> None:
    transport, sent = vendor([busy("0"), busy("0"), httpx.Response(200, json=OK)])
    groq = llm(transport, cooldown_s=0.05)
    with pytest.raises(RateLimitedError):
        await ask(groq)  # 429, the one short retry, 429 again: cool down
    with pytest.raises(RateLimitedError):
        await ask(groq)
    assert len(sent) == 2
    await asyncio.sleep(0.1)
    assert await ask(groq) == '{"ok": true}'
    assert len(sent) == 3


async def test_a_new_client_sees_the_same_cool_down() -> None:
    """The factory builds a client per request: the state is shared, not per object."""
    transport, sent = vendor([busy("3600")])
    with pytest.raises(RateLimitedError):
        await ask(llm(transport))
    with pytest.raises(RateLimitedError):
        await ask(llm(transport))
    assert len(sent) == 1


async def test_the_backup_key_is_not_cooled_with_the_first() -> None:
    transport, sent = vendor([busy("3600"), httpx.Response(200, json=OK)])
    both = FallbackLlm([llm(transport, key="first"), llm(transport, key="second")])
    assert await ask(both) == '{"ok": true}'
    assert await ask(both, "another line") == '{"ok": true}'
    assert sent == ["first", "second", "second"]  # the cooled key is skipped, no request


async def test_a_busy_main_model_hands_the_mic_to_the_fast_one_at_once() -> None:
    main_vendor, main_sent = vendor([busy("3600")])
    fast_vendor, fast_sent = vendor([httpx.Response(200, json=OK)])
    mic = BudgetLlm([llm(main_vendor, model="big"), llm(fast_vendor, model="small")], 2.0)
    assert await ask(mic) == '{"ok": true}'
    loop = asyncio.get_running_loop()
    start = loop.time()
    assert await ask(mic, "another line") == '{"ok": true}'
    assert loop.time() - start < 0.5
    assert (len(main_sent), len(fast_sent)) == (1, 2)


async def test_everything_busy_fails_fast_for_the_rules_result() -> None:
    transport, _ = vendor([busy("3600")])
    mic = BudgetLlm([llm(transport, model="big"), llm(transport, model="small")], 2.0)
    for _ in range(2):
        with pytest.raises(RateLimitedError):
            await ask(mic)
    loop = asyncio.get_running_loop()
    start = loop.time()
    with pytest.raises(RateLimitedError):
        await ask(mic)
    assert loop.time() - start < 0.1  # no request at all while cooling


# --- Cache -------------------------------------------------------------------------------


async def test_the_same_prompt_is_answered_from_memory() -> None:
    transport, sent = vendor([httpx.Response(200, json=OK)])
    groq = llm(transport, cache_s=60)
    assert await ask(groq) == await ask(llm(transport, cache_s=60))
    assert len(sent) == 1
    await ask(groq, "a different line")
    assert len(sent) == 2


async def test_no_cache_when_it_is_off() -> None:
    transport, sent = vendor([httpx.Response(200, json=OK)])
    groq = llm(transport)  # cache_s defaults to 0
    await ask(groq)
    await ask(groq)
    assert len(sent) == 2


async def test_a_failed_call_is_not_cached() -> None:
    transport, sent = vendor([httpx.Response(500), httpx.Response(200, json=OK)])
    groq = llm(transport, cache_s=60)
    with pytest.raises(Exception, match="chat call failed"):
        await ask(groq)
    assert await ask(groq) == '{"ok": true}'
    assert len(sent) == 2


# --- Settings ----------------------------------------------------------------------------

GROQ = {"llm_provider": "groq", "llm_model": "openai/gpt-oss-120b", "groq_api_key": "k"}


def models(found: Any) -> list[str]:
    inner = getattr(found, "_all", [found])
    return [m.model for m in inner]


def test_the_fast_model_backs_the_main_one_on_the_same_vendor() -> None:
    s = make(**GROQ, llm_model_fast="openai/gpt-oss-20b")
    assert models(get_llm(s)) == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    assert models(get_live_llm(s)) == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def test_no_fast_model_unless_it_is_set_and_different() -> None:
    assert models(get_llm(make(**GROQ))) == ["openai/gpt-oss-120b"]
    same = make(**GROQ, llm_model_fast="openai/gpt-oss-120b")
    assert models(get_llm(same)) == ["openai/gpt-oss-120b"]


def test_a_fast_model_alone_is_no_llm() -> None:
    s = make(llm_provider="groq", groq_api_key="k", llm_model_fast="openai/gpt-oss-20b")
    assert get_llm(s) is None


def test_the_factory_passes_cool_down_and_cache() -> None:
    found = get_llm(make(**GROQ, llm_cooldown_s=45, llm_cache_s=0))
    assert isinstance(found, OpenAICompatLlm)
    assert (found._cooldown_s, found._cache_s) == (45, 0)  # pyright: ignore[reportPrivateUsage]
