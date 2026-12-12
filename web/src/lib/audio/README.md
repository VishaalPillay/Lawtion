# Audio capture (workstream A)

How the app listens (docs/ARCHITECTURE.md §7, "The mic pipeline: speech to text"). Entry point: `speech.ts`.

| Engine    | When                                       | Pieces                                                                                               |
| --------- | ------------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| `stream`  | `/api/capabilities` says STT is configured | `mic.ts` (getUserMedia → `pcm-worklet.ts`, 16 kHz Int16 PCM + level) → `sttSocket.ts` (`WS /ws/stt`) |
| `browser` | no STT key, but the browser has Web Speech | `webSpeech.ts` (`SpeechRecognition` / `webkitSpeechRecognition`)                                     |
| `none`    | neither                                    | Capture goes straight to typing                                                                      |

`autoStop.ts` ends a recording after a 4 s pause following speech, after 10 s with no speech,
or at 2 minutes; a mic level of 0.1 or more counts as speech, so a soft voice in a corridor
keeps it going. Typing is always one tap away on every screen.

## iOS rules (keep these)

- Call `startListening` synchronously in the tap handler: the AudioContext is created and the
  recognizer started inside the user gesture, before any `await`.
- Hold the mic only while recording. `Mic.stop()` stops the tracks and closes the context.
- Never do a full page reload: it drops the mic permission in standalone mode.
- The worklet output goes through a muted gain to the destination so every browser keeps
  pulling it; nothing is played back.

## `WS /ws/stt` protocol (server: `server/src/lawtion/api/stt.py`, `speech/relay.py`)

```
connect   /ws/stt?lang=en|ta|ta_en|hi|hi_en&sample_rate=16000   (or en-IN|ta-IN|codemix)
client →  binary: Int16 little-endian mono PCM, 16 kHz, 100 ms (1,600 samples) per frame
client →  text:   {"type":"stop"} when the lawyer stops; no more audio after it
server →  text:   {"type":"partial","text":"…"}   the whole transcript so far, any number of times
server →  text:   {"type":"final","text":"…"}     exactly once
server →  text:   {"type":"understood","result":…}  input-language values only: what the words
                  meant, from rules (the POST /api/understand body), right after the final
server →  text:   {"type":"patch","changed":…,"result":…}  at most once, if the AI check changed it
server →  text:   {"type":"error","message":"…"}  then close
```

The one mic (`VoiceCapture`) connects with an input language (`startListening(…, { understand:
true })`) and keeps the socket open after the final: `onEnd` carries an `Understanding`
(`first`: the rules reading, `last`: after the AI check). If no `understood` comes within 3 s
the page asks `POST /api/understand` instead; a patch is waited for up to 5 s. Voice fixes on
the confirm card use the older values, so the server doesn't read words it would throw away.

The client queues audio until the socket opens and keeps the last partial if the final never
arrives (10 s timeout). If the stream fails before any words come back (the relay isn't there,
or it drops), the recording carries on with the `browser` engine and the screen says so
(`onPhoneRecognizer`), as words said before the switch are lost. The next tap tries the stream
again. It reports a network error only when nothing was heard and there is no browser
recognizer, or the lawyer had already stopped. On iOS the recognizer may refuse to start
outside the tap; the next tap then uses it directly, and the one after tries the stream
(not yet checked on a device).

Not built yet: `POST /api/stt` batch fallback (needs the endpoint) and recording into the
offline outbox (M4).
