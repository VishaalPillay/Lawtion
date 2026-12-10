"""Application settings.

Every setting has a safe default so the app boots with no `.env` (hackathon rule).
Provider keys are optional; features that need them report "key not set" via
`/api/capabilities` instead of failing.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SttProviderName = Literal["sarvam", "groq", "openai", "gemini", "browser"]
LlmProviderName = Literal["openai", "gemini", "sarvam", "groq", "none"]
TtsProviderName = Literal["sarvam", "groq", "browser"]
TranslatorName = Literal["sarvam", "groq", "openai", "gemini", "templates"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LAWTION_",
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["dev", "prod", "test"] = "dev"
    database_url: str = Field(
        default="postgresql+asyncpg://lawtion:lawtion@localhost:5432/lawtion",
        # Hosts inject a bare DATABASE_URL. Neon (Vercel Marketplace) also injects
        # DATABASE_URL_UNPOOLED: the direct URL, preferred (asyncpg and PgBouncer's
        # transaction pooling don't mix).
        validation_alias=AliasChoices(
            "LAWTION_DATABASE_URL", "DATABASE_URL_UNPOOLED", "DATABASE_URL"
        ),
    )
    # Built SPA served by FastAPI in the single-image deploy. Unset in dev (Vite serves it).
    static_dir: Path | None = None
    # Fictional demo diary that seeds every demo workspace. In a checkout it is
    # fixtures/seed/demo.yaml at the repo root; the Docker image sets LAWTION_SEED_PATH.
    seed_path: Path = Path(__file__).resolve().parents[3] / "fixtures" / "seed" / "demo.yaml"

    # --- Optional AI providers (all optional; never required to boot) ---
    sarvam_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    # A second Groq key (ideally another account: limits are per account), tried when the
    # first is rate-limited or fails.
    groq_api_key_backup: SecretStr | None = None

    # Which provider to use per capability when its key is present.
    stt_provider: SttProviderName = "sarvam"
    llm_provider: LlmProviderName = "openai"
    translator: TranslatorName = "sarvam"
    tts_provider: TtsProviderName = "sarvam"
    # Tried when the translator fails or isn't set up (e.g. sarvam first, groq as backup).
    translate_fallback: TranslatorName | None = None
    # Batch STT tried when the main one fails (e.g. Groq rate-limited -> Sarvam).
    stt_fallback: SttProviderName | None = None

    # When the intent model counts as sure (ARCHITECTURE §8.1). Used once the model exists.
    router_sure_p: float = Field(default=0.85, ge=0, le=1)
    router_sure_margin: float = Field(default=0.30, ge=0, le=1)
    router_accept_p: float = Field(default=0.60, ge=0, le=1)  # with no key to ask the LLM

    # Model IDs are config, never hardcoded. Defaults are picked from our eval set.
    llm_model: str | None = None
    stt_model: str | None = None
    # Chat model for groq/openai/gemini translation; unset: LAWTION_LLM_MODEL when the LLM
    # provider is the same one.
    translate_model: str | None = None
    # Read-aloud voice. Groq (Orpheus) needs both, e.g. canopylabs/orpheus-v1-english + hannah.
    tts_model: str | None = None
    tts_voice: str | None = None

    @field_validator("database_url")
    @classmethod
    def _force_asyncpg(cls, v: str) -> str:
        # Host-injected URLs come as postgres:// or postgresql://.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                v = "postgresql+asyncpg://" + v.removeprefix(prefix)
        # libpq options asyncpg rejects (Neon adds both): sslmode -> ssl, no channel_binding.
        base, _, query = v.partition("?")
        if not query:
            return v
        params: list[str] = []
        for part in query.split("&"):
            key, _, val = part.partition("=")
            if key == "channel_binding":
                continue
            params.append(f"ssl={val}" if key == "sslmode" else part)
        return base + ("?" + "&".join(params) if params else "")

    @field_validator(
        "sarvam_api_key",
        "openai_api_key",
        "gemini_api_key",
        "groq_api_key",
        "groq_api_key_backup",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, v: object) -> object:
        return None if v == "" else v


@lru_cache
def get_settings() -> Settings:
    return Settings()
