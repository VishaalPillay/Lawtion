"""AI provider adapters behind interfaces (`base.py`), selected by env (`factory.py`).

- `openai_compat.py`: LLM extraction on OpenAI, Gemini or Sarvam-105B (one httpx client)
- `sarvam.py`: Sarvam STT (batch + realtime relay) and translation
Every adapter raises `ProviderError` on failure; callers fall back to the zero-key path.
"""
