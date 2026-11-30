"""FastAPI app factory. Serves /api, (later) /ws, and the built SPA on one origin."""

from fastapi import FastAPI

from lawtion.api import (
    briefing,
    cases,
    diary,
    drafts,
    hearings,
    session,
    speech,
    stt,
    system,
    tasks,
    workspace,
)
from lawtion.config import get_settings
from lawtion.log import configure_logging
from lawtion.spa import SPAStaticFiles


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.env)

    app = FastAPI(
        title="LAWTION API",
        version="0.1.0",
        summary="Voice-first court diary for India's district-court lawyers.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.include_router(system.router, prefix="/api")
    app.include_router(drafts.router, prefix="/api")
    app.include_router(session.router, prefix="/api")
    app.include_router(cases.router, prefix="/api")
    app.include_router(hearings.router, prefix="/api")
    app.include_router(tasks.router, prefix="/api")
    app.include_router(briefing.router, prefix="/api")
    app.include_router(diary.router, prefix="/api")
    app.include_router(speech.router, prefix="/api")
    app.include_router(stt.router, prefix="/api")
    app.include_router(workspace.router, prefix="/api")
    app.include_router(stt.ws_router, prefix="/ws")

    # Mounted last so /api and /ws routes win.
    if settings.static_dir and settings.static_dir.is_dir():
        app.mount("/", SPAStaticFiles(directory=settings.static_dir, html=True), name="spa")
    return app


app = create_app()
