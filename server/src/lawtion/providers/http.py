"""One long-lived HTTP client per vendor, so a mic call doesn't pay for a new TLS handshake.

The FastAPI lifespan opens them and closes them on shutdown. Outside the app (the eval, the
data scripts, tests) and whenever a test passes its own `transport`, a call gets a client of
its own. Timeouts are given per request.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

VENDORS = ("openai", "gemini", "sarvam", "groq")

_shared: dict[str, httpx.AsyncClient] = {}


def open_clients() -> None:
    for vendor in VENDORS:
        _shared.setdefault(vendor, httpx.AsyncClient())


async def close_clients() -> None:
    while _shared:
        _, http = _shared.popitem()
        await http.aclose()


@asynccontextmanager
async def client(
    vendor: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> AsyncIterator[httpx.AsyncClient]:
    shared = _shared.get(vendor)
    if shared is not None and transport is None:
        yield shared
        return
    async with httpx.AsyncClient(transport=transport) as own:
        yield own
