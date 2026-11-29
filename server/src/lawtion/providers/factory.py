"""Build providers from settings. Returns None whenever a key (or model) is not set, which is
the zero-key path: rules for extraction, templates for messages, browser speech for STT.
"""

from lawtion.config import Settings
from lawtion.providers.base import LlmProvider, SttProvider, Translator, TtsProvider
from lawtion.providers.groq import GroqWhisperStt
from lawtion.providers.openai_compat import OpenAICompatLlm
from lawtion.providers.sarvam import SarvamStt, SarvamTranslator, SarvamTts


def _key(settings: Settings, provider: str) -> str | None:
    # getattr: the provider name picks the `<provider>_api_key` setting.
    secret = getattr(settings, f"{provider}_api_key", None)
    return secret.get_secret_value() if secret else None


def get_llm(settings: Settings) -> LlmProvider | None:
    """Needs both a key and LAWTION_LLM_MODEL: model IDs are config, never hardcoded."""
    if settings.llm_provider == "none" or not settings.llm_model:
        return None
    key = _key(settings, settings.llm_provider)
    if not key:
        return None
    return OpenAICompatLlm(
        name=settings.llm_provider,
        api_key=key,
        model=settings.llm_model,
        extra=llm_extra(settings.llm_model),
    )


def llm_extra(model: str) -> dict[str, object]:
    """Request fields a model family needs. gpt-oss (on Groq and elsewhere) reasons before
    answering; "low" keeps a field extraction to ~1-3 s instead of timing out."""
    if "gpt-oss" in model:
        return {"reasoning_effort": "low"}
    return {}


def get_translator(settings: Settings) -> Translator | None:
    if settings.translator != "sarvam":
        return None  # OpenAI/Gemini translation not built yet: templates + phrase lexicon
    key = _key(settings, "sarvam")
    return SarvamTranslator(key) if key else None


def get_stt(settings: Settings, *, mode: str | None = None) -> SttProvider | None:
    """Batch STT. Groq Whisper needs LAWTION_STT_MODEL (e.g. whisper-large-v3-turbo)."""
    if settings.stt_provider == "groq":
        key = _key(settings, "groq")
        if not key or not settings.stt_model:
            return None
        return GroqWhisperStt(key, model=settings.stt_model, mode=mode)
    if settings.stt_provider != "sarvam":
        return None
    key = _key(settings, "sarvam")
    return SarvamStt(key, model=settings.stt_model) if key else None


def get_tts(settings: Settings) -> TtsProvider | None:
    """Sarvam Bulbul for a natural Tamil voice; None means the browser's own speech."""
    key = _key(settings, "sarvam")
    return SarvamTts(key) if key else None
