# LAWTION: Architecture & Product Design

> Status: **v1, approved 2026-11-28.** This is the source of truth for the stack and design decisions. Change it by PR, and record each change in the decision log at the bottom.

## Context

LAWTION is a voice-first court diary for district-court lawyers in India (Scaler × Wispr "India Runs on Voice", Round 2). After a hearing, the lawyer speaks for about 10 seconds. LAWTION pulls out a structured diary entry (outcome, next date, purpose, directions, tasks with owners), the lawyer confirms it by voice or tap, it is saved, and LAWTION drafts a client update in the client's language (Tamil first, then Hindi and English) that the lawyer shares on WhatsApp. Nothing is saved or sent without the lawyer's confirmation.

Constraints:
- Mobile-only PWA, with Android and iOS treated equally.
- Hackathon repo rules: `docker compose up` serves the app on port 3000, it starts with no `.env`, and the core flow works with zero API keys.
- Available AI providers: Sarvam, OpenAI, Gemini.

## 1. Key research findings that shape the design

| Finding | Design consequence |
|---|---|
| Web Speech API is server-based on Chrome, missing in Firefox, and **unreliable in iOS installed (standalone) PWAs** | It can't be the main speech engine if iOS gets equal treatment. It stays as the **zero-key fallback** only |
| iOS standalone `getUserMedia` and MediaRecorder still have open WebKit bugs in 2026 (re-prompts on route change, audio-only NotAllowedError) | Capture audio ourselves with **getUserMedia → AudioWorklet (PCM 16 kHz)**. Keep a single SPA with no full reloads, acquire the mic on tap and release it after. Test on real devices from day one. Offer an "open in Safari" escape hatch |
| **Sarvam saaras realtime STT** (`wss://api.sarvam.ai/speech-to-text-realtime/ws`) supports en-IN and ta-IN with partial results, VAD, and `codemix`/`translit` modes. It needs raw PCM | Sarvam is the **primary STT**, relayed through our backend so the key never reaches the browser. Tanglish via codemix becomes realistic |
| Sarvam Translate is about ₹2 per 1K characters, Indic-specialised and India-hosted. Bulbul TTS is about ₹2–3 per 1K characters | Sarvam is the **primary translator** for client messages and the optional natural Tamil voice for the briefing. India hosting helps with DPDP and confidentiality |
| OpenAI (gpt-transcribe, structured outputs), Gemini (3.5 Transcribe, JSON-schema output) and Sarvam-105B (OpenAI-compatible, `json_schema`) all support structured extraction | Use a **provider-agnostic LLM layer**. Pick the default model from **our own eval set**, not vendor claims. Model IDs live in env vars and are never hardcoded |
| Wispr Flow has no verified public API | Don't depend on it |
| vite-plugin-pwa is the standard for Vite apps. Neither it nor Serwist handles offline writes | Use vite-plugin-pwa (injectManifest), plus Dexie (IndexedDB) for an **offline outbox** |

---

## 2. Final tech stack

### Frontend: `web/` (mobile-only PWA)
- **React 19 + Vite + TypeScript (strict)**, built by **pnpm**
- **Tailwind CSS v4 + shadcn/ui** (Radix primitives, accessible, we own the code)
- **TanStack Router** for type-safe routes, and **TanStack Query** for server state, persisted to IndexedDB so the diary can be read offline
- **Zustand** for the capture flow as an explicit state machine: `idle → listening → processing → review → correcting → saving → share`
- **Dexie** for the IndexedDB outbox, which holds recordings and typed notes made offline
- **vite-plugin-pwa** (injectManifest, Workbox) for the app-shell cache, manifest, app shortcut and update prompt
- **openapi-typescript + openapi-fetch** for a typed API client generated from FastAPI's OpenAPI. This is the one source of truth for the contract
- Audio: a custom **AudioWorklet** (resamples to 16 kHz PCM and computes the level meter), plus WebSocket streaming. Web Speech API is the no-key fallback
- **date-fns** for dates. Self-hosted **Inter + Noto Sans Tamil + Noto Sans Devanagari** fonts (subsetted)
- Quality: **Biome** (lint and format), **Vitest + Testing Library**, **Playwright** with Pixel 7 and iPhone (WebKit) profiles and a fake mic audio file

### Backend: `server/` (Python)
- **Python 3.13, uv** for packaging, **FastAPI**, **Pydantic v2**, **pydantic-settings**
- **SQLAlchemy 2.0 (async) + asyncpg + Alembic** for migrations
- **Postgres 17** with the **pg_trgm** extension for fuzzy party and case-number matching. Full-text search on transcripts comes later (R3 voice search)
- Extraction: **dateparser** plus custom Indian court-phrase rules ("posted to", "stood over to", "call on", "reserved for orders"), and **rapidfuzz** for matching
- LLM layer: **PydanticAI**, one Pydantic schema → structured output on OpenAI, Gemini, or Sarvam (OpenAI-compatible)
- Speech and translation: the **sarvamai** SDK and httpx. The `/ws/stt` WebSocket relays to Sarvam realtime
- Messages: **Jinja2** templates per language and **Babel** for Tamil/Hindi date and month formatting
- **structlog** for JSON logs with no PII. Optional Sentry, enabled only when a DSN is set
- Quality: **Ruff, pyright, pytest + pytest-asyncio**, with Postgres as a CI service

### Infra
- **One app image** (multi-stage Dockerfile): Node builds the SPA, and the Python image serves it. FastAPI serves `/` (SPA), `/api/*` and `/ws/*` on **port 3000**. One origin means no CORS and keeps the PWA scope simple
- **docker-compose.yml**: `app` + `db` (postgres:17). Defaults are built in, so it runs with no `.env`. Migrations and the seed run on start
- **Hosted:** **Railway** (Docker deploy + managed Postgres + WebSockets + HTTPS). Use the region closest to India and keep the config portable to Fly.io
- **Phone testing in dev:** Vite on 5173 proxies to uvicorn on 8000. A `cloudflared` quick tunnel gives real HTTPS so the mic works on both iOS and Android
- **GitHub Actions CI:** Biome, tsc, Vitest, Ruff, pyright, pytest, the eval (rules only, no keys), a check that the OpenAPI types are up to date, and a Docker build

---

## 3. System architecture

```
PHONE (PWA, Android + iOS)
 ├─ Capture: getUserMedia → AudioWorklet (16k PCM) ──WS /ws/stt──┐
 │            └─ no key: Web Speech API (en-IN / ta-IN) → text    │
 │            └─ offline: WAV/text → Dexie outbox → sync later    │
 ├─ Confirm card (fields + flags + transcript)                    │
 ├─ Diary / Cases / Tasks / Briefing (TanStack Query, cached)     │
 └─ Share: wa.me deep link / Web Share API (never auto-sent)      │
                                                                  ▼
SERVER (FastAPI, :3000)
 ├─ speech/      STT providers: Sarvam realtime | Sarvam batch | OpenAI | Gemini
 ├─ extraction/  rules (always) + LLM (if key) → merge → grounding check
 ├─ matching/    case number normalise + party fuzzy (pg_trgm/rapidfuzz)
 ├─ corrections/ rule grammar → LLM fallback → JSON-patch on draft (P1)
 ├─ messaging/   facts → template (ta/hi/en) → Sarvam translate (if key) → gloss
 ├─ briefing/    upcoming hearings grouped by court hall
 ├─ providers/   registry: reads env, exposes /api/capabilities ("key not set")
 └─ db/          Postgres (workspaces, clients, cases, hearings, tasks, messages)
```

### Core principles
1. **Never invent anything.** Every extracted field is a `Field[T] = {value, status: ok|inferred|ambiguous|missing, evidence: transcript span, note}`. A **grounding check** rejects any LLM date, party or direction that doesn't trace back to the transcript, and marks it ambiguous instead.
2. **Rules always run, and the LLM adds to them.** The rule extractor gives a usable result with zero keys. When a key is set, the LLM result is merged field by field. If the two disagree, the field is flagged instead of one silently winning.
3. **Nothing is persisted before confirmation.** Extraction and correction are stateless and return a `HearingDraft`. Only `POST /api/hearings` writes to the database, and it stores the correction history for audit.
4. **Dates are dangerous.** The full date is always shown with the weekday and year. If the year is inferred, the field is `inferred` and highlighted. Confirmation is blocked while `next_date` is ambiguous, unless the outcome is disposed or reserved.
5. **Providers sit behind interfaces** (`SttProvider`, `LlmProvider`, `Translator`, `TtsProvider`) and are chosen by env. Swapping vendors means no code changes.

### Voice pipeline (capture → transcript)
- When Sarvam is configured, the browser streams PCM over `/ws/stt`. The server relays it to Sarvam realtime (en-IN, ta-IN, or codemix), and live partial transcripts are drawn on screen. If the stream fails, the same audio is uploaded to the batch STT endpoint.
- With no key, it uses Web Speech API where available (Android Chrome, the iOS Safari tab). Otherwise the typing fallback appears, and it is always reachable.
- Offline, audio is recorded locally and placed in the outbox, which is processed on the `online` event or when the app is next opened. iOS has no Background Sync, so the app syncs on open everywhere.

### Client message pipeline
1. Build canonical facts **only from confirmed fields**: outcome, next date, purpose, and client-owned tasks.
2. Render a checked template in the target language. Babel formats the dates (for example "15 ஜனவரி 2027").
3. Free-text client tasks: with a Sarvam key, translate them. With no key, use a phrase lexicon for common items (documents, receipts, ID proof, appear in person, fees). Anything else stays in English and is flagged.
4. Show the regional text with an English gloss below it (as in PDF Figure 5). A validator checks that the date and names in the output match the facts.
5. The lawyer edits it if needed, then taps "Share on WhatsApp", which opens `wa.me/<E.164>?text=…` or the Web Share API sheet. It is never sent automatically.

---

## 4. Data model (Postgres)

Every row carries `workspace_id`. This gives multi-tenancy from day one and is ready for the R3 shared chamber diary.

- **workspace**: id, kind (`demo` | `real`), name, created_at, ai_consent (bool)
- **client**: id, workspace_id, name, phone_e164, preferred_language (`ta` | `hi` | `en`)
- **case**: id, workspace_id, case_number, case_number_norm (trgm index), petitioner, respondent, title, category, court_name, court_hall, client_id, status
- **hearing_entry**: id, case_id, hearing_date, outcome (`adjourned` | `heard` | `order_reserved` | `disposed`), next_date, next_purpose, directions (text[]), raw_transcript, input_language, stt_provider, extraction_source (`rules` | `llm` | `merged`), corrections (jsonb audit), confirmed_at
- **task**: id, case_id, hearing_entry_id, owner (`lawyer` | `client` | `opposite_party`), description, due_before, status (`open` | `done`)
- **client_message**: id, hearing_entry_id, language, body, gloss_en, source (`template` | `translated`), shared_at

Audio is **not stored** by default; only the transcript is kept.

## 5. API surface (FastAPI → OpenAPI → generated TS client)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/session/demo` | Creates a sandboxed demo workspace seeded with fictional cases (httpOnly cookie). This is how judges try the hosted URL |
| GET | `/api/capabilities` | Which providers are configured, so the UI can show "key not set" |
| WS | `/ws/stt?lang=` | Streaming STT relay (partial and final events) |
| POST | `/api/stt` | Batch audio → transcript (fallback path and offline outbox) |
| POST | `/api/drafts/extract` | `{transcript, lang, today, case_id?}` → `HearingDraft` (fields + case_match candidates) |
| POST | `/api/drafts/correct` | `{draft, utterance}` → updated draft + changed fields (P1) |
| POST | `/api/hearings` | Confirm and save (the only write in the core flow) |
| POST | `/api/hearings/{id}/message` | Draft a client message in a language |
| GET | `/api/cases`, `/api/cases/{id}`, POST `/api/cases` | Case list and search, history, quick add |
| GET | `/api/tasks`, PATCH `/api/tasks/{id}` | Pending tasks |
| GET | `/api/briefing?date=` | "What do I have tomorrow?" (P2) |
| DELETE | `/api/workspace` | Delete all my data (DPDP) |

Auth for Round 2: anonymous demo workspaces via a session cookie. Real sign-in (Google or phone OTP) comes in R3. The schema already supports it.

---

## 6. Product design (UX)

### Information architecture (bottom nav, one-thumb)
**Today** · **Cases** · **[ ● Mic ]** (large centre button, always reachable) · **Tasks** · **Settings**

### Screens
1. **Today (home):** hearings today and tomorrow grouped by court hall, open tasks, an outbox banner ("2 updates waiting to sync"), and a big mic button.
2. **Capture:** full-screen listening state with a live level meter, live transcript, language chip (EN / தமிழ் / Tanglish), and a "Type instead" link. Tap to stop, or stop automatically on silence (VAD).
3. **Confirm card:** matched case at the top (or a "Which case?" picker when ambiguous), then outcome, next date (weekday and year), purpose, directions, and tasks grouped by owner. Amber means inferred or ambiguous; red means missing. Tap any field to edit it, or hold the mic and say "change the date to 15 January". The transcript can be expanded. Primary action: **Confirm & save**.
4. **Client update:** recipient and preferred language, the regional message with an English gloss and an edit button, and **Share on WhatsApp** with a "Never sent automatically" note.
5. **Case detail:** a timeline of past hearings plus pending tasks.
6. **Briefing (P2):** a list with a "Read aloud" button (browser TTS, or Sarvam Bulbul for natural Tamil).
7. **Settings:** default input language, AI consent toggle, capability status, delete my data, and install instructions (an iOS sheet; the Android install prompt).

### Interaction rules for the corridor
- Touch targets ≥ 48 px. The primary actions sit in the bottom third of the screen.
- High-contrast palette for sunlight. Haptic tick on start and stop (Android `navigator.vibrate`).
- Two taps from the home screen to recording. The **PWA app shortcut** "Record hearing" opens straight into capture when the user long-presses the app icon.
- Every voice action has a tap equivalent, and every AI value can be edited.
- Performance budgets:
  - ≤ 170 KB gzipped JS before the first interaction
  - mic live ≤ 300 ms after tap
  - extraction ≤ 200 ms with rules and ≤ 2.5 s p95 with the LLM
  - mic tap → confirmed in **about 20 s**
- Visual system taken from the concept deck: navy (primary), gold (accent and mic), cream (surfaces), teal-green (share/success), red only for errors. Inter for UI text and Noto for Indic scripts.

### PWA specifics
- Manifest with maskable icons, `display: standalone`, navy theme, and a shortcut to `/capture`. Apple touch icons and splash screens.
- Update-available toast. A custom install prompt (Android) and an iOS "Add to Home Screen" guide.
- iOS hardening:
  - resume the AudioContext on the user gesture
  - no full page reloads, so mic permission persists
  - feature-detect, then degrade to batch upload or typing
  - a real-device test matrix (iOS 26/27 in the Safari tab and standalone; Android 14–16 in Chrome)

---

## 7. Accuracy: the eval harness
- `fixtures/eval/`: 20+ hearing updates. Each holds a transcript, an optional `.wav` recorded by the team (accents, corridor noise, Tanglish) and the expected fields.
- `uv run lawtion-eval` reports, per field, the same metrics as PDF section 13: next-date accuracy, outcome accuracy, task-owner accuracy, and corrections needed.
- It runs with rules only in CI. With keys, it **benchmarks providers side by side** (Sarvam vs OpenAI vs Gemini for STT and extraction) so the defaults are picked on evidence.

## 8. Privacy and safety (DPDP Act 2023)
- Fictional seed data only for the demo.
- Explicit consent before any data reaches an AI provider. Sarvam (India-hosted) is preferred.
- No audio stored, no PII in logs, and a one-tap delete of the whole workspace.
- Hard product guardrails, from PDF section 08:
  - no legal advice
  - no invented orders
  - nothing sent automatically
  - these guardrails are also written into `CLAUDE.md` so every teammate's Claude respects them.

## 9. Target repo layout

```
lawtion/
├─ web/                     React PWA
│  └─ src/{routes, features/{capture,confirm,diary,cases,tasks,briefing,messages,settings},
│          lib/{api(generated),audio(worklet,ws),offline(dexie),pwa}, components/ui}
├─ server/                  FastAPI (uv)
│  └─ src/lawtion/{api, domain, extraction/{rules,llm,merge,grounding}, matching,
│                  corrections, messaging/templates/{ta,hi,en}, speech, providers,
│                  briefing, db/{models,migrations}, eval}
│  └─ tests/
├─ fixtures/{eval, seed}
├─ docs/{ARCHITECTURE.md, adr/}
├─ Dockerfile · docker-compose.yml · .env.example · CLAUDE.md
└─ .github/workflows/ci.yml
```

### Workstreams
- **A: Voice and PWA client:** capture, confirm card, diary UI, offline outbox, PWA install
- **B: Intelligence:** extraction, grounding, matching, corrections, messaging, providers, eval
- **C: Platform:** FastAPI app, DB and migrations, sessions, Docker, CI, Railway deploy

The contract between them is the OpenAPI schema and the `HearingDraft` model.

---

## Decision log

| # | Date | Decision | Why | Alternatives considered |
|---|---|---|---|---|
| D1 | 2026-11-28 | Python FastAPI backend | Team chose it. It's strong for parsing and NLP, and leaves a path to self-hosted Indic models | Full-stack TypeScript (Hono), which would allow shared Zod schemas |
| D2 | 2026-11-28 | Postgres 17 | Hosted demo, the R3 shared chamber diary, pg_trgm fuzzy matching, and full-text search on transcripts | SQLite (single writer, needs a volume when hosted) |
| D3 | 2026-11-28 | Sarvam as primary STT, translation and TTS | Indic-specialised, codemix (Tanglish), India-hosted (DPDP), low cost | OpenAI / Gemini, kept as configurable alternates |
| D4 | 2026-11-28 | Own audio capture (AudioWorklet → WS relay); Web Speech API only as the no-key fallback | Web Speech API is unreliable in iOS standalone PWAs and we treat iOS equally | Web Speech API as primary |
| D5 | 2026-11-28 | Rules-first extraction, LLM merged with a grounding check | Zero-key rule, and "never invent" | LLM-only extraction |
| D6 | 2026-11-28 | One Docker image serving SPA + API on :3000 | Single origin (no CORS), one deploy target | Separate nginx + API containers |
| D7 | 2026-11-28 | Default LLM/STT models chosen from our eval set; model IDs in env | Evidence over vendor claims; no lock-in | Hardcoded vendor choice |
| D8 | 2026-11-29 | TypeScript 6.x, not 7 | TS 7 (native Go compiler) has no JS API, which breaks openapi-typescript | TS 7 |
| D9 | 2026-11-29 | Node 24 LTS in CI and Docker; pnpm 12 | jsdom and undici need Node ≥ 22.22 | Node 22 |
| D10 | 2026-11-29 | `LAWTION_` env prefix; also accept a bare `DATABASE_URL`; host port overridable with `LAWTION_PORT` | Avoids name clashes; Railway injects `DATABASE_URL`; port 3000 is often busy on dev machines | Unprefixed env |

## Sources
- Sarvam realtime STT: https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-api · https://docs.sarvam.ai/api-reference/speech-to-text/transcribe/realtime/ws
- Sarvam pricing: https://sarvam.ai/api-pricing · Sarvam chat/structured output: https://docs.sarvam.ai/api/chat-completion/overview
- Web Speech API support: https://textintoaudio.com/browser-support · https://bugs.webkit.org/show_bug.cgi?id=225298
- iOS PWA mic issues: https://bugs.webkit.org/show_bug.cgi?id=319706 · https://developer.apple.com/forums/thread/797987 · https://firt.dev/notes/pwa-ios/
- Gemini audio/transcribe: https://ai.google.dev/gemini-api/docs/transcribe · https://ai.google.dev/gemini-api/docs/models/gemini-3.5-transcribe
- OpenAI speech models: https://developers.openai.com/api/docs/models/gpt-live-transcribe · https://costgoat.com/pricing/openai-transcription
- PWA tooling: https://blog.logrocket.com/nextjs-16-pwa-offline-support/ · https://tooling-2ry.pages.dev/docs/categories/pwa/
- Wispr (no public API verified): https://techcrunch.com/2026/05/09/voice-ai-in-india-is-hard-wispr-flow-is-betting-on-it-anyway/
