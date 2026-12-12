"""Build providers from settings. Returns None whenever a key (or model) is not set, which is
the zero-key path: rules for extraction, templates for messages, browser speech for STT.
"""

from lawtion.config import Settings
from lawtion.domain.schemas import InputLanguage
from lawtion.providers.base import (
    KEY_NOT_SET,
    BudgetLlm,
    FallbackLlm,
    FallbackStt,
    FallbackTts,
    LlmProvider,
    StreamingSttProvider,
    SttProvider,
    Translator,
    TtsProvider,
)
from lawtion.providers.elevenlabs import ElevenLabsStreamingStt
from lawtion.providers.groq import GroqTts, GroqWhisperStt
from lawtion.providers.llm_translate import FallbackTranslator, LlmTranslator
from lawtion.providers.openai_compat import OpenAICompatLlm
from lawtion.providers.sarvam import (
    SarvamStreamingStt,
    SarvamStt,
    SarvamTranslator,
    SarvamTts,
)
from lawtion.speech.chunked import ChunkedStt

# Hearing extraction and translation may take longer than the mic (D51).
LLM_TIMEOUT_S, LLM_RETRY_WAIT_S = 8.0, 3.0
# On the mic, a rate-limited call is retried only if the wait fits this share of the budget.
FAST_RETRY_SHARE = 0.25


def _key(settings: Settings, provider: str) -> str | None:
    # getattr: the provider name picks the `<provider>_api_key` setting.
    secret = getattr(settings, f"{provider}_api_key", None)
    return secret.get_secret_value() if secret else None


def _keys(settings: Settings, provider: str) -> list[str]:
    """The provider's key, then its backup key (Groq only) when one is set."""
    keys = [k for k in (_key(settings, provider),) if k]
    if provider == "groq" and settings.groq_api_key_backup:
        keys.append(settings.groq_api_key_backup.get_secret_value())
    return keys


def _chat(
    settings: Settings, provider: str, model: str, *, budget_s: float | None = None
) -> LlmProvider | None:
    """A chat model on every key the provider has, tried in turn."""
    llms: list[LlmProvider] = [
        OpenAICompatLlm(
            name=provider,
            api_key=k,
            model=model,
            extra=llm_extra(model),
            timeout=budget_s or LLM_TIMEOUT_S,
            max_retry_wait=budget_s * FAST_RETRY_SHARE if budget_s else LLM_RETRY_WAIT_S,
            cooldown_s=settings.llm_cooldown_s,
            cache_s=settings.llm_cache_s,
        )
        for k in _keys(settings, provider)
    ]
    if not llms:
        return None
    return llms[0] if len(llms) == 1 else FallbackLlm(llms)


def _llms(settings: Settings, *, budget_s: float | None = None) -> list[LlmProvider]:
    """The main LLM, then LAWTION_LLM_MODEL_FAST on the same vendor (its own rate limits),
    then LAWTION_LLM_FALLBACK, whichever are set up."""
    if settings.llm_provider == "none":
        return []
    fast = settings.llm_model_fast
    if not settings.llm_model or fast == settings.llm_model:
        fast = None  # a backup to the main model only, never in its place
    wanted = [
        (settings.llm_provider, settings.llm_model),
        (settings.llm_provider, fast),
        (settings.llm_fallback, settings.llm_fallback_model),
    ]
    found = [
        _chat(settings, provider, model, budget_s=budget_s)
        for provider, model in wanted
        if provider and provider != "none" and model
    ]
    return [llm for llm in found if llm is not None]


def get_llm(settings: Settings) -> LlmProvider | None:
    """Needs both a key and LAWTION_LLM_MODEL: model IDs are config, never hardcoded."""
    found = _llms(settings)
    if not found:
        return None
    return found[0] if len(found) == 1 else FallbackLlm(found)


def get_live_llm(settings: Settings) -> LlmProvider | None:
    """The same LLMs for the mic: main and backup answer within LAWTION_LLM_TIMEOUT_S or
    the rules result stands (D51)."""
    found = _llms(settings, budget_s=settings.llm_timeout_s)
    return BudgetLlm(found, settings.llm_timeout_s) if found else None


def get_agent_llm(settings: Settings) -> LlmProvider | None:
    """The same LLMs for the question agent (D61): one step may use the agent's whole time,
    since its prompts carry diary rows; the agent's own limit bounds all its steps."""
    found = _llms(settings, budget_s=settings.agent_timeout_s)
    return BudgetLlm(found, settings.agent_timeout_s) if found else None


def llm_extra(model: str) -> dict[str, object]:
    """Request fields a model family needs. gpt-oss (on Groq and elsewhere) reasons before
    answering; "low" keeps a field extraction to ~1-3 s instead of timing out."""
    if "gpt-oss" in model:
        return {"reasoning_effort": "low"}
    # Gemini 3 Flash-Lite can't turn thinking off; "minimal" is the least (D37).
    if model.startswith("gemini-3") and "flash-lite" in model:
        return {"reasoning_effort": "minimal"}
    return {}


def translate_model(settings: Settings, which: str | None = None) -> str | None:
    """The chat model for groq/openai/gemini translation: LAWTION_TRANSLATE_MODEL, else the
    LLM model when the LLM is the same provider."""
    if settings.translate_model:
        return settings.translate_model
    which = which or settings.translator
    return settings.llm_model if settings.llm_provider == which else None


def get_translator(settings: Settings) -> Translator | None:
    """None means templates + the phrase lexicon only (unknown client tasks stay English).
    With LAWTION_TRANSLATE_FALLBACK set, a failed translation tries that one next."""
    found = [
        t
        for t in (
            _translator(settings, settings.translator),
            _translator(settings, settings.translate_fallback),
        )
        if t is not None
    ]
    if len(found) > 1:
        return FallbackTranslator(found)
    return found[0] if found else None


def _translator(settings: Settings, which: str | None) -> Translator | None:
    if which == "sarvam":
        key = _key(settings, "sarvam")
        return SarvamTranslator(key) if key else None
    if which in ("groq", "openai", "gemini"):
        model = translate_model(settings, which)
        llm = _chat(settings, which, model) if model else None
        return LlmTranslator(llm) if llm else None
    return None


def stt_model_for(settings: Settings, engine: str) -> str | None:
    """The engine's own model variable, else LAWTION_STT_MODEL for LAWTION_STT_PROVIDER."""
    own = getattr(settings, f"{engine}_stt_model", None)
    return own or (settings.stt_model if engine == settings.stt_provider else None)


def get_stt(
    settings: Settings, *, mode: str | None = None, hint: str | None = None
) -> SttProvider | None:
    """Batch STT. Groq Whisper needs a model (e.g. whisper-large-v3-turbo).
    `hint`: the lawyer's party names and case numbers, so Whisper spells them right."""
    if settings.stt_provider == "groq":
        model = stt_model_for(settings, "groq")
        if not model:
            return None
        stts: list[SttProvider] = [
            GroqWhisperStt(k, model=model, mode=mode, hint=hint) for k in _keys(settings, "groq")
        ]
        if not stts:
            return None
        return stts[0] if len(stts) == 1 else FallbackStt(stts)
    if settings.stt_provider != "sarvam":
        return None
    key = _key(settings, "sarvam")
    return SarvamStt(key, model=stt_model_for(settings, "sarvam")) if key else None


# --- Live speech engines (the registry: one entry per adapter) ----------------------------


def stt_engine(settings: Settings, name: str) -> tuple[StreamingSttProvider | None, str]:
    """(engine, "") or (None, why it can't be used)."""
    model = stt_model_for(settings, name)
    if name == "groq":
        if not _keys(settings, "groq"):
            return None, KEY_NOT_SET
        if not model:
            return None, "model not set (LAWTION_GROQ_STT_MODEL or LAWTION_STT_MODEL)"

        def whisper(mode: str | None, hint: str | None) -> SttProvider:
            found: list[SttProvider] = [
                GroqWhisperStt(k, model=model, mode=mode, hint=hint)
                for k in _keys(settings, "groq")
            ]
            return found[0] if len(found) == 1 else FallbackStt(found)

        return ChunkedStt("groq", whisper), ""
    adapters = {"sarvam": SarvamStreamingStt, "elevenlabs": ElevenLabsStreamingStt}
    adapter = adapters.get(name)
    if adapter is None:
        return None, "no live speech adapter"
    key = _key(settings, name)
    if not key:
        return None, KEY_NOT_SET
    if not getattr(adapter, "ready", True):
        return None, "adapter not built yet"
    if name == "elevenlabs":
        return ElevenLabsStreamingStt(key, model=model, multilang=settings.elevenlabs_multilang), ""
    return adapter(key, model=model), ""


def stt_chain(settings: Settings, language: InputLanguage) -> list[str]:
    """Engine names to try, in order: the routed one, LAWTION_STT_PROVIDER,
    LAWTION_STT_FALLBACK. Empty when server speech is off ("browser")."""
    first = settings.stt_routes().get(language, settings.stt_provider)
    if first == "browser":
        return []
    names = [first, settings.stt_provider, settings.stt_fallback]
    return list(dict.fromkeys(n for n in names if n and n != "browser"))


def stt_engines(settings: Settings, language: InputLanguage) -> list[StreamingSttProvider]:
    found = (stt_engine(settings, name)[0] for name in stt_chain(settings, language))
    return [engine for engine in found if engine is not None]


def get_stt_with_fallback(
    settings: Settings, *, mode: str | None = None, hint: str | None = None
) -> SttProvider | None:
    """The batch STT plus LAWTION_STT_FALLBACK behind it, for a transcript that must arrive
    (the final pass, the batch upload). None if neither is set up."""
    main = get_stt(settings, mode=mode, hint=hint)
    backup = None
    if settings.stt_fallback and settings.stt_fallback != settings.stt_provider:
        backup = get_stt(
            settings.model_copy(update={"stt_provider": settings.stt_fallback, "stt_model": None}),
            mode=mode,
            hint=hint,
        )
    found = [p for p in (main, backup) if p is not None]
    if len(found) > 1:
        return FallbackStt(found)
    return found[0] if found else None


def get_tts(settings: Settings) -> TtsProvider | None:
    """A natural voice for reading aloud: Sarvam Bulbul (Tamil too) or Groq Orpheus (English).
    None means the browser's own speech."""
    if settings.tts_provider == "groq":
        model, voice = settings.tts_model, settings.tts_voice
        if not model or not voice:
            return None
        voices: list[TtsProvider] = [
            GroqTts(k, model=model, voice=voice) for k in _keys(settings, "groq")
        ]
        if not voices:
            return None
        return voices[0] if len(voices) == 1 else FallbackTts(voices)
    if settings.tts_provider != "sarvam":
        return None
    key = _key(settings, "sarvam")
    return SarvamTts(key) if key else None
