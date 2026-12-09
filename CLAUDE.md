# CLAUDE.md: LAWTION

This file is shared by the whole team (3 developers, each working with Claude). Keep it accurate. When you change the architecture, stack or conventions, update this file in the same PR.

Full architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Who owns what, and the milestones: [docs/WORKPLAN.md](docs/WORKPLAN.md).

## How to work in this repo (read first, Claude)

1. **Know your workstream.** Ask the developer which one they own (A, B or C) if it isn't clear, and read their section of `docs/WORKPLAN.md`. Stay inside that workstream's paths. If a change needs another workstream's files, say so instead of editing them silently.
2. **Contract first.** If a task changes an API shape or `HearingDraft`, do that change on its own: update the Pydantic models in `server/src/lawtion/domain/schemas.py`, run `pnpm gen:api`, and commit the generated files. Then build on top of it.
3. **Respect the milestone order.** Nothing from P1 until P0 works end to end (WORKPLAN milestones M1–M5).
4. **Definition of done.** For the side you touched, all of these pass: lint, typecheck, tests, the eval (`uv run lawtion-eval`, if extraction, matching or messaging changed), and the contract (`pnpm gen:api` gives no diff). The zero-key path still works. Docs are updated (this file, ARCHITECTURE.md, WORKPLAN.md status) if behaviour or decisions changed.
5. **Never:**
   - commit secrets or real client data
   - weaken a product guardrail below
   - add `Co-Authored-By` or any AI-attribution lines to commits or PRs

## What we're building

**LAWTION, "your voice munshi"**, is a voice-first court diary for India's district-court lawyers (Scaler × Wispr "India Runs on Voice", Round 2, theme: Livelihoods and small business).

Core flow:

**Speak → Understand → Confirm → Save → Share** (+ a daily briefing)

1. After a hearing, the lawyer taps the mic and speaks for about 10 seconds.
2. We transcribe it, match it to the case, and pull out structured fields: outcome, next date, purpose, court directions, and tasks with an owner (lawyer / client / opposite party).
3. A confirm card shows the transcript and every field. The lawyer fixes anything by tapping or by voice.
4. On confirm, the hearing entry and its tasks are saved to the case diary.
5. We draft a client update in the client's language (**Tamil first**, then Hindi and English). The lawyer reviews it and shares it on WhatsApp.

Target: about 20 s from mic tap to a confirmed entry.

### Product guardrails (non-negotiable)

LAWTION is an administrative and communication assistant, **not an AI lawyer**. Never build features or prompts that:
- give legal advice, predict outcomes, or decide strategy
- draft petitions or pleadings, or file anything with a court
- **invent court orders, directions, dates or parties**: every extracted value must be traceable to the transcript
- **save anything without the lawyer's confirmation**
- **send any client message automatically**: sharing is always a lawyer-initiated tap

Unknown or ambiguous values are **flagged, never guessed**. Dates are always shown in full with the weekday and year, and an inferred year is highlighted.

## Hackathon repo rules (must always hold)

- Public GitHub repo with a `docker-compose.yml` at the root.
- `docker compose up` serves the app on **port 3000**. Postgres gets no fixed host port unless `LAWTION_DB_PORT` is set, so it never clashes with a Postgres already on the judge's machine.
- The app starts with **no `.env`**. `.env.example` lists the optional variables.
- **The core flow works with zero API keys.** Features that need a key show "key not set". They never crash.

## Stack (locked; see the decision log in docs/ARCHITECTURE.md)

| Layer | Choice |
|---|---|
| Frontend (`web/`) | React 19, Vite, TypeScript strict, Tailwind v4, shadcn/ui, TanStack Router + Query, Zustand, Dexie, vite-plugin-pwa, pnpm |
| API contract | FastAPI OpenAPI → `openapi-typescript` + `openapi-fetch` (generated, **never hand-edited**) |
| Backend (`server/`) | Python 3.13, uv, FastAPI, Pydantic v2, SQLAlchemy 2 async + asyncpg, Alembic |
| Database | Postgres 17 (+ `pg_trgm`) |
| Extraction | Rules (own date grammar + court-phrase lexicon + rapidfuzz) and two small trained classifiers, always on. LLM (one OpenAI-compatible client) only when those are unsure, optional |
| AI providers | Groq (Whisper STT, LLM, English read-aloud) and Sarvam (translation, backup STT), each with a backup (D27); OpenAI / Gemini as alternates. All optional and env-selected |
| Voice capture | getUserMedia → AudioWorklet (16 kHz PCM) → `/ws/stt` relay. No-key fallback: Web Speech API, then typing |
| Infra | One multi-stage Docker image (FastAPI serves SPA + `/api` + `/ws` on :3000) + Postgres; hosted on Vercel's container runtime with Neon Postgres (https://lawtion.vercel.app); GitHub Actions CI |

**Devices:** mobile only. **Android Chrome and iOS Safari get equal treatment.** iOS standalone PWAs have known mic bugs, so test on real devices, never rebuild the page in a way that drops mic permission, and always keep the typing fallback reachable.

## Architecture principles

1. **Field-level honesty.** Every extracted field is `{value, status: ok|inferred|ambiguous|missing, evidence, note}`. A grounding check marks any LLM value that isn't in the transcript as ambiguous.
2. **Rules first, LLM second.** The rule extractor must work on its own. When an LLM is configured, its result is merged field by field, and if the two disagree the field is flagged.
3. **Stateless until confirmation.** `/api/drafts/*` endpoints never write to the DB. Only `POST /api/hearings` persists, and it keeps the correction history for audit.
4. **Providers behind interfaces** (`SttProvider`, `LlmProvider`, `Translator`, `TtsProvider`), selected by env. Model IDs come from env and are never hardcoded.
5. **Multi-tenant from day one.** Every row carries `workspace_id`. Demo users get a sandboxed, seeded workspace.
6. **Client messages are built only from confirmed fields.** Template first, then translation, plus an English gloss for the lawyer.
7. **Privacy (DPDP Act 2023):**
   - Audio is not stored, and there is no PII in logs.
   - Nothing reaches an AI provider without consent.
   - Users can delete their whole workspace.
   - Demo data is fictional only.

## Repo layout

```
web/      React PWA: src/{routes, features/*, lib/{api,audio,offline,pwa}, components/ui}
server/   FastAPI: src/lawtion/{api, domain, extraction, matching, corrections,
          messaging, speech, providers, briefing, db, eval}, tests/
fixtures/ eval/ (transcripts + expected fields + optional wav), seed/ (fictional demo data)
docs/     ARCHITECTURE.md (design + decision log), WORKPLAN.md (owners, milestones)
```

### Workstreams (ownership seams; details in docs/WORKPLAN.md)
| | Workstream | Owner | Paths |
|---|---|---|---|
| **A** | Voice & PWA client: capture, confirm card, diary UI, offline outbox, PWA install | Nikhil | `web/**` |
| **B** | Intelligence: extraction, grounding, matching, corrections, messaging, providers, eval | Karur | `server/src/lawtion/{extraction,matching,corrections,messaging,speech,providers,eval}`, `fixtures/eval` |
| **C** | Platform & integration: API routes, DB and migrations, sessions, Docker, CI, deploy, e2e | Karur (was Vishaal, the lead, until 2026-11-30) | `server/src/lawtion/{api,db,main.py,config.py}`, `server/migrations`, infra files, `fixtures/seed` |

The contract between workstreams is the **OpenAPI schema** and the **`HearingDraft`** model. Change the contract first, in its own small PR, then build against it.

## Commands

Prerequisites:
- Docker
- Node 24 LTS (`.nvmrc`)
- pnpm 12 (`npm i -g pnpm@12.23.0`)
- uv
- Python 3.13 (uv installs it if missing)

| What | Command (from repo root) |
|---|---|
| Whole app, like the judges run it | `docker compose up --build` → http://localhost:3000 (`LAWTION_PORT=3100 docker compose up` if 3000 is busy) |
| DB only, for local dev | `LAWTION_DB_PORT=5432 docker compose up -d db` (exposed on 127.0.0.1:5432; or put `LAWTION_DB_PORT=5432` in `.env`. Without it Postgres gets a random host port) |
| API with reload | `cd server && uv run alembic upgrade head && uv run uvicorn lawtion.main:app --reload --port 8000` |
| PWA dev server | `cd web && pnpm install && pnpm dev` → :5173 (proxies `/api` and `/ws` to :8000) |
| Regenerate the TS API client | `cd web && pnpm gen:api` (after ANY backend schema/route change, and commit the output) |
| New migration | `cd server && uv run alembic revision --autogenerate -m "..."`, then review it |
| Server checks | `LAWTION_DB_PORT=5432 docker compose up -d db`, then `cd server && uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest` (the API tests need Postgres; they use their own `lawtion_test` database on the same server) |
| Web checks | `cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build` |
| Extraction eval | `cd server && uv run lawtion-eval` |
| Phone testing over HTTPS | `cloudflared tunnel --url http://localhost:5173`, then open the https URL on the phone (the mic needs HTTPS) |

CI (`.github/workflows/ci.yml`) runs all of the above, plus `alembic check` (migrations match the models), a contract-drift check on `web/src/lib/api/`, and a Docker build.

## Current state (main, 2026-11-30)

**Working end to end** (checked on a fresh clone with `docker compose up --build` at phone size, no `.env`, no keys, beside a local Postgres on 5432; and on the hosted app with Groq and Sarvam keys):
- **Hosted** at https://lawtion.vercel.app (Vercel container runtime, Neon Postgres; redeploy and keep-warm steps in `docs/WORKPLAN.md`). Demo diaries start with AI consent on (D28)
- **The core flow in the app:** speak (our `/ws/stt` stream with a key; the phone's own recognition without one, and it takes over mid-recording if the stream fails) or type → `POST /api/drafts/extract` → confirm card → `POST /api/hearings` → the client update from `POST /api/hearings/{id}/message` in ta/hi/en, shared by the lawyer's own tap on WhatsApp. If the lawyer tapped one case on Today but the update names another, the card asks which and blocks saving until they pick
- **Correcting by voice on the confirm card:** the mic beside "Confirm and save" (`web/src/features/confirm/VoiceFix.tsx`) listens the same way as the main mic (stream with a key, the phone's recognition without one, typing when neither, and "Type it" always one tap away), sends the words and the card as it is now to `POST /api/drafts/correct`, and applies only the fields in `changed` (`applyCorrection` in `draft.ts`; tasks and directions by difference, so a tap edit made meanwhile is kept). Changed values get a highlighter swipe and an "amended" note, and Undo puts the card back as it was (offered until the next edit). Example fixes the no-key grammar understands are shown while listening and typing. Every change goes in the audit trail, and saving still waits for the lawyer's tap. Checked on the Docker stack at phone size, no keys, with typed fixes (date, task, not understood, then save with the audit trail). Owner changes work with no keys too ("change owner to client", "task 2 is for them"); with several tasks and nothing to say which, the card asks for the task number and changes nothing
- **The web app runs on the API:** Today, Cases, case detail, Tasks (tick and Overrule saved on the server), Settings (AI consent switch, delete my data). A demo session starts automatically on first load (`web/src/lib/api/session.ts`)
- **Extraction:** rules → two small trained classifiers (outcome, task owner; `extraction/classifier.py`, `combine.py`) → the LLM only when those are unsure, and only with a provider AND `ai_consent` → grounding → merge → case matching. A task the rules didn't see is added (amber) only if the clause could be a duty: never a case title, a negation or today's news. Eval: 25 fixtures, next date / outcome / task owner / task precision / purpose all 100%
- **Intelligence routes:** `POST /api/drafts/extract` (works with no session: rules only; with a session it matches the workspace's cases), `POST /api/drafts/correct` (rule grammar first, then the LLM with consent; a new date must be one the lawyer said), `POST /api/stt` (multipart `audio` + `language`) and `WS /ws/stt` (Sarvam relay, or Groq Whisper re-reading the growing buffer for live partials; the diary's party names go to Whisper as a hint), `GET/PATCH/DELETE /api/workspace`. STT and message translation reach a provider only with a key AND consent; without a key they answer `key not set` (HTTP 503 / WS error event), without consent `AI consent not given` (403 / WS error event). LLM providers: openai, gemini, sarvam, groq
- **P0 API contract (M1):** `POST /api/session/demo`, `GET/POST /api/cases`, `GET /api/cases/{id}`, `POST /api/hearings`, `POST /api/hearings/{id}/message`, `GET /api/tasks`, `PATCH /api/tasks/{id}`, `GET /api/briefing?date=`, plus `GET /api/diary` (the whole diary in one call), `POST /api/hearings/{id}/shared` and `POST /api/speech` (read-aloud). They run on Postgres (`server/src/lawtion/db/queries.py`; every query is scoped by `workspace_id`). `POST /api/session/demo` creates a workspace seeded from `fixtures/seed/demo.yaml` (dates in court days from today, never on a weekend; demo workspaces older than 7 days are swept). The session is an httpOnly `lawtion_session` cookie, and a missing or unknown cookie gives 401. Case search is token-prefix first, then `pg_trgm` word similarity for typos
- **Client messages** name the hearing's own day ("The hearing on Friday, 27 November 2026 …") unless it was today (IST), on the server and in the on-device fallback
- `/api/capabilities` ("key not set" UI in Settings)
- **Daily briefing** (`/briefing`, linked from Today): the next court day's board from `GET /api/briefing`, grouped by hall, read aloud with Groq's voice (Orpheus, English) when it's set up, else the phone's own voice
- **Diary extras:** cause-list item numbers (migration `0003`), the case history records when a client update was shared, and the app loads the whole diary in one call
- **Every Groq job has a backup** (a second Groq key, `LAWTION_GROQ_API_KEY_BACKUP`, and Sarvam for STT and translation; D27)
- **Playwright e2e** in CI (`web/e2e`): Pixel 7 and iPhone 14 viewports, a fake mic through the real AudioWorklet
- **Offline:** an update made with no signal is kept on the phone (Dexie outbox) and waits on Today until the lawyer checks it on the confirm card; the last diary stays readable offline
- PWA manifest, service worker, gavel-mic icons, Federo headings with trimmed fonts; update-available toast, install prompts (Android prompt, iOS steps), iPhone launch screens, haptic ticks
- DB schema + migrations `0001` to `0003`

**Not built yet:**
- Tamil read-aloud for the briefing (Sarvam Bulbul isn't wired; read-aloud is English)
- `.wav` recordings in `fixtures/eval` (the spoken test runs kept no audio, as the app never stores it)

**Not set up or checked yet:**
- a native speaker's read of the Tamil and Hindi messages

## Conventions

- **TypeScript:** strict mode, no `any`, Biome for lint and format. Feature folders own their components, hooks and state. Stay on TS 6.x: TS 7, the native compiler, has no JS API, which breaks openapi-typescript.
- **Python:** Ruff (lint and format), pyright, full type hints, Pydantic models at every boundary, async all the way down.
- **Tests:**
  - Extraction, matching and messaging changes need eval fixtures or unit tests.
  - Never lower eval accuracy without saying so in the PR.
- **Accessibility and mobile:**
  - touch targets ≥ 48 px
  - primary actions in the bottom third of the screen
  - high contrast
  - every voice action has a tap equivalent
- **Secrets:** never commit keys. Add every new env var to `.env.example` with a comment, and give it a safe default.
- **Env vars:** all settings use the `LAWTION_` prefix (`server/src/lawtion/config.py`). The one exception is the database URL: hosts inject a bare `DATABASE_URL` (and Neon also `DATABASE_URL_UNPOOLED`, which is preferred), so both are accepted. `LAWTION_PORT` and `LAWTION_DB_PORT` are read by docker compose only.
- **Dependencies:** add them with `uv add` / `pnpm add` so versions resolve and lock. Never hand-write versions.
- **Approvals:** don't run `pnpm approve` for blocked install scripts without a reason.
- **Git:**
  - **Long-lived branches, all lowercase** (CI runs on every push to them):

    | Branch | What goes in it |
    |---|---|
    | `main` | Everything combined and tested. Each team branch merges here |
    | `web-frontend` | The app: `web/**` |
    | `ai-voice` | Intelligence and speech: `server/src/lawtion/{extraction,matching,corrections,messaging,speech,providers,eval}`, `fixtures/eval` |
    | `backend-api` | API, database and infra: `server/src/lawtion/{api,db,domain,main.py,config.py}`, `server/migrations`, `fixtures/seed`, Dockerfile, compose, CI, deploy config |
    | `platform-deploy` | **What's live.** Never commit to it directly: it only receives `main` (a PR from `main`) once `main` is green and checked |
  - Work on your area's branch. Start each day by merging `main` into it, so it never drifts far.
  - Merge into `main` often (every day or two) with a PR, CI green, and a merge commit. **Never tick "delete branch" when merging**: these branches stay.
  - A change that spans areas lands in order: the contract (`schemas.py`, on `backend-api`) reaches `main` first, then the other branches pull `main` and build on it.
  - Going live: PR `main` → `platform-deploy`. The live site is https://lawtion.vercel.app; until Vercel is connected to GitHub with `platform-deploy` as its production branch, deploy by hand with `vercel deploy --prod` from a checkout of `platform-deploy`.
  - Write plain commit messages and PR descriptions. **Never add `Co-Authored-By: Claude` or any other AI-attribution trailer.**
