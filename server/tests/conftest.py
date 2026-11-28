import pytest
from fastapi.testclient import TestClient

from lawtion.config import Settings, get_settings
from lawtion.main import create_app


@pytest.fixture
def settings() -> Settings:
    # No keys: the zero-key path is the one that must always work.
    return Settings(env="test", sarvam_api_key=None, openai_api_key=None, gemini_api_key=None)


@pytest.fixture
def client(settings: Settings) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)
