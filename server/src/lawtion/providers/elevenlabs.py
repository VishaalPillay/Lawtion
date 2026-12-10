"""ElevenLabs Scribe v3 Live: a STUB. `tests/test_stt_contract.py` already holds the fake
socket it must pass; `providers/README.md` says how to finish it.

TODO (checked on the API reference, 2026-12-10; recheck before coding):
- Socket `wss://api.elevenlabs.io/v1/speech-to-text/realtime`, header `xi-api-key`.
- Query: `model_id` (LAWTION_ELEVENLABS_STT_MODEL, e.g. `scribe_v3_live`; the vendor's
  default is the older `scribe_v2_realtime`), `audio_format=pcm_16000`, `language_code`
  (ISO 639: en, hi, ta; for ta_en and hi_en try the Indian language, with
  `secondary_languages=en`), `commit_strategy=vad` (the default is `manual`), `no_verbatim`,
  `keyterms` (repeated). Keep `enable_logging` as it is: turning it off is enterprise only.
- Send `{"message_type": "input_audio_chunk", "audio_base_64": ..., "commit": false,
  "sample_rate": 16000}`. There is no end message: `finish()` sends a chunk with
  `"commit": true`, and the adapter ends `events()` itself after that commit's
  `committed_transcript`. Check on the real socket whether the commit chunk may be empty.
- Receive `session_started`, `partial_transcript{text}`, `committed_transcript{text}`.
  Errors are their own message types (`auth_error` -> `KeyNotSetError`; `quota_exceeded`,
  `rate_limited`, `input_error`, `error` and the rest -> `ProviderError`).
- Keyterm limits are not stated on the reference page. Find them before trusting
  `KEYTERMS_MAX` and `KEYTERM_CHARS` below.
"""

from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager

from lawtion.domain.schemas import InputLanguage
from lawtion.providers.base import SttSession
from lawtion.providers.sarvam import Connect, websocket_connect

REALTIME_WS = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
KEYTERMS_MAX, KEYTERM_CHARS = 100, 50  # unverified: see above


class ElevenLabsStreamingStt:
    name = "elevenlabs"
    # Routing and /api/capabilities skip it until this is True.
    ready = False

    def __init__(
        self, api_key: str, *, model: str | None = None, connect: Connect = websocket_connect
    ) -> None:
        self._key, self._model, self._connect = api_key, model, connect

    def open(
        self, language: InputLanguage, *, keyterms: Sequence[str] = ()
    ) -> AbstractAsyncContextManager[SttSession]:
        raise NotImplementedError("ElevenLabs Scribe adapter: see the TODOs in this module")
