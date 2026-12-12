# Providers

One adapter per vendor, behind the interfaces in `base.py`. Settings choose which one runs;
nothing outside `factory.py` names a vendor. A missing key, missing model or failed call is
never a crash: the caller falls back to the zero-key path.

## `StreamingSttProvider` (the live mic)

```python
async with provider.open(language, keyterms=names) as session:
    await session.send(frame)  # ~100 ms of 16 kHz mono Int16 PCM, many times
    await session.finish()  # no more audio
    async for event in session.events():  # read alongside sending, not after it
        ...  # SttEvent(text, committed)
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
when one fails, so an adapter doesn't retry by itself. A socket that doesn't open is a
`ConnectError`, which the relay tries once more if it failed quickly.

## The contract test

`tests/test_stt_contract.py` runs the rules above against a fake socket. Each vendor has a
`Wire` class there: how that vendor writes audio, partials, committed text, errors and
keyterms. The tests are the same for every vendor.

```powershell
uv run pytest tests/test_stt_contract.py -v
```

### Trying ElevenLabs (`elevenlabs.py`) on a real voice

The adapter passes the contract test on a fake socket written from the official SDK. If the
real socket differs, fix `ElevenLabsWire` and the adapter together. To try it, in `.env` set
`LAWTION_ELEVENLABS_API_KEY` (the key needs the Speech to Text permission),
`LAWTION_ELEVENLABS_STT_MODEL=scribe_v3_live` and e.g. `LAWTION_STT_ROUTE=ta_en:elevenlabs`.
`GET /api/capabilities` shows which engine serves each language.

To compare engines on the same recordings without the app, stream them through the same
session interface the mic uses:

```
cd server && uv run lawtion-stt-probe clip.m4a --engine elevenlabs --lang ta_en \
    --keyterms "Murugan,Selvam" --expect "what was said" --out runs.jsonl
```

It prints the words as they arrive, the final transcript and its Latin view, the card the one
mic would open, and how long the last words took after the end of speech (the < 1 s target).
`--engine sarvam` or `groq` runs the same clip on another engine. Non-WAV files go through
ffmpeg. Keep recordings outside the repo and fictional; never commit them.

## Adding another vendor

One adapter file, one line in `factory.stt_engine`, its key and model in `config.py` and
`.env.example`, its name in `STREAMING_STT`, and a `Wire` in the contract test.

## LLMs

`openai_compat.py` is the one chat client (OpenAI, Gemini, Groq, Sarvam). The schema name and
`strict` are given per call; `strict` is sent only where the vendor documents it. `get_llm`
is for work that can wait (hearing extraction, translation); `get_live_llm` is for the mic:
main and backup together answer within `LAWTION_LLM_TIMEOUT_S`, or the rules result stands.
