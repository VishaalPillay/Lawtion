# Audio capture (workstream A)

Planned (docs/ARCHITECTURE.md section 3, "Voice pipeline"):

- `getUserMedia` -> `AudioWorklet` that resamples to 16 kHz mono PCM and emits a level meter
- stream PCM frames over `WS /ws/stt` (server relays to Sarvam realtime)
- fallback: upload the same audio to `POST /api/stt` if the stream fails
- no key: Web Speech API (`webkitSpeechRecognition`) where available, else the typing fallback
- iOS: resume the `AudioContext` inside the tap handler, acquire the mic on tap and release
  it after, and never do a full page reload (it drops the mic permission in standalone mode)
