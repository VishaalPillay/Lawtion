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

from lawtion.domain.schemas import InputLanguage

SttProviderName = Literal["sarvam", "elevenlabs", "groq", "openai", "gemini", "browser"]
STREAMING_STT = ("sarvam", "elevenlabs", "groq")  # engines the live mic can use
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
    elevenlabs_api_key: SecretStr | None = None

    # Which provider to use per capability when its key is present.
    stt_provider: SttProviderName = "sarvam"
    llm_provider: LlmProviderName = "openai"
    translator: TranslatorName = "sarvam"
    tts_provider: TtsProviderName = "sarvam"
    # Tried when the translator fails or isn't set up (e.g. sarvam first, groq as backup).
    translate_fallback: TranslatorName | None = None
    # STT tried when the main one fails (e.g. Groq rate-limited -> Sarvam).
    stt_fallback: SttProviderName | None = None
    # Live engine per input language, e.g. "ta_en:sarvam,hi_en:elevenlabs". A language not
    # listed uses stt_provider; stt_provider then stt_fallback back up a listed one.
    stt_route: str | None = None
    # A second LLM vendor, tried when the main one fails. Needs its key and model.
    llm_fallback: LlmProviderName | None = None
    llm_fallback_model: str | None = None
    # The mic's LLM deadline, main and backup together (D51).
    llm_timeout_s: float = Field(default=2.0, gt=0, le=30)
    # A second model on the main vendor, tried when the main model fails or is rate-limited.
    # On Groq each model has its own limits, so a smaller one (e.g. openai/gpt-oss-20b) keeps
    # the AI check going when the big one is busy. Unset: none.
    llm_model_fast: str | None = None
    # The question agent (D61): every step of it together, for a question the templates
    # can't answer. The web waits up to 5 s for a spoken answer.
    agent_timeout_s: float = Field(default=4.5, gt=0, le=30)
    # After a 429, leave that key and model alone this long (or as long as the vendor asks,
    # up to 10 minutes): the rules result shows at once instead of hitting the limit again.
    llm_cooldown_s: float = Field(default=20.0, ge=0, le=600)
    # The same prompt to the same model within this many seconds is answered from memory.
    llm_cache_s: float = Field(default=600.0, ge=0, le=3600)

    # When the intent model counts as sure (ARCHITECTURE §8.1). Used once the model exists.
    router_sure_p: float = Field(default=0.85, ge=0, le=1)
    router_sure_margin: float = Field(default=0.30, ge=0, le=1)
    router_accept_p: float = Field(default=0.60, ge=0, le=1)  # with no key to ask the LLM

    # Model IDs are config, never hardcoded. Defaults are picked from our eval set.
    llm_model: str | None = None
    # One model per speech engine; stt_model is the fallback for stt_provider's own (D52).
    stt_model: str | None = None
    sarvam_stt_model: str | None = None
    groq_stt_model: str | None = None
    elevenlabs_stt_model: str | None = None
    # ElevenLabs only: send multilang_mode for Tanglish and Hinglish (code-switching mid-
    # sentence, Scribe v3 Live). Off until a real-voice test shows it helps.
    elevenlabs_multilang: bool = False
    # Chat model for groq/openai/gemini translation; unset: LAWTION_LLM_MODEL when the LLM
    # provider is the same one.
    translate_model: str | None = None
    # Read-aloud voice. Groq (Orpheus) needs both, e.g. canopylabs/orpheus-v1-english + hannah.
    tts_model: str | None = None
    tts_voice: str | None = None

    # Web push (the 7 pm fee reminder, ARCHITECTURE §12). Make a pair with
    # `uv run lawtion-vapid-keys`. Unset: no pushes; Today shows the reminder in the app.
    vapid_public_key: str | None = None
    vapid_private_key: SecretStr | None = None
    # Who the push services can contact about our pushes: a mailto: or https: address.
    vapid_subject: str = "https://lawtion.vercel.app"

    def push_configured(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)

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
        "elevenlabs_api_key",
        "stt_fallback",
        "stt_route",
        "llm_fallback",
        "llm_fallback_model",
        "llm_model",
        "llm_model_fast",
        "stt_model",
        "sarvam_stt_model",
        "groq_stt_model",
        "elevenlabs_stt_model",
        "vapid_public_key",
        "vapid_private_key",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, v: object) -> object:
        return None if v == "" else v

    @field_validator("stt_route")
    @classmethod
    def _check_stt_route(cls, v: str | None) -> str | None:
        if v is not None:
            parse_stt_route(v)  # a typo fails at start-up, not at the first mic tap
        return v

    def stt_routes(self) -> dict[InputLanguage, str]:
        return parse_stt_route(self.stt_route) if self.stt_route else {}


def parse_stt_route(spec: str) -> dict[InputLanguage, str]:
    """ "en:sarvam, ta_en:groq" -> {en: "sarvam", ta_en: "groq"}."""
    routes: dict[InputLanguage, str] = {}
    for part in filter(None, (p.strip() for p in spec.split(","))):
        language, _, engine = (piece.strip() for piece in part.partition(":"))
        if language not in InputLanguage or engine not in STREAMING_STT:
            raise ValueError(
                f"LAWTION_STT_ROUTE: bad entry {part!r}; use language:engine with languages "
                f"{', '.join(InputLanguage)} and engines {', '.join(STREAMING_STT)}"
            )
        routes[InputLanguage(language)] = engine
    return routes


@lru_cache
def get_settings() -> Settings:
    return Settings()
