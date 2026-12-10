"""One client for every OpenAI-compatible chat API: OpenAI, Gemini, Sarvam-105B and Groq.

All accept `POST {base}/chat/completions` with `response_format: json_schema`
(Gemini via its OpenAI-compatible endpoint). Plain httpx, so there is no SDK per vendor.
The schema's name and `strict` are given per call.
"""

import asyncio

import httpx

from lawtion.providers import http
from lawtion.providers.base import KeyNotSetError, ProviderError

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
        self._transport = transport

    def _retry_after(self, res: httpx.Response) -> float | None:
        """Seconds to wait before one retry of a 429, or None to fail now (and let the rules
        stand). Free tiers limit tokens per minute; a short wait often clears a burst, but a
        lawyer shouldn't wait on a daily limit, so anything longer than `max_retry_wait` fails."""
        if res.status_code != 429:
            return None
        raw = res.headers.get("retry-after", "1")
        try:
            wait = max(0.0, float(raw))
        except ValueError:
            return None
        return wait if wait <= self._max_retry_wait else None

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
            res.raise_for_status()
            content = res.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            raise ProviderError(f"{self.name} chat call failed: {type(e).__name__}") from e
        if not isinstance(content, str) or not content.strip():
            raise ProviderError(f"{self.name} returned no content")
        return content
