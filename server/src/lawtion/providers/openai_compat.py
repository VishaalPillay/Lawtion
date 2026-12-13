"""One client for every OpenAI-compatible chat API: OpenAI, Gemini, Sarvam-105B and Groq.

All accept `POST {base}/chat/completions` with `response_format: json_schema`
(Gemini via its OpenAI-compatible endpoint). Plain httpx, so there is no SDK per vendor.
The schema's name and `strict` are given per call. Rate limits: a key and model that just
answered 429 cools down, and a repeated prompt is answered from memory (`limits.py`).
"""

import asyncio
import json

import httpx
import structlog

from lawtion.providers import http, limits
from lawtion.providers.base import KeyNotSetError, ProviderError, RateLimitedError

log = structlog.get_logger()

DEFAULT_COOLDOWN_S = 20.0

BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "sarvam": "https://api.sarvam.ai/v1",
    "groq": "https://api.groq.com/openai/v1",
}


class OpenAICompatLlm:
    def __init__(
        self,
        *,
        name: str,
        api_key: str,
        model: str,
        base_url: str | None = None,
        timeout: float = 8.0,
        temperature: float = 0.0,
        extra: dict[str, object] | None = None,
        max_retry_wait: float = 3.0,
        cooldown_s: float = DEFAULT_COOLDOWN_S,
        cache_s: float = 0.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self._key = api_key
        self._url = (base_url or BASE_URLS[name]).rstrip("/") + "/chat/completions"
        self._timeout = timeout
        self._temperature = temperature
        self._extra = extra or {}  # provider-specific body fields, e.g. reasoning_effort
        self._max_retry_wait = max_retry_wait
        self._cooldown_s = cooldown_s
        self._cache_s = cache_s
        self._slot = limits.slot(name, model, api_key)
        self._transport = transport

    @staticmethod
    def _asked_wait(res: httpx.Response) -> float | None:
        """The vendor's retry-after in seconds, if it gave a readable one."""
        try:
            return max(0.0, float(res.headers.get("retry-after", "")))
        except ValueError:
            return None

    def _retry_after(self, res: httpx.Response) -> float | None:
        """Seconds to wait before one retry of a 429, or None to fail now (and let the rules
        stand). Free tiers limit tokens per minute; a short wait often clears a burst, but a
        lawyer shouldn't wait on a daily limit, so anything longer than `max_retry_wait` fails."""
        if res.status_code != 429:
            return None
        wait = self._asked_wait(res)
        if wait is None and "retry-after" not in res.headers:
            wait = 1.0
        if wait is None:
            return None
        return wait if wait <= self._max_retry_wait else None

    def _rate_limited(self, res: httpx.Response) -> RateLimitedError:
        """Cool this key and model down, so the next requests skip it at once."""
        seconds = limits.cool(self._slot, self._asked_wait(res), self._cooldown_s)
        log.warning("llm_rate_limited", provider=self.name, model=self.model, cool_s=seconds)
        return RateLimitedError(f"{self.name} rate-limited")

    def _supports_strict(self) -> bool:
        """Only where the vendor documents strict mode. Gemini and Sarvam don't, and Groq
        does for gpt-oss: asking elsewhere risks a refused request."""
        return self.name == "openai" or (self.name == "groq" and "gpt-oss" in self.model)

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, object],
        name: str = "hearing_extraction",
        strict: bool = False,
    ) -> str:
        body: dict[str, object] = {
            **self._extra,
            "model": self.model,
            "temperature": self._temperature,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": name,
                    "schema": schema,
                    "strict": strict and self._supports_strict(),
                },
            },
        }
        if limits.cooling_for(self._slot) > 0:
            raise RateLimitedError(f"{self.name} rate-limited, cooling down")
        key = limits.cache_key(self._slot, json.dumps(body, sort_keys=True))
        if (hit := limits.cached(key)) is not None:
            return hit
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            async with http.client(self.name, transport=self._transport) as client:

                async def post() -> httpx.Response:
                    return await client.post(
                        self._url, json=body, headers=headers, timeout=self._timeout
                    )

                res = await post()
                wait = self._retry_after(res)
                if wait is not None:
                    await asyncio.sleep(wait)
                    res = await post()
            if res.status_code == 401:
                raise KeyNotSetError(f"{self.name} rejected the key")
            if res.status_code == 429:
                raise self._rate_limited(res)
            res.raise_for_status()
            content = res.json()["choices"][0]["message"]["content"]
        except httpx.HTTPStatusError as e:  # the status only: a body may echo the prompt
            raise ProviderError(
                f"{self.name} chat call failed: HTTP {e.response.status_code}"
            ) from e
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            raise ProviderError(f"{self.name} chat call failed: {type(e).__name__}") from e
        if not isinstance(content, str) or not content.strip():
            raise ProviderError(f"{self.name} returned no content")
        limits.remember(key, content, self._cache_s)
        return content
