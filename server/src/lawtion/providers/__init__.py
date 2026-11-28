"""AI provider adapters behind interfaces, selected by env.

Interfaces to add as workstream B builds them: `SttProvider`, `LlmProvider`,
`Translator`, `TtsProvider`. Add SDKs (sarvamai, pydantic-ai, ...) with `uv add`
when the adapter that needs them lands.
"""
