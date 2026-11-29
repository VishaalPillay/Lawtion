"""One client for every OpenAI-compatible chat API: OpenAI, Gemini, and Sarvam-105B.

All three accept `POST {base}/chat/completions` with `response_format: json_schema`
(Gemini via its OpenAI-compatible endpoint). Plain httpx, so there is no SDK per vendor.
"""

import httpx

from lawtion.providers.base import ProviderError

BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "sarvam": "https://api.sarvam.ai/v1",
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
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self._key = api_key
        self._url = (base_url or BASE_URLS[name]).rstrip("/") + "/chat/completions"
        self._timeout = timeout
        self._transport = transport

    async def complete_json(self, *, system: str, user: str, schema: dict[str, object]) -> str:
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "hearing_extraction", "schema": schema, "strict": False},
            },
        }
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                res = await client.post(self._url, json=body, headers=headers)
            res.raise_for_status()
            content = res.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            raise ProviderError(f"{self.name} chat call failed: {type(e).__name__}") from e
        if not isinstance(content, str) or not content.strip():
            raise ProviderError(f"{self.name} returned no content")
        return content
