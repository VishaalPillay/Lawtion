"""A second Groq key: every Groq job tries it when the first key is rate-limited."""

import json

import httpx
from pydantic import SecretStr

from lawtion.config import Settings
from lawtion.domain.schemas import Language
from lawtion.providers.base import FallbackLlm, FallbackStt, FallbackTts
from lawtion.providers.factory import get_llm, get_stt, get_translator, get_tts
from lawtion.providers.llm_translate import LlmTranslator
from lawtion.providers.openai_compat import OpenAICompatLlm

GROQ = {
    "env": "test",
    "groq_api_key": SecretStr("first"),
    "llm_provider": "groq",
    "llm_model": "openai/gpt-oss-20b",
    "stt_provider": "groq",
    "stt_model": "whisper-large-v3-turbo",
    "tts_provider": "groq",
    "tts_model": "canopylabs/orpheus-v1-english",
    "tts_voice": "hannah",
    "translator": "groq",
}


def settings(**kw: object) -> Settings:
    return Settings(**{**GROQ, **kw})  # pyright: ignore[reportArgumentType]


def test_one_key_means_plain_providers() -> None:
    s = settings()
    assert isinstance(get_llm(s), OpenAICompatLlm)
    assert not isinstance(get_stt(s), FallbackStt)
    assert not isinstance(get_tts(s), FallbackTts)


def test_a_backup_key_backs_every_groq_job() -> None:
    s = settings(groq_api_key_backup=SecretStr("second"))
    assert isinstance(get_llm(s), FallbackLlm)
    assert isinstance(get_stt(s), FallbackStt)
    assert isinstance(get_tts(s), FallbackTts)
    t = get_translator(s)
    assert isinstance(t, LlmTranslator)


async def test_a_rate_limited_key_hands_over_to_the_backup() -> None:
    used: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        key = req.headers["authorization"].removeprefix("Bearer ")
        used.append(key)
        if key == "first":
            return httpx.Response(429, headers={"retry-after": "3600"})  # daily limit
        content = json.dumps({"outcome": "adjourned"})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    t = httpx.MockTransport(handler)
    llm = FallbackLlm(
        [
            OpenAICompatLlm(name="groq", api_key=k, model="m", transport=t)
            for k in ("first", "second")
        ]
    )
    out = await llm.complete_json(system="s", user="u", schema={})
    assert json.loads(out) == {"outcome": "adjourned"}
    assert used == ["first", "second"]  # no wait on a long limit: straight to the backup


async def test_backup_voice_used_when_the_first_account_refuses() -> None:
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24_000)
        w.writeframes(b"\x00\x00" * 10)

    def handler(req: httpx.Request) -> httpx.Response:
        if req.headers["authorization"].endswith("first"):
            return httpx.Response(400, json={"error": {"code": "model_terms_required"}})
        return httpx.Response(200, content=buf.getvalue())

    from lawtion.providers.groq import GroqTts

    voice = FallbackTts(
        [
            GroqTts(k, model="m", voice="v", transport=httpx.MockTransport(handler))
            for k in ("first", "second")
        ]
    )
    clips = await voice.synthesize("Hello.", language=Language.en)
    assert clips
    assert clips[0].startswith(b"RIFF")
