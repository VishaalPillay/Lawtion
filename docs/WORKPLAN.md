# LAWTION: Work plan

Each person owns one **workstream** end to end: their code, tests and docs. The workstreams meet at one contract, the **OpenAPI schema** (generated TS client) and the **`HearingDraft`** model in `server/src/lawtion/domain/schemas.py`.

> From 2026-11-30 (Vishaal out): Karur owns B and C, Nikhil owns A, and they review each other's PRs.

| Workstream | Owner | Owns (paths) | In one line |
|---|---|---|---|
| **C: Platform & integration** | **Karur** (was Vishaal) | `server/src/lawtion/{api,db,main.py,config.py}`, `server/migrations`, `Dockerfile`, `docker-compose.yml`, `.github/`, deploy, `fixtures/seed` | Contract, data, sessions, deploy, e2e tests, demo |
| **A: Voice & PWA client** | **Nikhil** | `web/**` | Everything the lawyer touches and hears on the phone |
| **B: Intelligence** | **Karur** | `server/src/lawtion/{extraction,matching,corrections,messaging,speech,providers,eval}`, `fixtures/eval` | Turning speech into correct fields and the client message |

Why the lead takes C: C touches every seam (contract, DB, integration, deploy, demo), so the person making cross-cutting calls also owns the glue. Swap if the team prefers.

---

## Milestones

Rule from the concept: **nothing in P1 starts until P0 works end to end.**

| # | Milestone | Done when |
|---|---|---|
| **M0** | Everyone running | All 3 run `docker compose up` and the dev servers, and have read CLAUDE.md |
| **M1** | **P0 contract frozen** | Every P0 endpoint exists with its Pydantic request and response models (stub data is fine), and `pnpm gen:api` is committed. **A and B are unblocked.** |
| **M2** | P0 with typing | Typed update → real extraction → editable confirm card → saved to the diary → Tamil/Hindi/English message → WhatsApp share |
| **M3** | P0 with voice | Same flow by speaking: Sarvam streaming when a key is set, Web Speech API with no key, typing always available. Works on a real Android **and** a real iPhone |
| **M4** | P1 | Voice corrections, choosing between similar cases, offline outbox |
| **M5** | P2 + demo-ready | Spoken daily briefing, hosted on Vercel, eval ≥ target, demo script rehearsed |

**Status (2026-11-30, submission day):** the features of M1 to M5 are built and merged; the app is hosted at https://lawtion.vercel.app; the eval is at 100% on every field. What's left is listed in each workstream's status below.

---

## C: Platform & integration (Karur; was Vishaal)

**First PR (M1, unblocks everyone):** the P0 contract. In `domain/schemas.py` + `api/`, add these with request/response models, returning stub data where logic isn't ready:
- `POST /api/session/demo`
- `GET /api/cases`, `GET /api/cases/{id}`
- `POST /api/hearings` (confirm & save)
- `POST /api/hearings/{id}/message`
- `GET /api/tasks`, `PATCH /api/tasks/{id}`

Then run `pnpm gen:api` and commit.

Then:
1. **Demo sessions:** `POST /api/session/demo` creates a workspace and seeds it from `fixtures/seed/demo.yaml`. The httpOnly cookie is resolved to `workspace_id` in a dependency, and every query is scoped by it.
2. **Cases API:** list, search (pg_trgm), and detail with hearing history and open tasks.
3. **Save:** `POST /api/hearings` validates the confirmed draft, then writes the hearing, its tasks and the correction audit in one transaction. It's the only write in the core flow.
4. **Tasks API**, plus `GET /api/briefing?date=` (P2), grouped by court hall.
5. **Privacy:** `DELETE /api/workspace`, an AI-consent flag on the workspace, and no PII in logs.
6. **Deploy:** Vercel (container runtime, Hobby) running the root Dockerfile, with Neon Postgres from the Vercel Marketplace; Render free as the fallback.
7. **Playwright e2e** (Pixel 7 and iPhone profiles, fake mic audio) covering the M2 and M3 flows; add it to CI.
8. **Integration owner:** reviews contract PRs, keeps CLAUDE.md and ARCHITECTURE.md current, and owns the demo script.

**C status (2026-11-29, merged to `main`):**
- Done: items 1–5. Postgres storage behind every P0 route, demo sessions seeded in court days, the intelligence wired into the routes (extract, correct with the AI fallback, messages, STT, workspace and consent), and the web app connected to the API.
- Playwright e2e (7) done: `web/e2e`, run by CI's `e2e` job on Pixel 7 and iPhone 14 viewports (Chromium; WebKit can't fake a mic, so iOS still needs a device test). The fake mic plays `e2e/fixtures/adjourned.wav` through the real AudioWorklet; the test plays the `/ws/stt` server side, so no key is needed. `E2E_LIVE_STT=1` runs the same flow against a real STT key. Run locally: `pnpm build && pnpm e2e` (Postgres up, `PW_CHANNEL=chrome` to use the installed Chrome).
- Deploy (6) done (2026-11-30): https://lawtion.vercel.app. Vercel's container runtime builds the root Dockerfile as is (`PORT=3000` set in the project's env); Neon (free, us-east-1, same region as the function) is wired in through `DATABASE_URL_UNPOOLED`, which the server prefers, and its `sslmode`/`channel_binding` options are rewritten for asyncpg. Checked on the URL: the image runs and migrates, the zero-key flow and all e2e tests pass against it (`E2E_BASE_URL=https://lawtion.vercel.app pnpm e2e`), and `/ws/stt` works (WebSockets work on the container runtime). Redeploy: `vercel deploy --prod` from the repo root (the project isn't linked to GitHub). Keep it warm the day before judging: `gh variable set KEEP_WARM --body true` turns on `.github/workflows/keep-warm.yml`, plus a cron-job.org job on `/api/health` every 10 minutes.
- Since then: item numbers on the cause list (migration `0003`), recording that an update was shared (`POST /api/hearings/{id}/shared`), and the whole diary in one call (`GET /api/diary`), all merged 2026-11-30.
- `docker-compose.yml` gives Postgres no fixed host port unless `LAWTION_DB_PORT` is set (D29): a fresh clone failed to start beside a local Postgres on 5432. For local dev, put `LAWTION_DB_PORT=5432` in `.env`.

## A: Voice & PWA client (Nikhil)

**Can start immediately** against the existing `/api/drafts/extract` and `/api/capabilities`.
1. **Confirm card (M2):** every field is editable, with status colours (amber = inferred/ambiguous, red = missing), the full date with weekday and year, tasks grouped by owner, and an expandable transcript. **Confirm & save** stays blocked while the next date is ambiguous, unless the outcome is disposed or reserved.
2. **Case picker:** shows matched, ambiguous (choose one) or none (search or quick-add).
3. **Client update screen:** the regional message with its English gloss, editable, then **Share on WhatsApp** (`wa.me` link or Web Share API). It is never sent automatically.
4. **Today / Cases / Case detail / Tasks screens** on TanStack Query, with the cache persisted for offline reading.
5. **Voice capture (M3):** `lib/audio`.
   - an AudioWorklet producing a 16 kHz PCM stream and a level meter
   - a WebSocket client for `/ws/stt` with live partial transcripts
   - Web Speech API fallback when no key is set
   - typing always available
   - follow the iOS rules in `web/src/lib/audio/README.md`
6. **PWA polish:** an "update available" toast, an Android install prompt, an iOS "Add to Home Screen" sheet, and haptics.
7. **Offline outbox (M4):** Dexie queue, drained on `online` and on app open, with a "2 updates waiting" banner.
8. **Real-device testing every week:** Android Chrome, and iOS in both the Safari tab and installed mode.

**A status (2026-11-30, merged to `main`):**
- Done: items 1–7. Confirm card with voice fixes and Undo, case picker, client update with WhatsApp share (recorded as shared), Today / Cases / case detail / Tasks / Briefing on the API, voice capture (our `/ws/stt` stream, the phone's recognition with no key, typing always), welcome, Settings, PWA polish and the offline outbox. All Style 2 Calm with the court-desk law layer.
- Real devices (8): the team spoke every test update into the app on a phone. WebKit can't fake a mic in Playwright, so iOS is covered by hand, not in CI.

## B: Intelligence (Karur)

**Can start immediately.** It's pure Python, and `uv run lawtion-eval` is your scoreboard.
1. **Eval set first:** grow `fixtures/eval` to 20+ fictional updates. Cover every outcome, dates without years, relative dates ("next Monday"), several tasks per owner, Indian English phrasing, and Tanglish. Record `.wav` files for the STT comparisons later.
2. **Rule extractor (M2):** `extraction/rules.py`.
   - dateparser plus the court-phrase lexicon ("posted to", "stood over to", "reserved for orders", "disposed")
   - outcome and purpose keywords
   - task-owner cues ("opposite party has to", "I need to", "client should bring")
   - **every value carries `evidence`**; an inferred year sets the status to `inferred`
3. **Case matching:** `matching/` normalises case numbers and fuzzy-matches party names (rapidfuzz in Python, or pg_trgm through C's query helper). When it isn't sure, it returns several candidates.
4. **Client messages (M2):** `messaging/`.
   - Jinja2 templates for ta/hi/en
   - Babel date formatting ("15 ஜனவரி 2027")
   - a phrase lexicon for common client tasks
   - an English gloss
   - a validator that checks the date and names match the facts
5. **Providers (M3):**
   - `providers/` interfaces
   - the Sarvam STT realtime relay behind `/ws/stt`, plus batch `/api/stt`
   - Sarvam Translate
   - an LLM extractor via PydanticAI (OpenAI/Gemini/Sarvam) that merges into the rules result, with a **grounding check**
6. **Voice corrections (M4):** `corrections/` uses a rule grammar first ("change the date to …", "change the outcome to …"), with the LLM as fallback. It returns a patch applied to the draft.
7. **Provider benchmark:** run the eval with each key and record the results in the ARCHITECTURE.md decision log. That's how the default models get picked.

**B status (2026-11-29, merged to `main`):**
- Done, tested offline: 25 eval fixtures; rule extractor (eval 100% next date / outcome / task owner, task precision 100%, purpose 87%, ~3 ms); case matching; ta/hi/en client messages with gloss + validator; voice-correction grammar with an LLM fallback; grounding + merge; LLM extractor; Sarvam STT (batch + realtime relay), Translate and TTS; provider factory.
- **ML layer** (`extraction/classifier.py`, `combine.py`): two small trained classifiers (outcome; task owner) sit between the rules and the LLM. Trained on ~3,600 Groq-generated, judge-checked fictional examples; tested on 260 hand-written ones never trained on. Hold-out: outcome 39% (rules) -> 85% combined with 3 silent errors; task owner 89% (15 silent errors) -> 93% combined with 2. The LLM is called only when rules and model are unsure (`llm_policy="when_unsure"`). Retrain: `uv run lawtion-ml-train`.
- Live API test on 15 unseen updates: outcome 13/15 rules + ML, 14/15 with Groq when unsure; every spoken next date found.
- Spoken on a phone (2026-11-30): the team spoke every test update above (the 25 eval fixtures, the 260 hold-out updates and the 15 live ones) into the app on a phone, nothing typed. These are the numbers quoted in the pitch deck.
- Not yet: `.wav` recordings stored in `fixtures/eval` (the spoken runs kept no audio, as the app never stores it), native-speaker review of the Tamil/Hindi templates.
- Groq is configured in `config.py` (`LAWTION_GROQ_API_KEY`, `LAWTION_LLM_PROVIDER=groq`).
- Model-only tasks are skipped for case titles, negations and "today" statements with no duty word (`combine.could_be_task`); the eval's task precision is back to 100%.
- Server messages name the hearing's own day unless it was today.
- **Voice without Sarvam:** Groq Whisper STT (`providers/groq.py`) for batch `/api/stt` and live `/ws/stt` (`speech/chunked.py`). Tested end to end in headless Chrome with a fake mic playing synthesized speech: live partials on screen, auto-stop, confirm card, save, Tamil client message. The web client now sends one `stop` per session.
- A single spoken party name ("the Lakshmi partition suit") now offers that case in the picker instead of matching nothing; it is never attached without the lawyer.
- Eval at 100% on every field (purpose too): witness examinations ("PW3 was examined") read as heard; a negation only cancels words in its own clause; part-heard evidence keeps its side ("Plaintiff evidence"); an AI-only date is dropped when the case is disposed.
- **Wiring for C** (functions are ready; routes are C's):
  - `/api/drafts/extract`: `extract(req, cases=[CaseRecord...], llm=get_llm(settings), ai_consent=workspace.ai_consent)`
  - `/api/drafts/correct`: `await corrections.correct(draft, utterance, today=..., llm=get_llm(settings), ai_consent=...)` → `CorrectionResult` (wired)
  - `/api/hearings/{id}/message`: `messaging.facts_from_draft(...)` then `await draft_client_message(facts, lang, translator=get_translator(settings))`
  - `/api/stt`: `get_stt(settings).transcribe(audio, language=..., mime=...)`; `/ws/stt`: `providers.sarvam.relay_realtime(chunks, send, api_key=..., language=...)`

---

## Dependencies (who waits on whom)

```
C: P0 contract (M1) ──► A: real screens against generated types
                    └─► B: knows the shapes to return
B: rules extractor ───► A: confirm card shows real fields (works on stubs before that)
B: /ws/stt relay ─────► A: live transcript (A builds the Web Speech fallback first)
C: save + cases API ──► A: diary screens
B: messaging ─────────► A: client update screen
```

Rule: **change the contract first, in its own small PR**, reviewed by the person who consumes it. Then build on both sides.

## Working agreement

- **Branches:** long-lived, one per area: `web-frontend`, `ai-voice`, `backend-api`, plus `main` (everything combined) and `platform-deploy` (what's live, fed only from `main`). Merge `main` into your branch daily; PR your branch into `main` every day or two (CI green, one teammate reviews, merge commit, never delete the branch). Details under "Git" in CLAUDE.md.
- **Ownership:** don't edit another workstream's paths without telling the owner. Shared files (`schemas.py`, CLAUDE.md) change by PR.
- **Data:** fictional only. Never commit real client data or API keys.
- **Commits:** plain messages, with no `Co-Authored-By` or AI attribution lines.
- **Sync:** a 10-minute daily check-in covering what merged, what's blocked, and what changes in the contract.
