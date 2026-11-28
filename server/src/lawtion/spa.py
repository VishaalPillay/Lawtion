"""Serve the built PWA from FastAPI (single-image deploy on port 3000)."""

from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

# Must always be revalidated so app updates reach installed PWAs.
NO_CACHE = {"index.html", "sw.js", "manifest.webmanifest", "registerSW.js"}


class SPAStaticFiles(StaticFiles):
    """Static files with client-side-routing fallback to index.html."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or path.startswith(("api/", "ws/")):
                raise
            path = "index.html"
            response = await super().get_response(path, scope)
        name = path.rsplit("/", 1)[-1] or "index.html"
        if name in NO_CACHE or path in ("", "."):
            response.headers["Cache-Control"] = "no-cache"
        elif path.startswith("assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response
