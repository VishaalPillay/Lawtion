"""Build providers from settings. Returns None whenever a key (or model) is not set, which is
the zero-key path: rules for extraction, templates for messages, browser speech for STT.
"""

from lawtion.config import Settings
from lawtion.providers.base import (
    FallbackLlm,
    FallbackStt,
    FallbackTts,
    LlmProvider,
    SttProvider,
    Translator,
    TtsProvider,
)
from lawtion.providers.groq import GroqTts, GroqWhisperStt
from lawtion.providers.llm_translate import FallbackTranslator, LlmTranslator
from lawtion.providers.openai_compat import OpenAICompatLlm
from lawtion.providers.sarvam import SarvamStt, SarvamTranslator, SarvamTts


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


def _chat(settings: Settings, provider: str, model: str) -> LlmProvider | None:
    """A chat model on every key the provider has, tried in turn."""
    llms: list[LlmProvider] = [
        OpenAICompatLlm(name=provider, api_key=k, model=model, extra=llm_extra(model))
        for k in _keys(settings, provider)
    ]
    if not llms:
        return None
    return llms[0] if len(llms) == 1 else FallbackLlm(llms)


def get_llm(settings: Settings) -> LlmProvider | None:
    """Needs both a key and LAWTION_LLM_MODEL: model IDs are config, never hardcoded."""
    if settings.llm_provider == "none" or not settings.llm_model:
        return None
    return _chat(settings, settings.llm_provider, settings.llm_model)


def llm_extra(model: str) -> dict[str, object]:
    """Request fields a model family needs. gpt-oss (on Groq and elsewhere) reasons before
    answering; "low" keeps a field extraction to ~1-3 s instead of timing out."""
    if "gpt-oss" in model:
        return {"reasoning_effort": "low"}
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


def get_stt(
    settings: Settings, *, mode: str | None = None, hint: str | None = None
) -> SttProvider | None:
    """Batch STT. Groq Whisper needs LAWTION_STT_MODEL (e.g. whisper-large-v3-turbo).
    `hint`: the lawyer's party names and case numbers, so Whisper spells them right."""
    if settings.stt_provider == "groq":
        model = settings.stt_model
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
    return SarvamStt(key, model=settings.stt_model) if key else None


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
