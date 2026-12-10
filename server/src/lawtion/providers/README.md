# Providers

One adapter per vendor, behind the interfaces in `base.py`. Settings choose which one runs;
nothing outside `factory.py` names a vendor. A missing key, missing model or failed call is
never a crash: the caller falls back to the zero-key path.

## `StreamingSttProvider` (the live mic)

```python
async with provider.open(language, keyterms=names) as session:
    await session.send(frame)          # ~100 ms of 16 kHz mono Int16 PCM, many times
    await session.finish()             # no more audio
    async for event in session.events():   # read alongside sending, not after it
        ...                            # SttEvent(text, committed)
```

| Rule | Meaning |
|---|---|
| Events | `committed=False` is the current stretch of speech so far (the next one replaces it); `committed=True` is final. `Transcript` joins them |
| End | `events()` ends normally **only after** `finish()`. If the vendor sends nothing that says "done", the adapter ends it itself |
| Errors | Anything wrong is a `ProviderError`; a rejected or missing key is `KeyNotSetError`. Messages are logged, so they carry error types and codes, never words, names or keys |
| Consent | The route checks the workspace's AI consent before opening. Adapters don't |
| Keyterms | Most useful first. Trim with `trim_keyterms` to the vendor's limits |
| Close | Leaving the `async with` closes the connection, whatever happened |
| Language | All five `InputLanguage` values need a session |

The relay (`speech/relay.py`) tries engines in order and replays the audio to the next one
when one fails, so an adapter doesn't retry by itself.

## The contract test

`tests/test_stt_contract.py` runs the rules above against a fake socket. Each vendor has a
`Wire` class there: how that vendor writes audio, partials, committed text, errors and
keyterms. The tests are the same for every vendor.

```powershell
uv run pytest tests/test_stt_contract.py -v
```

### Finishing ElevenLabs (`elevenlabs.py`)

The stub, its registry entry, its settings and `ElevenLabsWire` already exist. The tests for
it are marked "expected to fail" (strict), so they flag themselves once it works.

1. Read the TODOs at the top of `elevenlabs.py`, then check them against the current API
   reference. `ElevenLabsWire` was written from the reference, not from a real socket: if the
   vendor differs, fix the wire and the adapter together.
2. Write `open()` and its session. `SarvamStreamingStt` in `sarvam.py` is the model; take the
   socket through the `connect` argument so the test can fake it.
3. Set `ready = True` and remove the `xfail` mark in the test.
4. Try it for real: in `.env` set `LAWTION_ELEVENLABS_API_KEY`,
   `LAWTION_ELEVENLABS_STT_MODEL=scribe_v3_live` and e.g.
   `LAWTION_STT_ROUTE=ta_en:elevenlabs`. `GET /api/capabilities` shows which engine serves
   each language.

## Adding another vendor

One adapter file, one line in `factory.stt_engine`, its key and model in `config.py` and
`.env.example`, its name in `STREAMING_STT`, and a `Wire` in the contract test.

## LLMs

`openai_compat.py` is the one chat client (OpenAI, Gemini, Groq, Sarvam). The schema name and
`strict` are given per call; `strict` is sent only where the vendor documents it. `get_llm`
is for work that can wait (hearing extraction, translation); `get_live_llm` is for the mic:
main and backup together answer within `LAWTION_LLM_TIMEOUT_S`, or the rules result stands.
