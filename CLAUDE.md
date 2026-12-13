# CLAUDE.md: LAWTION

Shared by the whole team (3 developers, each working with Claude). Keep it short and true. When you change the architecture, stack or conventions, update this file in the same PR.

**The full system design is [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**: every feature with its status ([BUILT] / [NEXT] / [LATER] / [PROPOSED]), flows, the understanding engine (§8), data model (§13), API (§14), env vars (§18), eval gates (§19), decision log (§20) and roadmap (§21). Read the sections your task touches before you start.

## How to work in this repo (read first, Claude)

1. **Know which branch you're on and what lives there** (table under Git). Areas overlap, especially around the engine. If you edit files that belong to another branch's area, say so in your reply and the PR, never silently.
2. **Contract first.** If a task changes an API shape or a draft model (`HearingDraft`, `NewCaseDraft`, `PaymentDraft`, `UnderstandResult`…), do that on its own: update `server/src/lawtion/domain/schemas.py`, run `pnpm gen:api`, commit the generated files, get it to `main`. Then build on it.
3. **Nothing built on a [PROPOSED] decision** until the team signs it off (ARCHITECTURE §20). [NEXT] items are agreed and can be built.
4. **Definition of done.** For the side you touched: lint, typecheck, tests, the eval (`uv run lawtion-eval`, if extraction, routing, matching or messaging changed) and the contract (`pnpm gen:api` gives no diff) all pass. The zero-key path still works. ARCHITECTURE.md (status tags, decision log) and this file are updated if behaviour or decisions changed.
5. **Never:**
   - commit secrets, API keys or real client data (including real voice recordings)
   - weaken a product guardrail below
   - add `Co-Authored-By` or any AI-attribution lines to commits or PRs

## What we're building

**LAWTION, "your voice munshi"**: a voice-first court diary for **solo district-court lawyers in India** who practise **criminal, civil (incl. small business) and family** law. Final round of Scaler × Wispr "India Runs on Voice" (theme: Livelihoods and small business). Single lawyer per diary: no juniors, clerks or teams.

**One screen, one mic.** The lawyer speaks; the app works out which of five things they meant and shows the right card or answer:

| Intent | Example | Result |
|---|---|---|
| **New case** | after meeting a client: parties, client, phone, language, fee agreed, advance | A new case file, type (criminal/civil/family) inferred, missing details flagged |
| **Hearing update** | after court: outcome, next date, directions, tasks | The case diary updated; the appearance fee added; a client message drafted |
| **Payment** | "Murugan paid 2,000 by UPI" | Recorded against the client's dues |
| **Question** | "What do I have tomorrow?", "Who owes me money?" | A spoken answer from the diary only |
| **Change a detail** (D62) | "Change the other side's name in Murugan's case to Ravi" | A card with the old and new value; the case changes on the lawyer's tap, the old value kept in its history |
| *unclear* | | Two buttons: "which did you mean?" |

Around it: the **day view** with per-case notes, the **evening check** and reminders (push to the lawyer), the **client message** in the client's language (**Tamil first**, then Hindi and English) shared on WhatsApp by the lawyer's tap, and **money**: "your diary is your bill" (fee agreed at intake, each saved hearing adds its fee, optional UPI line using the lawyer's own UPI ID, "who owes me?" by voice). Contingency fees are not supported (BCI rules forbid them).

**Speed target:** the card on screen under a second after the lawyer stops talking (rules path); AI improvements arrive as highlighted edits about a second later.

### Product guardrails (non-negotiable)

LAWTION is an administrative and communication assistant, **not an AI lawyer**. Never build features or prompts that:
- give legal advice, predict outcomes, or decide strategy (a question asking for advice is refused)
- draft petitions or pleadings, or file anything with a court
- **invent court orders, directions, dates, parties, amounts or phone numbers**: every value must be traceable to what the lawyer said
- **save anything without the lawyer's tap**
- **send any client message automatically**: sharing is always the lawyer's own tap
- answer a question from anything but the lawyer's own diary

Unknown or ambiguous values are **flagged, never guessed**. Dates are always shown in full with the weekday and year; an inferred year is highlighted. Client messages carry dates and next steps, not case facts.

## Hackathon repo rules (must always hold)

- Public GitHub repo with a `docker-compose.yml` at the root.
- `docker compose up` serves the app on **port 3000**. Postgres gets no fixed host port unless `LAWTION_DB_PORT` is set.
- The app starts with **no `.env`**. `.env.example` lists every optional variable.
- **The core flow works with zero API keys** (rules + local models + the phone's own speech recognition or typing). Features that need a key show "key not set". They never crash.

## Stack

| Layer | Choice |
|---|---|
| Frontend (`web/`) | React 19, Vite, TypeScript strict (stay on TS 6.x), Tailwind v4, shadcn/ui, TanStack Router + Query, Zustand, Dexie, vite-plugin-pwa, pnpm |
| API contract | FastAPI OpenAPI → `openapi-typescript` + `openapi-fetch` (generated, **never hand-edited**) |
| Backend (`server/`) | Python 3.13, uv, FastAPI, Pydantic v2, SQLAlchemy 2 async + asyncpg, Alembic |
| Database | Postgres 17 (+ `pg_trgm`). No Redis or second store |
| Understanding | Our own normalisers and rules → small plain-Python logistic-regression models → **one** LLM call only when those are unsure (key + consent). No agent loop, no transformer models in the image |
| Speech to text | Sarvam Saaras v4 and ElevenLabs Scribe v3 Live behind one `StreamingSttProvider`; engine per input language is a setting; Groq Whisper as the last fallback. No key: Web Speech API, then typing |
| LLM | Groq GPT-OSS (strict `json_schema`), backup Gemini 3.5 Flash-Lite; one OpenAI-compatible client |
| Other AI | Sarvam Translate (client messages), Groq Orpheus (English read-aloud), Sarvam Bulbul (Tamil/Hindi, [NEXT]) |
| Voice capture | getUserMedia → AudioWorklet (16 kHz PCM) → `/ws/stt` |
| Infra | One multi-stage Docker image (FastAPI serves SPA + `/api` + `/ws` on :3000) + Postgres. Hosted today on Vercel's container runtime + Neon (https://lawtion.vercel.app); Railway is [PROPOSED]. GitHub Actions CI |

**Devices:** mobile only. **Android Chrome and iOS Safari get equal treatment.** iOS standalone PWAs have mic bugs: test on real devices, never do a full page reload (it drops mic permission), and keep typing one tap away.

## Architecture principles

1. **Field-level honesty.** Every extracted field is `{value, status: ok|inferred|ambiguous|missing, evidence, note}`.
2. **Rules first, AI second.** The rules and local models must work on their own. An LLM result is merged field by field; a disagreement is flagged.
3. **The LLM points, our code parses.** For dates, amounts, phone numbers, case numbers and names the LLM returns only the exact words it found (or a candidate index); our normalisers compute the value. A span not in the transcript makes the field `ambiguous`.
4. **Five input languages:** `en`, `hi`, `ta`, `ta_en` (Tanglish), `hi_en` (Hinglish). The STT transcript is the record; rules, models and matching run on a Latin transliteration of it. **Never translate before extracting.**
5. **A router, not an agent.** The mic does one of five fixed things (the fifth, changing a case detail, D62); the AI never runs free-form queries. Questions map to fixed, workspace-scoped queries and answer templates.
6. **Stateless until confirmation.** `POST /api/understand`, `/api/drafts/*` and the `/ws/stt` events never write. Only the lawyer's confirm saves, with the correction history kept for audit.
7. **Providers behind interfaces** (`StreamingSttProvider`, `SttProvider`, `LlmProvider`, `Translator`, `TtsProvider`), selected by env. Model IDs come from env, never hardcoded. Adding a provider = one adapter file + a registry line + `.env.example`.
8. **Multi-tenant.** Every row carries `workspace_id`; every query is scoped by it.
9. **Privacy (DPDP Act 2023):** audio never stored; no transcripts or PII in logs (durations and counts only); nothing reaches an AI provider without the workspace's consent; the lawyer can delete everything; demo and test data are fictional only.

## Repo layout

```
web/      React PWA: src/{routes, features/*, lib/{api,audio,offline,pwa}, components/ui}
server/   FastAPI: src/lawtion/{api, domain, understand, extraction, matching, corrections,
          messaging, speech, providers, briefing, db, eval}, tests/
fixtures/ eval/ (fictional transcripts + expected fields), seed/ (fictional demo data)
docs/     ARCHITECTURE.md
```
`understand/` is the engine behind the one mic (ARCHITECTURE §8.7); it reuses `extraction/`, `matching/` and `corrections/`.

## Commands

Prerequisites: Docker, Node 24 LTS (`.nvmrc`), pnpm 12 (`npm i -g pnpm@12.23.0`), uv (installs Python 3.13).

| What | Command (from repo root) |
|---|---|
| Whole app, like the judges run it | `docker compose up --build` → http://localhost:3000 (`LAWTION_PORT=3100 docker compose up` if 3000 is busy) |
| DB only, for local dev | `LAWTION_DB_PORT=5432 docker compose up -d db` |
| API with reload | `cd server && uv run alembic upgrade head && uv run uvicorn lawtion.main:app --reload --port 8000` |
| PWA dev server | `cd web && pnpm install && pnpm dev` → :5173 (proxies `/api` and `/ws` to the docker compose app on :3000; set `LAWTION_API_URL=http://localhost:8000` for uvicorn) |
| Regenerate the TS API client | `cd web && pnpm gen:api` (after ANY backend schema/route change; commit the output) |
| New migration | `cd server && uv run alembic revision --autogenerate -m "..."`, then review it |
| Server checks | DB up, then `cd server && uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest` (API tests use their own `lawtion_test` database) |
| Web checks | `cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build` |
| Eval | `cd server && uv run lawtion-eval` (`--set intent\|intake\|payment\|question` for the one mic) |
| Try a speech engine on a recording | `cd server && uv run lawtion-stt-probe clip.m4a --engine elevenlabs --lang ta_en` (transcript, timing, the card; recordings stay out of the repo) |
| Phone testing over HTTPS | `cloudflared tunnel --url http://localhost:5173` (the mic needs HTTPS) |

CI (`.github/workflows/ci.yml`) runs all of the above plus `alembic check`, a contract-drift check on `web/src/lib/api/`, Playwright e2e and a Docker build.

## Current state (main, 2026-12-12)

**Built and working** (zero keys and with Groq + Sarvam keys; live at https://lawtion.vercel.app):
- The **hearing-update** flow: speak or type → `POST /api/drafts/extract` → confirm card (fix by tap or by voice via `POST /api/drafts/correct`, with Undo and audit trail) → `POST /api/hearings` → client message in ta/hi/en from `POST /api/hearings/{id}/message`, shared by the lawyer's tap
- Extraction: rules → two logistic-regression classifiers (outcome, task owner) → LLM when unsure → grounding → merge → case matching. Eval: 25 fixtures at 100%
- Speech: `WS /ws/stt` over `StreamingSttProvider` (Sarvam realtime or Groq Whisper re-read, diary names as keyterms), the ElevenLabs Scribe realtime adapter (contract-tested, not yet tried with a real voice), an engine per input language (`LAWTION_STT_ROUTE`) with failover to the next, `POST /api/stt`; Web Speech and typing without a key. How to add an adapter: `server/src/lawtion/providers/README.md`
- LLM: one client per vendor kept open, schema name and strict mode per call, a backup vendor (`LAWTION_LLM_FALLBACK`), a 2 s budget for the mic and voice corrections (D51)
- Diary API on Postgres (cases, hearings, tasks, briefing, whole diary in one call, workspace consent and delete), demo session seeded from `fixtures/seed/demo.yaml`
- **Money, server side** (D57, 2026-12-12, migration `0004`): the fee agreed at intake (`POST /api/cases` with `fee`, our side, case type, opposite advocate, contacts, a paid advance) or later (`PUT /api/cases/{id}/fee`); each saved hearing the lawyer `appeared` at charges the per-appearance fee into an append-only ledger in paise; "yes, paid" (`POST /api/hearings/{id}/payment`), the payment card (`POST /api/payments`, gap-free receipts, `action_id` saves once) and the fee reminder in ta/hi/en (`POST /api/hearings/{id}/fee-reminder`); cases carry billed, paid and balance. Tasks can be added by hand (`POST /api/tasks`)
- **The new-case card's details** (D59, D60, migrations `0006`, `0007`): the case number is optional at filing; the opposite party's own phone, their advocate, allegations (the lawyer's words) and the agreed advance are saved and returned with each case; `PATCH /api/cases/{id}` adds or corrects any detail later, keeping the old values, and on the web a tap on a line of the case page does it. The web files all of it (the matter's words go in as the allegations); speech does not fill the four new draft fields yet
- **Money on the web** (D57): the fee on the intake card, the add-case form and the case page (balance, Paid and Remind per unpaid hearing, record a payment, add a task), the "I appeared" switch on the confirm card, "Did {client} pay?" after saving with the reminder draft, the payment card's save, Today's "fees not paid yet"
- **The 7 pm push** (D58, migration `0005`): Settings → "Fee reminders at 7 pm" signs this phone up (`/api/push/*`, VAPID via `pywebpush`); a scheduler tick in the API process (only when `LAWTION_VAPID_*` are set) sends one push per appearance fee still unpaid at 19:00 IST that day, no names in it; a tap opens that hearing's reminder. Keys: `cd server && uv run lawtion-vapid-keys`. Needs the app always on; iPhones only once installed to the Home Screen
- **The one mic's engine, server side** (`understand/`, ARCHITECTURE §8.7): `POST /api/understand` and `/ws/stt` `understood`/`patch` for the new `lang` values; rule router (temporary, D50) with drop-in slots for the trained intent and question-type models (`extraction/models/intent.json`, `question_type.json`; see the docstrings in `understand/route.py` and `understand/extract/question.py`); the hearing path as above; the payment card read by rules without a key (amount incl. Hindi/Tamil money words, method, "yesterday", the client's name as `inferred`; 2026-12-11), the new-case card read by rules the same way (parties, client past filler words, phone, case type, matter, fees, whether the advance was paid, next date, language; 2026-12-11); questions answered for a day's list and a case's next date, in English; workspace context cache. The new-case card's "Add by voice" adds to the same card (its words sent with the card's, `context.screen = "new_case"`, no routing; the lawyer's own changes stay on top; 2026-12-13)
- Eval for the one mic: `lawtion-eval --set intent|intake|payment|question` (per input language, `--ai` compares), a few example lines each, no gates; rules alone read little of non-English questions yet. Format: `fixtures/eval/README.md`
- Web: Today, Cases, case detail, Tasks, Briefing (read aloud), Settings; offline outbox; PWA install; Playwright e2e on Pixel 7 and iPhone 14 sizes

**Next (agreed, ARCHITECTURE §8 and §21):** trying Sarvam and ElevenLabs streaming with real voices and choosing per language; strict mode and the Gemini backup on live keys; rules for intake, payments and the other questions; the Tamil and Hindi tables; the `preview` event; growing the new eval sets to their gate sizes; the result screens for each intent; trying the 7 pm push on real Android and iPhone; the other reminders in ARCHITECTURE §12.1.

**Change a detail by voice (D62, approved 2026-12-13):** "change / correct X in Y's case (from A) to B" goes, by a fixed rule ahead of the router, to a change card (`understand/extract/case_edit.py`, `CaseEditDraft`): the case, what changes, the diary's value now and the new one; "the other side" is resolved to petitioner or respondent from the matched case. Saved only by the lawyer's tap through `PATCH /api/cases/{id}`, which keeps the old value. A case number, hall or court said on its own ("court hall is 4", "case number for the Murugan case is OS 77 of 2026") goes to the same card, on the case the mic was opened from unless the words name another; the new-case card reads them with the same readers (`understand/extract/case_details.py`). The new-case card also reads the other side said in the passive ("was attacked by X") and flags a fee said to be for the first appearance only. The same card changes a case's fee (per appearance or for the whole case, saved through `PUT /api/cases/{id}/fee`) or its advance, so "change the fee in X's case from 1,500 to 2,000" is never read as a payment. A question about one detail of one case ("what is the fee for X's case?", "which court is it in?", "who is their advocate?") is answered from that case's file (`case_status`); a detail not in the diary is said to be missing, never guessed.

**Questions, rate limits and the other side (2026-12-13, PR #71):** Groq rate limits never slow the mic (cool-down per key and model, `LAWTION_LLM_MODEL_FAST`, a repeat cache: `providers/limits.py`); money and tasks answered by templates; the new-case card reads allegations by their usual names, whose phone is whose and the other side's advocate; a reading that overruled a rule gets the AI check. The diary agent for off-script questions (**D61, approved 2026-12-13**) amends principle 5 for those questions only: fixed read-only tools, max 3 steps, every fact checked against the diary.

**Proposed, not signed off:** Railway hosting, database changes (sessions, action log), web push beyond the 7 pm fee reminder (D39 and D43 are used for that one only, D58), the UPI page (ARCHITECTURE §20).

**Known issues:** the session cookie is the workspace UUID (fix proposed, D42); `matching/cases.py` matches script names through the Latin view and a sound key (2026-12-11, ARCHITECTURE §8.6), but still misses a few (Joseph as ஜோசப்), and its near-miss rule lets Rajesh/Ramesh/Rakesh find each other when only one is in the diary (ARCHITECTURE §8.6).

## Conventions

- **TypeScript:** strict, no `any`, Biome. Feature folders own their components, hooks and state.
- **Python:** Ruff, pyright, full type hints, Pydantic models at every boundary, async all the way down.
- **Tests:** engine, extraction, matching and messaging changes need eval lines or unit tests. Never lower eval accuracy without saying so in the PR. Eval and training data are fictional and hand-checked; never real transcripts.
- **Mobile:** touch targets ≥ 48 px, primary actions in the bottom third, high contrast, every voice action has a tap equivalent.
- **Env vars:** `LAWTION_` prefix (`server/src/lawtion/config.py`), except `DATABASE_URL` / `DATABASE_URL_UNPOOLED` injected by hosts. Every new var goes in `.env.example` with a comment and a safe default. `LAWTION_PORT` and `LAWTION_DB_PORT` are for docker compose only.
- **Dependencies:** add with `uv add` / `pnpm add`; never hand-write versions. Don't `pnpm approve` blocked install scripts without a reason.
- **Git:**
  - Long-lived branches, all lowercase, CI on every push. **Never delete them** (don't tick "delete branch" when merging):

    | Branch | What goes in it |
    |---|---|
    | `main` | Everything combined and tested |
    | `web-frontend` | `web/**` |
    | `ai-voice` | `server/src/lawtion/{understand,extraction,matching,corrections,messaging,speech,providers,eval}`, `fixtures/eval` |
    | `backend-api` | `server/src/lawtion/{api,db,domain,main.py,config.py}`, `server/migrations`, `fixtures/seed`, Dockerfile, compose, CI, deploy config |
    | `platform-deploy` | **What's live.** Only receives PRs from `main` once `main` is green; never commit to it directly |
  - Start each day by merging `main` into your branch. Merge into `main` often with a PR, CI green and a merge commit.
  - A cross-area change lands in order: the contract (`schemas.py`, on `backend-api`) reaches `main` first, then the other branches pull `main` and build on it.
  - Going live: PR `main` → `platform-deploy`, then deploy (steps in ARCHITECTURE §18).
  - Plain commit messages, title `[ Type ] brief line`. **Never add `Co-Authored-By: Claude` or any other AI-attribution trailer.**
