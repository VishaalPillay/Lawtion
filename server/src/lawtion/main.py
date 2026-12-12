"""FastAPI app factory. Serves /api, (later) /ws, and the built SPA on one origin."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import FastAPI
from pydantic.json_schema import models_json_schema

from lawtion.api import (
    briefing,
    cases,
    diary,
    drafts,
    hearings,
    payments,
    push,
    session,
    speech,
    stt,
    system,
    tasks,
    understand,
    workspace,
)
from lawtion.config import get_settings
from lawtion.domain.schemas import PatchEvent, PreviewEvent, UnderstoodEvent
from lawtion.log import configure_logging
from lawtion.providers import http
from lawtion.scheduler import tick
from lawtion.spa import SPAStaticFiles


def _publish_socket_events(app: FastAPI) -> None:
    """WebSocket messages aren't part of OpenAPI: add their models to the components, so
    `pnpm gen:api` types them for the web client."""
    build = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = build()
        _, extra = models_json_schema(
            [(m, "serialization") for m in (PreviewEvent, UnderstoodEvent, PatchEvent)],
            ref_template="#/components/schemas/{model}",
        )
        for name, definition in extra["$defs"].items():
            schema["components"]["schemas"].setdefault(name, definition)
        return schema

    app.openapi = openapi


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    http.open_clients()  # one per AI vendor, reused by every request
    scheduler = tick.start(get_settings())  # the 7 pm reminder; None without VAPID keys
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.cancel()
            with suppress(asyncio.CancelledError):
                await scheduler
        await http.close_clients()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.env)

    app = FastAPI(
        lifespan=_lifespan,
        title="LAWTION API",
        version="0.1.0",
        summary="Voice-first court diary for India's district-court lawyers.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.include_router(system.router, prefix="/api")
    app.include_router(drafts.router, prefix="/api")
    app.include_router(understand.router, prefix="/api")
    app.include_router(session.router, prefix="/api")
    app.include_router(cases.router, prefix="/api")
    app.include_router(hearings.router, prefix="/api")
    app.include_router(tasks.router, prefix="/api")
    app.include_router(payments.router, prefix="/api")
    app.include_router(push.router, prefix="/api")
    app.include_router(briefing.router, prefix="/api")
    app.include_router(diary.router, prefix="/api")
    app.include_router(speech.router, prefix="/api")
    app.include_router(stt.router, prefix="/api")
    app.include_router(workspace.router, prefix="/api")
    app.include_router(stt.ws_router, prefix="/ws")
    _publish_socket_events(app)

    # Mounted last so /api and /ws routes win.
    if settings.static_dir and settings.static_dir.is_dir():
        app.mount("/", SPAStaticFiles(directory=settings.static_dir, html=True), name="spa")
    return app


app = create_app()
