"""Reports which AI capabilities are usable, so the UI can show "key not set"."""

from lawtion.config import Settings
from lawtion.domain.schemas import Capabilities, CapabilityStatus

KEY_NOT_SET = "key not set"


def _key_for(settings: Settings, provider: str) -> bool:
    # Any `<provider>_api_key` setting counts.
    return getattr(settings, f"{provider}_api_key", None) is not None


def _status(settings: Settings, provider: str, fallback: str) -> CapabilityStatus:
    if _key_for(settings, provider):
        return CapabilityStatus(provider=provider, configured=True)
    return CapabilityStatus(
        provider=fallback, configured=False, detail=f"{provider}: {KEY_NOT_SET}; using {fallback}"
    )


def get_capabilities(settings: Settings) -> Capabilities:
    if settings.llm_provider == "none":
        llm = CapabilityStatus(
            provider="rules", configured=False, detail="LLM disabled; rules only"
        )
    elif _key_for(settings, settings.llm_provider) and not settings.llm_model:
        llm = CapabilityStatus(
            provider="rules",
            configured=False,
            detail=f"{settings.llm_provider}: model not set (LAWTION_LLM_MODEL); using rules",
        )
    else:
        llm = _status(settings, settings.llm_provider, "rules")
    if settings.stt_provider == "groq" and _key_for(settings, "groq") and not settings.stt_model:
        stt = CapabilityStatus(
            provider="browser",
            configured=False,
            detail="groq: model not set (LAWTION_STT_MODEL); using browser",
        )
    else:
        stt = _status(settings, settings.stt_provider, "browser")
    return Capabilities(
        stt=stt,
        llm=llm,
        translate=_status(settings, settings.translator, "templates"),
        tts=_status(settings, "sarvam", "browser"),
    )
