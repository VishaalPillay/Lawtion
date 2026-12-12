"""Test fixtures. API tests run against a real Postgres (CI provides one; locally use
`LAWTION_DB_PORT=5432 docker compose up -d db`). They use their own `lawtion_test` database
on the same server, so a dev database is never touched. Every workspace is isolated by
`workspace_id`.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from lawtion.config import Settings, get_settings
from lawtion.db.models import Base
from lawtion.db.session import get_session
from lawtion.main import create_app
from lawtion.providers import limits

TEST_DB = "lawtion_test"


async def _create_test_database(admin_dsn: str) -> None:
    conn = await asyncpg.connect(admin_dsn)
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        await conn.execute(f"CREATE DATABASE {TEST_DB}")
    finally:
        await conn.close()


async def _create_schema(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.run_sync(Base.metadata.create_all)


@pytest.fixture(scope="session")
def test_engine() -> Iterator[AsyncEngine]:
    base = make_url(Settings().database_url)
    if base.host == "localhost":
        # Skip the IPv6 attempt: on Windows it adds ~2 s to every new connection.
        base = base.set(host="127.0.0.1")
    admin_dsn = base.set(database="postgres", drivername="postgresql").render_as_string(
        hide_password=False
    )
    try:
        asyncio.run(_create_test_database(admin_dsn))
    except OSError as e:  # connection refused: no Postgres running
        pytest.exit(
            f"Postgres is not reachable ({e}). "
            "Start it with `LAWTION_DB_PORT=5432 docker compose up -d db`.",
            returncode=2,
        )
    # NullPool: TestClient runs each request on its own event loop, so connections can't be reused.
    engine = create_async_engine(base.set(database=TEST_DB), poolclass=NullPool)
    asyncio.run(_create_schema(engine))
    yield engine
    asyncio.run(engine.dispose())


@pytest.fixture
def settings() -> Settings:
    # No keys and no local .env: the zero-key path is the one that must always work, and a
    # developer's real keys must never reach a test.
    return Settings(_env_file=None, env="test")  # pyright: ignore[reportCallIssue]


@pytest.fixture
def new_client(test_engine: AsyncEngine) -> Callable[[Settings], TestClient]:
    """Factory: a TestClient (own cookie jar) on the test database with the given settings."""
    maker = async_sessionmaker(test_engine, expire_on_commit=False)

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with maker() as session:
            yield session

    def make(settings: Settings) -> TestClient:
        app = create_app()
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[get_session] = session_override
        return TestClient(app)

    return make


@pytest.fixture
def client(settings: Settings, new_client: Callable[[Settings], TestClient]) -> TestClient:
    return new_client(settings)


@pytest.fixture(autouse=True)
def _no_local_backup_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer's server/.env may hold a backup Groq key; tests set their own keys."""
    monkeypatch.setenv("LAWTION_GROQ_API_KEY_BACKUP", "")


@pytest.fixture(autouse=True)
def _fresh_llm_limits() -> None:
    """Tests reuse made-up keys and models: one test's cool-down or cached answer must not
    reach the next."""
    limits.reset()
