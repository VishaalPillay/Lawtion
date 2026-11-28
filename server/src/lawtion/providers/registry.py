"""Reports which AI capabilities are usable, so the UI can show "key not set"."""

from lawtion.config import Settings
from lawtion.domain.schemas import Capabilities, CapabilityStatus

KEY_NOT_SET = "key not set"


def _key_for(settings: Settings, provider: str) -> bool:
    key = {
        "sarvam": settings.sarvam_api_key,
        "openai": settings.openai_api_key,
        "gemini": settings.gemini_api_key,
    }.get(provider)
    return key is not None


def _status(settings: Settings, provider: str, fallback: str) -> CapabilityStatus:
    if _key_for(settings, provider):
        return CapabilityStatus(provider=provider, configured=True)
    return CapabilityStatus(
        provider=fallback, configured=False, detail=f"{provider}: {KEY_NOT_SET}; using {fallback}"
    )


def get_capabilities(settings: Settings) -> Capabilities:
    llm = (
        CapabilityStatus(provider="rules", configured=False, detail="LLM disabled; rules only")
        if settings.llm_provider == "none"
        else _status(settings, settings.llm_provider, "rules")
    )
    return Capabilities(
        stt=_status(settings, settings.stt_provider, "browser"),
        llm=llm,
        translate=_status(settings, settings.translator, "templates"),
        tts=_status(settings, "sarvam", "browser"),
    )
