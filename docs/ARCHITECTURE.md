# LAWTION: Architecture & Product Design

> Status: **v1, approved 2026-11-28.** This is the source of truth for the stack and design decisions. Change it by PR, and record each change in the decision log at the bottom.

## Context

LAWTION is a voice-first court diary for district-court lawyers in India (Scaler × Wispr "India Runs on Voice", Round 2). After a hearing, the lawyer speaks for about 10 seconds. LAWTION pulls out a structured diary entry (outcome, next date, purpose, directions, tasks with owners), the lawyer confirms it by voice or tap, it is saved, and LAWTION drafts a client update in the client's language (Tamil first, then Hindi and English) that the lawyer shares on WhatsApp. Nothing is saved or sent without the lawyer's confirmation.

Constraints:
- Mobile-only PWA, with Android and iOS treated equally.
- Hackathon repo rules: `docker compose up` serves the app on port 3000, it starts with no `.env`, and the core flow works with zero API keys.
- Available AI providers: Sarvam, OpenAI, Gemini, and Groq (added 2026-11-29, D24; the main provider since D27).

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
- **TanStack Router** for type-safe routes, and **TanStack Query** for server state. The last diary that loaded is kept on the phone (`lib/offline/copy.ts`) so it can be read offline; requests use `networkMode: "always"` so they fail at once with no signal instead of pausing
- **Zustand** for the capture flow as an explicit state machine: `idle → listening → processing → review → correcting → saving → share`
- **Dexie** for the IndexedDB outbox, which holds recordings and typed notes made offline
- **vite-plugin-pwa** (injectManifest, Workbox) for the app-shell cache, manifest, app shortcut and update prompt
- **openapi-typescript + openapi-fetch** for a typed API client generated from FastAPI's OpenAPI. This is the one source of truth for the contract
- Audio: a custom **AudioWorklet** (resamples to 16 kHz PCM and computes the level meter), plus WebSocket streaming. Web Speech API is the no-key fallback
- **date-fns** for dates. Self-hosted **Federo (headings) + Host Grotesk + Noto Sans Tamil + Noto Sans Devanagari** fonts (subsetted)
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
- **docker-compose.yml**: `app` + `db` (postgres:17). Defaults are built in, so it runs with no `.env`. Migrations and the seed run on start. Postgres gets no fixed host port unless `LAWTION_DB_PORT` is set (D29)
- **Hosted:** **Vercel** (container runtime, Hobby plan) runs the same Docker image, with **Neon** Postgres from the Vercel Marketplace; HTTPS and WebSockets included. Render's free plan is the fallback (see D26)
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
- With only a Groq key (`LAWTION_STT_PROVIDER=groq`, `LAWTION_STT_MODEL=whisper-large-v3-turbo`), `/ws/stt` buffers the same PCM and re-transcribes it with Groq Whisper every 3 s for live partials, then once more on stop for the final (`speech/chunked.py`). Same protocol, same consent check; batch `/api/stt` uses Whisper too.
- With no key, it uses Web Speech API where available (Android Chrome, the iOS Safari tab). Otherwise the typing fallback appears, and it is always reachable.
- Offline, the update is kept on the phone in the Dexie outbox (`lib/offline/outbox.ts`): the words, since voice arrives as text from the phone's recognizer; recording raw audio for `/api/stt` later is not built. Capture shows "Kept on this phone." Today shows "N updates waiting on this phone", and once online **Check now** opens the first on the confirm card. Nothing is extracted or saved in the background: each one still goes through the lawyer's confirmation, then leaves the outbox (as it does when discarded). iOS has no Background Sync, so the app looks at the outbox on open and on `online` everywhere. Dexie loads only when the outbox is used, to keep the first-load JS under budget.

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
- **case**: id, workspace_id, case_number, case_number_norm (trgm index), petitioner, respondent, title, category, court_name, court_hall, client_id, status, next_date, next_purpose, last_outcome
- **hearing_entry**: id, case_id, hearing_date, outcome (`adjourned` | `heard` | `order_reserved` | `disposed`), next_date, next_purpose, directions (text[]), raw_transcript, input_language, stt_provider, extraction_source (`rules` | `llm` | `merged`), corrections (jsonb audit), confirmed_at
- **task**: id, case_id, hearing_entry_id, owner (`lawyer` | `client` | `opposite_party`), description, due_before, status (`open` | `done`)
- **client_message**: id, workspace_id, hearing_entry_id, language, body, gloss_en, source (`template` | `translated`), shared_at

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
| POST | `/api/hearings/{id}/shared` | Record that the lawyer shared the update (they send it, not us) |
| GET | `/api/diary` | The whole diary (cases, hearings, tasks) in one call |
| GET | `/api/cases`, `/api/cases/{id}`, POST `/api/cases` | Case list and search, history, quick add |
| GET | `/api/tasks`, PATCH `/api/tasks/{id}` | Pending tasks |
| GET | `/api/briefing?date=` | "What do I have tomorrow?" (P2) |
| POST | `/api/speech` | Read-aloud audio for a briefing line (needs a voice key and AI consent; otherwise the phone's own voice reads) |
| GET, PATCH | `/api/workspace` | The workspace and its AI-consent flag |
| DELETE | `/api/workspace` | Delete all my data (DPDP) |

Auth for Round 2: anonymous demo workspaces via a session cookie. Real sign-in (Google or phone OTP) comes in R3. The schema already supports it.

---

## 6. Product design (UX)

### Information architecture (bottom nav, one-thumb)
A floating Style 2 tab bar: an ink pill with **Today** · **Cases** · **Tasks** (icon-only, labelled for screen readers), and beside it the **record** button, a small glowing capsule that is always reachable. **Settings** opens from a gear on Today. Capture, the welcome and Settings hide the bar.

### Screens
0. **Welcome (first open only, `/welcome`):** a Story-format stage where the glass mic stands over the "lawtion" wordmark. Scrolling (or tapping **Open the demo diary**) straightens the mic and flies the camera into it, landing on a one-screen explainer: a stopwatch at 0:20, the spoken update in an advocate's speech bubble, the manila diary page it becomes (ADJOURNED stamp, a YEAR? sticker on the assumed year), and the guardrails as a signature with a CHECKED BY YOU seal. **Skip intro** goes straight to Today. In a browser tab it shows on every new visit (a sessionStorage flag), so the site always opens on it; installed on the home screen it shows only the first time (localStorage).
1. **Today (home):** the full date and "Court's in session." (or "Court's out today."), with where the first hearing is. The hero is the cause list pinned on a cork notice board: other matters redacted, the lawyer's own item highlighted and circled, and the item number only ever the one in the diary (unknown shows "--"). A sticky note counts the tasks in their court and opens Tasks. Below, the week's hearings as a rail of boarding-pass tickets (Corridor → Hall, case, full date, item stub); today's carry the record button, which opens Capture with that case already chosen. Updates kept offline show as "N waiting on this phone" with **Check now**. The diary comes from `GET /api/diary` in one call, read through one hook, `useDiary()`; the demo diary is fictional, with dates kept relative to today.
2. **Capture:** full-screen. The glass mic is the record button, bending a running timer; the voice level drives its rim light. A language switch (EN / தமிழ் / Tanglish, remembered per device), the live transcript, and "Type instead". Tap to stop, or it stops by itself after a 2.5 s pause (60 s cap). Engines: our stream to `/ws/stt` when STT is configured, else the browser's Web Speech, else typing only (`web/src/lib/audio/`, protocol in its README). Recording from a hearing on Today or a case page pre-picks the case.
3. **Confirm card:** matched case at the top (or a "Which case?" picker when ambiguous), then outcome, next date (weekday and year), purpose, directions, and tasks grouped by owner. Amber means inferred or ambiguous; red means missing. Tap any field to edit it, or hold the mic and say "change the date to 15 January". The transcript can be expanded. Primary action: **Confirm & save**.
4. **Client update:** recipient and preferred language (தமிழ் / हिंदी / English, defaulting to the client's), the regional message with an English gloss and an edit button, and **Share on WhatsApp** (a `wa.me` link the lawyer sends from), **Copy text**, and the Web Share sheet where the browser has one, with a "Never sent automatically" note. The message comes from `POST /api/hearings/{id}/message`; until it arrives, or with no signal, the web app's own draft stands in (`web/src/features/messages/compose.ts`), built from the confirmed fields only, with dates formatted per language by `Intl` and the lawyer's free-text lines left in English and flagged. Sharing calls `POST /api/hearings/{id}/shared`, so the case history shows it was shared.
5. **Cases and case detail:** the files as spines on a shelf, soonest first, with the next one due pulled out and tied in red tape; below, each case as a manila folder (number on the tab, hall, item and purpose, the next date in full, the last outcome stamped on). The list sorts by next hearing, searches case numbers the way lawyers type them ("412/2025", "os 412") plus party, client, hall and category, filters to Next up (this week) or All files, and files a case (number and parties required). Case detail leads with the next hearing on a manila card as the focal date and a record button, then the client (call, update language), tasks on a notebook slip and a timeline of past hearings, each stamped with its outcome, with directions and whether the client update was shared. New cases and task ticks are saved on the server (`POST /api/cases`, `PATCH /api/tasks/{id}`); the last diary is kept on the phone for reading offline (`web/src/lib/offline/copy.ts`).
   - **Tasks:** "Whose court is the ball in?" The scales of justice weigh open tasks as cricket balls: your court (you and your clients) against theirs (the opposite party), the heavier side dipping. A switch for Your court / Their court / Done, then each case's tasks on a torn notebook slip, soonest hearing first. Ticking one strikes it through in pen and stamps it SUSTAINED in place; the toast offers **Overrule** (undo).
6. **Briefing (P2, `/briefing`, linked from Today):** "Tomorrow's board." The next court day's hearings (Monday after a Friday or the weekend, or today by a switch) as a typed daily board on a kraft clipboard, grouped by court hall, from `GET /api/briefing`. **Read it aloud** speaks it with Groq's voice (Orpheus, English, via `POST /api/speech`) when it's set up, else the phone's own voice (Indian English where the phone has one), swiping the hearing being read in highlighter; it starts from the tap, for iOS. Read-only, no advice: a missing purpose or client is left out, never guessed. Sarvam Bulbul for natural Tamil is not wired yet.
7. **Settings:** AI consent toggle, capability status, delete my data (which also clears the diary copy and outbox on the phone), and **install**: Chrome's own prompt on Android, the Share → Add to Home Screen steps in a sheet on iOS, "Installed on this phone" once installed. Today shows a one-time "Put LAWTION on your home screen" card where install is possible. The default input language is remembered by the capture screen itself.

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
- Visual system: **Nikhil's Style 2, Calm mood** (https://claude.ai/artifact/HNz9K8ToiNjLwxvXibHLNv). Fog ground, Federo display type for headings (flared, serif-less, one weight; `font-display`), frosted pills, ink primary buttons with an arrow disc, glow blobs only behind glass. Colour roles live in `web/src/styles.css` (`ground`, `surface`, `ink`, `accent`, `danger`, `positive`, …), never raw hex. LAWTION adds one role Style 2 lacks: `caution` (amber) for inferred or ambiguous fields. Host Grotesk for UI text and Noto for Indic scripts.
- Law layer on top of Calm (`web/src/components/law/`): manila, kraft and paper for files and slips, a violet `stamp` ink for outcome and day stamps, `highlight` yellow for the lawyer's own line, Doto (dot-matrix, for case numbers, cause lists and counts) and Caveat (handwritten margin notes, always decorative and hidden from screen readers). Puns stay in headings and asides; dates, errors and guardrails stay plain, and every date the lawyer acts on is shown in full.
- Hero object: the **glass mic** (`web/src/components/glass/`), a WebGL ray-marched glass microphone that refracts the scene behind it. One per screen, always over type or glow, with a plain-text fallback when WebGL is missing. It is the welcome portal now and becomes the record button on Capture.

### PWA specifics
- Manifest with maskable icons, `display: standalone`, the fog theme colour, and a shortcut to `/capture`. Apple touch icons and splash screens. The icon is a judge's gavel whose head is the orange capsule mic (grille slots, ink bands), over a manila sound block, with violet sound waves and the glass mic's warm glow on fog, drawn in `web/public/icons/icon.svg` (rounded) and `icon-maskable.svg` (full bleed) and rendered by `web/scripts/render-icons.sh`.
- Update-available toast: the service worker waits (`registerType: "prompt"`) and "A new version is ready" offers **Update**; never shown on the capture screen, since updating reloads the page and can drop the mic. A custom install prompt (Android) and an iOS "Add to Home Screen" guide. iPhone launch screens (`public/splash/`, the gavel-mic on fog, one per screen size, made by `web/scripts/render-icons.sh`), kept out of the precache. A haptic tick when recording starts and stops (Android).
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
├─ docs/{ARCHITECTURE.md, WORKPLAN.md}
├─ Dockerfile · docker-compose.yml · .env.example · CLAUDE.md
└─ .github/workflows/ci.yml
```

### Workstreams
- **A: Voice and PWA client:** capture, confirm card, diary UI, offline outbox, PWA install
- **B: Intelligence:** extraction, grounding, matching, corrections, messaging, providers, eval
- **C: Platform:** FastAPI app, DB and migrations, sessions, Docker, CI, Vercel deploy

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
| D10 | 2026-11-29 | `LAWTION_` env prefix; also accept a bare `DATABASE_URL`; host port overridable with `LAWTION_PORT` | Avoids name clashes; hosts inject `DATABASE_URL`; port 3000 is often busy on dev machines | Unprefixed env |
| D11 | 2026-11-29 | UI follows Nikhil's Style 2 in the Calm mood: Host Grotesk replaces Inter, the concept-deck navy/gold/cream palette is retired, a WebGL glass mic is the hero, and the first-open welcome is the only Story-format screen | Calm is Style 2's mood for apps used daily and reads in corridor daylight; the glass mic ties the hero to the product's one action (speak) | Concept-deck palette; Style 2 Bold (red ground, loud, heavier for daily use); a glass cube hero |
| D12 | 2026-11-29 | A court-desk law layer on Calm: cause-list board, hearing tickets, case shelf and files, scales of justice, notebook slips and rubber stamps, with Doto and Caveat as accent fonts | Plain Calm lists read like any to-do app; these objects come from the lawyer's own day, so the app reads as a court diary at a glance | Calm only; a black LED cause-list board (clashed with the fog ground) |
| D13 | 2026-11-29 | Own date grammar (`extraction/dates.py`) instead of `dateparser.search_dates` | On our eval set dateparser read "of 2025" in a case number as a date and resolved "Last hearing was on 2nd December" to Dec 2027. We need every candidate with its span and context to score which one is the next date | dateparser search (kept as a dependency for now) |
| D14 | 2026-11-29 | One httpx client for OpenAI-compatible chat (`providers/openai_compat.py`) instead of PydanticAI | OpenAI, Gemini (OpenAI endpoint) and Sarvam-105B all take `response_format: json_schema`; one small client, no extra SDKs; output still validated by a Pydantic model | PydanticAI, vendor SDKs |
| D15 | 2026-11-29 | `extract()` calls the LLM only with `ai_consent=True`; the API passes the workspace's flag | DPDP: nothing reaches an AI provider without consent | Global env switch only |
| D16 | 2026-11-29 | The case row carries `next_date`, `next_purpose` and `last_outcome` (denormalised from the latest saved hearing); AI consent gates every provider call (LLM, STT, translation); API tests run on a real Postgres in a separate `lawtion_test` database | Lists, search and the briefing sort and filter on the case without joining every hearing; DPDP says nothing reaches an AI provider without consent; the search and cascade-delete behaviour only show on Postgres | Derive the next hearing from `hearing_entry` on every read; gate only the LLM; SQLite for tests |
| D17 | 2026-11-29 | Two small trained classifiers (outcome, task owner) between rules and LLM: plain-Python logistic regression, models shipped as JSON | Rules got only 39% of outcomes on hand-written phrasing; the model gets 90%, runs in under 1 ms, offline, with no new runtime dependency. Rules and model agreeing -> ok; disagreeing -> amber for the lawyer | Fine-tuned transformer (heavy image, GPU); LLM on every update |
| D18 | 2026-11-29 | The LLM runs only when rules and model are unsure (`llm_policy="when_unsure"`), still behind consent and the grounding check | Fewer calls, lower cost and latency, and the zero-key path stays the default; on the live test it fixed the one outcome both missed | Always call the LLM |
| D19 | 2026-11-29 | Training data generated by an LLM (Groq), kept only when a judge model agrees with the label, then a k-fold noisy-label filter | Hand-writing thousands of examples is slow; the judge dropped about 30% wrong labels. All examples are fictional; the hand-written hold-out is never trained on | Hand-label everything; train on unchecked LLM output |
| D20 | 2026-11-29 | Headings, section titles, hall names and big date numerals use Federo instead of Host Grotesk Light; Today's date line is Federo in spaced capitals | Thin Host Grotesk headings read as plain. Federo is the closest open-licence match to the flared modern-serif look Nikhil picked (Salsico), and it is self-hosted so it works offline | Salsico (commercial, needs a web licence), Bodoni Moda, Gloock, Fraunces, Bricolage Grotesque |
| D21 | 2026-11-29 | Demo dates are counted in court days (`db/seed.py` `court_day`, same rule as the web demo diary): nothing on a weekend, a weekend's "today" hearing moves to Monday | On a Sunday the demo said "Court's in session" with a hearing listed that day | Calendar days |
| D22 | 2026-11-29 | A task found only by the trained model is added only if its clause could be a duty: not a case title, not negated, not a "today" statement without a duty word (`combine.could_be_task`) | The model was 87-92% sure that "Advocates boycott today" and "I did not note down the next date" were tasks; task precision fell to 90% | A higher threshold (would also drop real tasks) |
| D23 | 2026-11-29 | Client messages say "today" only when the hearing date is today in IST; otherwise they name the day, on the server and on the device | A hearing recorded the next day told the client it was "today's hearing" | Always "today" |
| D24 | 2026-11-29 | Groq Whisper as a second STT provider; `/ws/stt` re-reads the growing buffer every 3 s instead of streaming | Whisper has no streaming API but is fast (~1 s per pass). Re-reading the whole buffer keeps words at chunk edges intact and gives Tanglish (language auto-detect) without Sarvam. Tested with synthesized speech through a real browser: ~1.3 s from stop to final, ~18 s from mic tap to confirm card | Sarvam only (no server voice without its key); fixed chunks transcribed separately (words cut at the edges) |
| D25 | 2026-11-30 | Offline: keep the words (not audio) in the Dexie outbox and have the lawyer check each on the confirm card when back online; keep the last diary on the phone for reading; all requests `networkMode: "always"` | Voice already arrives as text from the phone's recognizer; nothing may reach the diary without confirmation, so the outbox never auto-saves. TanStack Query's default pauses requests while the browser reports offline, which left capture spinning on "Understanding…" | Queuing raw audio for `/api/stt`; background extraction or saving; TanStack's IndexedDB query persister (another dependency for one query) |
| D26 | 2026-11-30 | Host on Vercel's container runtime (Hobby) with Neon Postgres from the Marketplace; prefer Neon's direct `DATABASE_URL_UNPOOLED` and rewrite `sslmode`/`channel_binding` for asyncpg | Free, runs the root Dockerfile unchanged, HTTPS and WebSockets work (checked: `/ws/stt` and all e2e pass on the URL); Neon's free plan doesn't expire | Railway (no free plan); Render free (sleeps after 15 min, ~1 min to wake, free Postgres deleted after 30 days): kept as the fallback |
| D27 | 2026-11-30 | Every AI job runs on Groq or Sarvam with a backup: STT Groq Whisper with the diary's party names as its prompt, Sarvam batch for a final Groq can't give; translation Sarvam then Groq (an LLM answer must be in the target script and keep every number); read-aloud Groq Orpheus (English only), else the phone's voice | Real voice notes and a 24-clip benchmark: the right case went from 17/24 to 24/24 with the names hint and looser matching. The free Groq tier allows about 20 Whisper calls a minute, so previews slow to every 6 s after 12 s and the final has a backup | Sarvam realtime as the main STT (no prompt for names); Groq large-v3 (spelled names out as letters) |
| D28 | 2026-11-30 | Demo diaries start with AI consent on; real workspaces start off | The demo is fictional, and with consent off a judge got the phone's speech recognition and untranslated lines | Asking for consent on first open of the demo |
| D29 | 2026-11-30 | In `docker-compose.yml`, Postgres publishes no fixed host port unless `LAWTION_DB_PORT` is set (`127.0.0.1:${LAWTION_DB_PORT:-}:5432`; unset, Docker picks a free port). Developers set `LAWTION_DB_PORT=5432` once in `.env` | A fresh clone failed to start on a Mac that already ran Postgres on 5432 ("ports are not available"); a judge's laptop can be the same, and the app only needs the database inside Docker | A separate dev compose file (a longer command for every dev run); keeping the fixed 5432 |
| D30 | 2026-12-09 | Long-lived branches per area (`web-frontend`, `ai-voice`, `backend-api`) merging into `main`, and `platform-deploy` as what's live, fed only from `main`; CI runs on pushes to all of them | Each person always pushes to the same branch for the final round, and the live site only gets what was tested on `main` | Short-lived `web/…`, `intel/…`, `platform/…` branches per change (fewer conflicts, but a new branch for every task) |

## Sources
- Sarvam realtime STT: https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-api · https://docs.sarvam.ai/api-reference/speech-to-text/transcribe/realtime/ws
- Sarvam pricing: https://sarvam.ai/api-pricing · Sarvam chat/structured output: https://docs.sarvam.ai/api/chat-completion/overview
- Web Speech API support: https://textintoaudio.com/browser-support · https://bugs.webkit.org/show_bug.cgi?id=225298
- iOS PWA mic issues: https://bugs.webkit.org/show_bug.cgi?id=319706 · https://developer.apple.com/forums/thread/797987 · https://firt.dev/notes/pwa-ios/
- Gemini audio/transcribe: https://ai.google.dev/gemini-api/docs/transcribe · https://ai.google.dev/gemini-api/docs/models/gemini-3.5-transcribe
- OpenAI speech models: https://developers.openai.com/api/docs/models/gpt-live-transcribe · https://costgoat.com/pricing/openai-transcription
- PWA tooling: https://blog.logrocket.com/nextjs-16-pwa-offline-support/ · https://tooling-2ry.pages.dev/docs/categories/pwa/
- Wispr (no public API verified): https://techcrunch.com/2026/05/09/voice-ai-in-india-is-hard-wispr-flow-is-betting-on-it-anyway/
