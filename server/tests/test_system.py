from fastapi.testclient import TestClient

from lawtion.config import Settings
from lawtion.providers.registry import get_capabilities


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_capabilities_without_keys_report_key_not_set(client: TestClient) -> None:
    body = client.get("/api/capabilities").json()
    for capability in ("stt", "llm", "translate", "tts"):
        assert body[capability]["configured"] is False
        assert "key not set" in body[capability]["detail"]
    assert body["stt"]["provider"] == "browser"
    assert body["translate"]["provider"] == "templates"


def test_capabilities_with_sarvam_key() -> None:
    caps = get_capabilities(Settings(env="test", sarvam_api_key="sk-test"))  # pyright: ignore[reportArgumentType]
    assert caps.stt.configured
    assert caps.stt.provider == "sarvam"
    assert caps.translate.configured


def test_host_style_database_url_is_normalised() -> None:
    s = Settings(env="test", database_url="postgres://u:p@h:5432/db")
    assert s.database_url == "postgresql+asyncpg://u:p@h:5432/db"


def test_neon_database_url_works_with_asyncpg() -> None:
    s = Settings(
        env="test",
        database_url="postgresql://u:p@ep-x.aws.neon.tech/db?sslmode=require&channel_binding=require",
    )
    assert s.database_url == "postgresql+asyncpg://u:p@ep-x.aws.neon.tech/db?ssl=require"


def test_neon_direct_url_is_preferred(monkeypatch) -> None:
    monkeypatch.delenv("LAWTION_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@pooler.neon.tech/db")
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", "postgres://u:p@direct.neon.tech/db")
    assert Settings(env="test").database_url == "postgresql+asyncpg://u:p@direct.neon.tech/db"
