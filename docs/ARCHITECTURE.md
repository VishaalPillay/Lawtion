# LAWTION: System Design

> **v2, rewritten 2026-12-10.** This is the single source of truth for what LAWTION is, how it works, the stack, the data, the APIs, who owns what and what comes next. It replaces v1 and `docs/WORKPLAN.md`.
>
> Change it by PR, in the same PR as the code, and record every decision in the [decision log](#20-decision-log).

## How to read this document

Every feature, table, endpoint and component carries a status tag:

| Tag | Meaning |
|---|---|
| **[BUILT]** | In `main` today, tested and running at https://lawtion.vercel.app |
| **[NEXT]** | Agreed for the final-round version (2026-12-09 plan). Not built yet |
| **[LATER]** | Agreed as useful, deliberately out of the final-round version |
| **[PROPOSED]** | A technical recommendation the team has not signed off yet. See §20, "Proposed decisions" |

If code and this document disagree, the code is the truth for **[BUILT]**, and this document is the truth for **[NEXT]**. Fix whichever one is wrong.

## Contents
1. [The product in one page](#1-the-product-in-one-page)
2. [Requirements and constraints](#2-requirements-and-constraints)
3. [Feature list](#3-feature-list)
4. [User flows](#4-user-flows)
5. [System architecture](#5-system-architecture)
6. [Tech stack](#6-tech-stack)
7. [The mic pipeline: speech to text](#7-the-mic-pipeline-speech-to-text)
8. [The mic pipeline: understanding](#8-the-mic-pipeline-understanding)
9. [Answering questions](#9-answering-questions)
10. [Money: your diary is your bill](#10-money-your-diary-is-your-bill)
11. [Client messages](#11-client-messages)
12. [Notifications and the scheduler](#12-notifications-and-the-scheduler)
13. [Data model](#13-data-model)
14. [API](#14-api)
15. [Frontend](#15-frontend)
16. [Offline](#16-offline)
17. [Privacy and security](#17-privacy-and-security)
18. [Deployment and operations](#18-deployment-and-operations)
19. [Testing, eval and quality gates](#19-testing-eval-and-quality-gates)
20. [Decision log](#20-decision-log)
21. [Team, ownership and roadmap](#21-team-ownership-and-roadmap)
22. [Scale, risks and what to revisit](#22-scale-risks-and-what-to-revisit)
23. [Open questions](#23-open-questions)
24. [Glossary](#24-glossary)
25. [Sources](#25-sources)

---

## 1. The product in one page

**LAWTION, "your voice munshi"**, is a voice-first court diary for **one district-court lawyer working alone** in India, in **criminal**, **civil** (including small-business disputes) and **family** practice. It was built for the Scaler × Wispr "India Runs on Voice" hackathon (theme: livelihoods and small business) and is in the final round.

**Why these lawyers:**
- About 4.77 crore cases were pending in district courts at the end of 2025, roughly 88% of India's backlog.
- Most hearings last minutes and end with a new date.
- A solo lawyer carries roughly 50–400 open files and 5–25 hearings a day. These are research estimates, still to be checked with real lawyers.
- Their pain is not the law. It is dates that change, clients who keep calling for updates, and chasing fees.

**The idea: one screen, one mic.** The lawyer talks; LAWTION works out what they meant and does one of five things:

| The lawyer says | LAWTION understands | What happens |
|---|---|---|
| "New case, Murugan against Selvam, property dispute, client speaks Tamil, fee 15,000, 5,000 paid today" | **New case** | Builds the case file, detects criminal/civil/family, records the fee agreement and the advance |
| "Murugan case adjourned to 14th January for evidence, client to bring the sale deed" | **Hearing update** | Updates the case file, adds the appearance fee, drafts the client's message in their language |
| "Murugan paid 2,000" | **Payment** | Records it on that case's account |
| "What do I have tomorrow?" / "Who owes me money?" | **Question** | Answers out loud, from the diary only |
| "Change the other side's name in Murugan's case from Selvam to Ravi" | **Change a detail** (D62) | Shows the case, the old value and the new one; changes the case on the lawyer's tap, keeping the old value in its history |

If LAWTION is not sure what was meant, it asks one short question with two buttons. It never guesses.

### Product guardrails (non-negotiable; also in `CLAUDE.md`)
LAWTION is an administrative and communication assistant, **not an AI lawyer**. Never build features or prompts that:
- give legal advice, predict outcomes or decide strategy
- draft petitions or pleadings, or file anything with a court
- **invent** court orders, directions, dates, parties or amounts: every extracted value must be traceable to what the lawyer said
- **save anything without the lawyer's tap**: "automatic" means LAWTION fills the card; the lawyer taps Save
- **send any client message automatically**: sharing is always the lawyer's own tap, from their own WhatsApp
- put case facts (allegations, evidence) in client messages: messages carry dates, next steps, what the client must do and fees only

Unknown or ambiguous values are **flagged, never guessed**. Dates are always shown in full with the weekday and year, and an inferred year is highlighted. Questions are answered **only from the diary**; "What should I argue?" gets "I can only help with your diary."

### The demo for the judges (about 3 minutes, one mic throughout)
1. A new client walks in. The lawyer speaks; the case file appears, marked as a family case, with the fee agreed.
2. After court. The lawyer speaks the update; the case file is updated, and a Tamil message for the client is ready, with the fee line and a UPI link.
3. That night. "What do I have tomorrow?" gets a spoken answer.
4. "Who owes me money?" gets a spoken answer with the totals.

---

## 2. Requirements and constraints

### Functional requirements
- **F1** Capture speech (or typing) from one mic button on any screen, in English, Tamil, Hindi or code-mixed speech (Tanglish, Hinglish).
- **F2** Decide the intent: new case, hearing update, payment, question, or unclear (then ask).
- **F3** For writes (new case, hearing update, payment): show a confirm card with every field, its status and its evidence; allow fixes by tap or voice; save only on the lawyer's tap.
- **F4** For questions: answer from the lawyer's own diary, spoken and on screen.
- **F5** Draft a client message in the client's language from confirmed fields only; the lawyer shares it on WhatsApp by tap.
- **F6** Track fees: agreement at intake, automatic accrual per saved hearing or stage, payments by voice, balances, earnings, receipts.
- **F7** Day view: each day's cases with a short note per case, tasks due and fees due.
- **F8** Notify the lawyer: the evening check for hearings with no update, tomorrow's hearings, a client who must appear, tasks due, unpaid fees, dates that passed with nothing recorded.
- **F9** Delete everything on request.

### Non-functional requirements
| Requirement | Target |
|---|---|
| Speed | ~2–3 s from the lawyer stopping speaking to the card or spoken answer. Mic live ≤ 300 ms after tap. Rules-only extraction ≤ 200 ms. LLM path ≤ 2.5 s p95. DB part a few tens of ms |
| End-to-end | Mic tap to confirmed entry in about 20 s, including the speaking |
| Zero-key | `docker compose up` on port 3000, no `.env`, no API keys: the whole core flow works (rules, classifiers, the phone's own speech recognition or typing). Key-only features show "key not set" and never crash |
| Devices | Mobile only. Android Chrome and iOS Safari treated equally, as a tab and installed to the home screen |
| Honesty | Every extracted value carries a status and evidence; nothing reaches the diary unconfirmed |
| Privacy | DPDP Act 2023: no audio stored, no PII in logs, nothing to an AI provider without the workspace's consent, delete-all, fictional demo data |
| Availability | Single always-on app instance; an outage is an inconvenience, not data loss (point-in-time recovery on the DB) **[PROPOSED]** |
| Cost | Hosting roughly $20 a month **[PROPOSED]**; AI usage a few rupees per lawyer per day (§22) |

### Constraints
- **Team:** 3 developers (Vishaal lead, Nikhil web, Karur intelligence + platform), each working with Claude. Final round is soon: simple, proven choices beat clever ones.
- **Stack is locked** (§6): FastAPI + Postgres + React PWA. Changing it needs a decision-log entry.
- **Hackathon repo rules:** public repo, `docker-compose.yml` at the root, app on port 3000, starts with no `.env`, core flow with zero keys.
- **Contract first:** API shapes and `HearingDraft` (and the new draft models) change in their own PR, then `pnpm gen:api`, then the work on top.

---

## 3. Feature list

| # | Feature | When the lawyer uses it | What they get | Status |
|---|---|---|---|---|
| 1 | **One mic** on the home screen | Any time | One button for every job | Mic: [BUILT] for hearing updates. Routing to four intents: [BUILT] on the server (temporary rules); the screens: [NEXT] |
| 2 | **Home screen = today** | Opening the app | Today's hearings with a note each, tasks due, fees due; empty on day one with only the mic | Today page: [BUILT]. Day notes + fees: [NEXT] |
| 3 | **New case by voice** | In the chamber, right after the client agrees | A case file built from 10 s of speech: parties, client, language, type (criminal/civil/family), fee agreement, contacts. "Not filed yet" allowed | Typed form: [BUILT]. Voice intake: [NEXT] |
| 4 | **Hearing update by voice** | Walking out of the courtroom | Outcome, next date, purpose, directions, tasks with owners; fix by tap or voice; save; short entry on the case file | [BUILT]. Appearance fee: [BUILT] on the server. Summary, stage: [NEXT] |
| 5 | **Client message** | After saving a hearing | A ready message in Tamil, Hindi or English, shared on WhatsApp by one tap; optional fee line with UPI link | Message: [BUILT]. Fee line + UPI: [NEXT] |
| 6 | **Ask the diary** | Night before, corridor, a client on the phone | Spoken answers: tomorrow's cases, a case's next date, who owes me, earnings, tasks due | Briefing page with read-aloud: [BUILT]. Spoken Q&A: [NEXT] |
| 7 | **Day view with notes** | Morning, between hearings | Per day, per case: what it is for, who must appear, papers to carry | [NEXT] |
| 8 | **Money: your diary is your bill** | Intake, after hearings, when paid | Fees accrue from hearings; payments by voice; balances; receipts; a year total | Per-appearance fee, accrual, payments, "paid?", the fee reminder, the web screens and the 7 pm push: [BUILT] (D57, D58). Stages, receipts, totals: [NEXT] |
| 9 | **Evening check** | ~7 pm, as court ends | "You had 9 hearings today; 2 have no update." Passed dates flagged | [NEXT] |
| 10 | **Reminders** | Evening and morning | Push notifications to the lawyer, tied to each case; one tap to message the client from one | [NEXT] |
| 11 | **Tasks** | From hearings, ticked when done | Grouped by owner: me, client, other side | [BUILT] |
| 12 | **Cases and case detail** | Looking something up | Search by number, party, client; history of hearings, messages shared | [BUILT]. Ledger, stage, contacts on the case page: [NEXT] |
| 13 | **Voice corrections** | On the confirm card | "Change the date to 15th" | [BUILT] for hearings. For intake and payments: [NEXT] |
| 14 | **Offline** | No signal in court | Words kept on the phone, checked on the card when back online; last diary readable | [BUILT]. Day-view cache: [NEXT] |
| 15 | **Settings and privacy** | Rarely | AI consent switch, provider status, install the app, delete all | [BUILT]. Notification settings, UPI ID: [NEXT] |
| 16 | **Demo diary** | Judges opening the URL | A fictional, seeded diary that starts on its own | [BUILT]. Seeded fees/payments: [NEXT] |
| 17 | **Welcome / install** | First open | Story-format intro, install prompts | [BUILT] |
| 18 | Clash handling, handing a hearing to a colleague | | | [LATER] |
| 19 | Juniors and clerks sharing the diary | | | [LATER] |
| 20 | Per-practice tools: custody and default-bail countdown, bail conditions, cheque-bounce countdown, summons tracking, maintenance record | | | [LATER] |
| 21 | Real sign-in (phone OTP), court holiday calendar, Tamil read-aloud, eCourts CNR import | | | [LATER] |

---

## 4. User flows

### 4.1 The lawyer's day (the loop the product serves)
```mermaid
flowchart LR
  A[Client meeting<br/>chamber] -->|speak: new case| B[Case file]
  B --> C[Night / morning<br/>'What do I have tomorrow?']
  C --> D[Court day<br/>day view + notes]
  D -->|after each hearing: speak| E[Hearing saved<br/>fee accrued]
  E --> F[Client message<br/>shared by tap]
  E --> G[Corridor: 'Murugan paid 2,000']
  F --> H[Evening check<br/>push notification]
  G --> H
  H -->|fill gaps by voice| D
  H --> C
```

### 4.2 The one-mic master flow **[NEXT]**
```mermaid
flowchart TD
  M[Lawyer taps mic] --> S{STT available?<br/>key + consent}
  S -- yes --> W[Stream PCM over WS /ws/stt<br/>live partials]
  S -- no --> P{Phone recognizer?}
  P -- yes --> WS[Web Speech API]
  P -- no --> T[Typing]
  W --> X[Final transcript]
  WS --> X
  T --> X
  X --> R[POST /api/understand<br/>router: rules + classifier]
  R --> U{Sure?}
  U -- no, key + consent --> L[LLM: intent + fields<br/>one structured call]
  U -- yes --> I
  L --> I{Intent}
  I -- unclear --> Q[Ask: 'New case, or an update to Murugan's case?'<br/>two buttons]
  Q --> I
  I -- new_case --> C1[New-case card]
  I -- hearing_update --> C2[Hearing card]
  I -- payment --> C3[Payment card]
  I -- question --> A1[Answer: spoken + on screen<br/>nothing saved]
  C1 & C2 & C3 --> FIX[Fix by tap or voice<br/>POST /api/drafts/correct]
  FIX --> SAVE[Lawyer taps Save<br/>one transaction, action_id]
  SAVE --> MSG[Client message offered<br/>hearing + payment receipt]
```

The rules layer fills the card in under a second. When the LLM runs, its values update the card a moment later, field by field, with disagreements flagged (§8.4).

### 4.3 New case by voice **[NEXT]**
```mermaid
sequenceDiagram
  actor L as Lawyer
  participant W as PWA
  participant S as Server
  participant DB as Postgres
  L->>W: tap mic, speak the case (~10 s)
  W->>S: WS /ws/stt (PCM) → final text
  W->>S: POST /api/understand {transcript, today}
  S-->>W: {intent: new_case, new_case: NewCaseDraft}
  W->>L: card: parties, client, phone, language, type (inferred), fee, advance, contacts, missing fields red
  L->>W: fix phone by typing / "the client's number is ..."
  L->>W: tap Save
  W->>S: POST /api/cases {intake, action_id}
  S->>DB: BEGIN, action_log, client, cases, case_contact, fee_agreement (+instalments), ledger payment for the advance, COMMIT
  S-->>W: CaseDetail
  W->>L: case file open, offer receipt for the advance
```
- **Add by voice** [BUILT] (2026-12-13). The new-case card's voice button adds to the same card instead of starting over: the web keeps the card and the lawyer's own changes, sends the card's words with the new ones and `context.screen = "new_case"`, and the engine reads them as a new case without routing (no "which did you mean?"). The lawyer's changes stay on top of the new reading; if the read fails or there is no signal, the card comes back as it was. The engine also honours `screen = "payment"`; the payment card's voice button still starts over.
- **Case number is optional** [BUILT] (2026-12-13). Intake usually happens before filing; the number is added on the case page once it is filed [BUILT]; `filed_on` and adding the number by voice are [NEXT] ("Murugan case number is OS 412 of 2026").
- **Case type** is detected from words like bail, FIR, 498A, NI Act/cheque bounce → criminal; divorce, maintenance, custody, DV → family; suit, injunction, partition, recovery, rent → civil. Shown as **inferred** until the lawyer confirms. Family matters with a criminal side (498A, DV) are flagged for the lawyer to choose.
- **Phone numbers and amounts** are the hardest things for speech engines: the card highlights them, and typing is one tap away.

### 4.4 Hearing update **[BUILT]**, with fees and stage **[NEXT]**
```mermaid
sequenceDiagram
  actor L as Lawyer
  participant W as PWA
  participant S as Server
  participant DB as Postgres
  L->>W: speak the update
  W->>S: POST /api/understand (today: /api/drafts/extract)
  S->>S: rules → classifiers → LLM if unsure → grounding → merge → case match
  S-->>W: HearingDraft (fields with status + evidence, case candidates, flags)
  W->>L: confirm card, "₹1,500 added to the bill" (untick on a boycott day)
  L->>W: fixes, then Save
  W->>S: POST /api/hearings {confirmed, action_id, appeared}
  S->>DB: BEGIN, action_log, lock case, hearing + tasks, appearance_fee, stage instalments, next_date forward-only, COMMIT
  S-->>W: HearingEntryOut
  W->>S: POST /api/hearings/{id}/message {language}
  S-->>W: message + English gloss (+ fee line, UPI link)
  L->>W: Share on WhatsApp (wa.me) → POST /api/hearings/{id}/shared
```
- If the lawyer tapped one case on Today but spoke about another, the card asks which and blocks saving until they pick **[BUILT]**.
- Save is blocked while the next date is ambiguous, unless the outcome is disposed or reserved **[BUILT]**.

### 4.5 Payment **[NEXT]**
```mermaid
flowchart LR
  A["'Murugan paid 2,000 by UPI'"] --> B[Router: payment]
  B --> C[Match client → open cases]
  C -->|one case| D[Payment card: client, case, ₹2,000, UPI, today]
  C -->|several| E[Ask which case]
  E --> D
  C -->|same amount in last 24 h| W[Warn: already recorded at 11:05?]
  W --> D
  D -->|Save| F[ledger: payment -2,00,000 paise<br/>receipt no. 17]
  F --> G[Offer receipt message to the client]
```

### 4.6 Question **[NEXT]**
```mermaid
sequenceDiagram
  actor L as Lawyer
  participant W as PWA
  participant S as Server
  participant DB as Postgres
  L->>W: "What do I have tomorrow?"
  W->>S: POST /api/understand
  S->>S: router → question, map to QueryType day_schedule(date = next court day)
  S->>DB: fixed, workspace-scoped query
  DB-->>S: rows
  S->>S: answer from template (LLM may only rephrase the rows)
  S-->>W: {answer_text, items[], speech_lang}
  W->>L: speaks it (Groq / Sarvam voice, else phone voice) and shows it
```
Questions write nothing and are never logged with their transcript.

### 4.7 Evening check and reminders **[NEXT]**
```mermaid
sequenceDiagram
  participant T as Scheduler tick (every 60 s, in the app)
  participant DB as Postgres
  participant P as Push service (FCM / APNs web push)
  actor L as Lawyer's phone
  T->>DB: pg_try_advisory_lock, workspaces whose local time passed evening_check_at
  T->>DB: INSERT notification (dedup_key evening_check:2026-12-10) ON CONFLICT DO NOTHING
  T->>DB: claim due rows FOR UPDATE SKIP LOCKED
  T->>P: web push (VAPID), text without client names
  P-->>L: "2 hearings today have no update"
  L->>L: tap → app opens on the day view → speak the missing updates
```

### 4.8 Offline **[BUILT]**
```mermaid
flowchart LR
  A[No signal] --> B[Speak or type]
  B --> C[Words kept in Dexie outbox<br/>'Kept on this phone']
  C --> D[Today: 'N waiting on this phone']
  D -->|online again, Check now| E[Confirm card as usual]
  E -->|Save| F[Leaves the outbox]
```
Nothing is extracted or saved in the background. iOS has no Background Sync, so the app checks the outbox on open and on the `online` event.

---

## 5. System architecture

### 5.1 Components
```mermaid
flowchart TB
  subgraph Phone["Phone: PWA (React 19), Android + iOS"]
    UI[Screens: Home/Day, Capture, Confirm card,<br/>Cases, Tasks, Money, Settings]
    AUD[lib/audio: getUserMedia → AudioWorklet 16 kHz PCM<br/>Web Speech fallback, typing]
    OFF[lib/offline: Dexie outbox + diary copy]
    SW[Service worker: app shell, update prompt,<br/>push handler NEXT]
  end
  subgraph Server["Server: one FastAPI app on :3000 (Docker)"]
    SPA[spa.py: serves the built SPA]
    API[api/: REST routes + WS /ws/stt]
    SPEECH[speech/ + providers/: STT relay, chunked Whisper]
    ROUTER[router/ NEXT: intent decision]
    EXT[extraction/: rules → classifiers → LLM → grounding → merge]
    MATCH[matching/: case + name matching]
    CORR[corrections/: voice fixes]
    ASK[answers/ NEXT: fixed query types → answer]
    MONEY[money/ NEXT: agreements, accrual, ledger, receipts]
    MSGS[messaging/: templates, translation, gloss, fee line]
    BRIEF[briefing/: next court day by hall]
    SCHED[scheduler/ NEXT: tick, notifications, web push, demo sweep]
    DBL[db/: SQLAlchemy models, queries, seed]
  end
  subgraph Ext["External (all optional, behind key + consent)"]
    SARVAM[Sarvam: Saaras STT, Translate, Bulbul TTS, Sarvam-105B]
    GROQ[Groq: Whisper STT, GPT-OSS LLM, Orpheus TTS]
    ALT[OpenAI / Gemini: alternates]
    PUSH[Web push services]
  end
  PG[(Postgres 17 + pg_trgm)]
  UI --> API
  AUD -->|WS /ws/stt| API
  SW -.-> PUSH
  API --> SPEECH --> SARVAM & GROQ
  API --> ROUTER --> EXT --> MATCH
  ROUTER --> ASK
  EXT -->|when unsure| GROQ & SARVAM & ALT
  API --> CORR & MONEY & MSGS & BRIEF
  MSGS --> SARVAM & GROQ
  SCHED --> PUSH
  DBL --> PG
  API --> DBL
  SCHED --> DBL
```

### 5.2 Runtime topology
| | Today **[BUILT]** | Target **[PROPOSED]** (D38) |
|---|---|---|
| App | Vercel container runtime (Hobby), US East, sleeps when idle (kept warm by a cron job) | Railway, Singapore region, always on, auto-deploy from `platform-deploy` |
| Database | Neon Postgres (free), us-east-1, over the public internet | Railway managed Postgres in the same project and region, private network, point-in-time recovery |
| Scheduler | none | In-process asyncio loop in the app (D39) |
| Local / judges | `docker compose up`: `app` + `db` (postgres:17) | unchanged |

One origin serves the SPA, `/api/*` and `/ws/*`, so there is no CORS and the PWA scope stays simple (D6).

### 5.3 Core principles
1. **Field-level honesty.** Every extracted value is `Extracted[T] = {value, status: ok | inferred | ambiguous | missing, evidence, note}`. A grounding check marks any LLM value not traceable to the transcript as ambiguous.
2. **Rules first, AI second.** Rules and small trained classifiers always run and work alone. The LLM runs only when they are unsure, only with a key **and** consent, and its result is merged field by field; disagreement is flagged, not silently resolved.
3. **Stateless until confirmation.** `/api/understand`, `/api/drafts/*` never write. Only confirmed actions persist, each in one transaction, each with its audit record.
4. **Providers behind interfaces** (`SttProvider`, `LlmProvider`, `Translator`, `TtsProvider`), chosen by env. Model IDs come from env, never code.
5. **Multi-tenant from day one.** Every row carries `workspace_id`; every query is scoped by the workspace resolved from the session, never by an id the client sends.
6. **Client messages only from confirmed fields.** Template first, translation second, English gloss for the lawyer.
7. **Fixed actions, not an open-ended agent.** The mic does one of five known things (the fifth, changing a case detail: D62); the AI never runs free-form database queries (D35).

---

## 6. Tech stack

### 6.1 Frontend: `web/` [BUILT]
| Concern | Choice |
|---|---|
| Framework | React 19, Vite, TypeScript strict (stay on TS 6.x: TS 7 breaks openapi-typescript, D8) |
| Styling | Tailwind CSS v4, shadcn/ui; Nikhil's Style 2 Calm + the court-desk law layer (D11, D12, D20) |
| Routing / server state | TanStack Router; TanStack Query with `networkMode: "always"` |
| Local state | Zustand (capture state machine) |
| On-device storage | Dexie (IndexedDB): outbox + last diary copy |
| PWA | vite-plugin-pwa (injectManifest, Workbox), `registerType: "prompt"` |
| API client | openapi-typescript + openapi-fetch, generated into `web/src/lib/api/` (never hand-edited) |
| Audio | getUserMedia → AudioWorklet (16 kHz Int16 PCM + level) → WebSocket; Web Speech API fallback |
| Hero visual | WebGL glass mic (`components/glass/`) with a plain fallback |
| Fonts | Self-hosted Federo, Host Grotesk, Noto Sans Tamil, Noto Sans Devanagari, Doto, Caveat |
| Quality | Biome, Vitest + Testing Library, Playwright (Pixel 7 + iPhone 14 viewports, fake mic) |
| Toolchain | Node 24 LTS (`.nvmrc`), pnpm 12 |
| Planned additions **[NEXT]** | Web Push subscription in the service worker; `speechSynthesis` fallback for spoken answers |

### 6.2 Backend: `server/` [BUILT]
| Concern | Choice |
|---|---|
| Language / packaging | Python 3.13, uv |
| Web | FastAPI, uvicorn (`--proxy-headers`), Pydantic v2, pydantic-settings (`LAWTION_` prefix) |
| Database access | SQLAlchemy 2 async + asyncpg, Alembic |
| Extraction | Own date grammar (`extraction/dates.py`, D13), court-phrase lexicon, rapidfuzz, two logistic-regression classifiers shipped as JSON (D17) |
| LLM client | One httpx OpenAI-compatible client (`providers/openai_compat.py`, D14) with `response_format: json_schema` |
| Speech / translation / TTS | httpx clients in `providers/sarvam.py`, `providers/groq.py`; `websockets` for the Sarvam realtime adapter |
| Messages | Jinja2 templates per language, Babel date formatting |
| Logging | structlog (JSON in prod), never transcripts or client PII |
| Quality | Ruff (lint + format), pyright, pytest + pytest-asyncio on real Postgres |
| Planned additions **[NEXT]** | `pywebpush` (VAPID web push); no other new runtime services (D39) |

### 6.3 Database [BUILT], hosting [PROPOSED]
Postgres 17 with `pg_trgm`. Add `pg_stat_statements` **[PROPOSED]**. No Redis, no queue, no second database (D39). Details in §13.

### 6.4 AI and speech providers

All optional. Each needs its key **and** the workspace's AI consent; without them the zero-key path runs.

| Capability | Main | Backup | No key |
|---|---|---|---|
| Speech to text | **[BUILT]** (D36): one `StreamingSttProvider` interface with the diary's names as keyterms, an engine per input language (`LAWTION_STT_ROUTE`), adapters for **Sarvam Saaras v4** realtime, **ElevenLabs Scribe v3 Live** and Groq Whisper large-v3-turbo. **[NEXT]**: choosing the engines by testing with our own voices | The next engine in the chain, which hears the same audio | Phone's Web Speech API, else typing |
| Intent + extraction LLM (only when rules are unsure) | **[BUILT]** wiring (D37), model picked by env: Groq **GPT-OSS** (120B, or 20B if our eval shows it within 1 point), strict `json_schema` | **Gemini 3.5 Flash-Lite** (a different vendor), untested on a live key. Sarvam-105B is too slow for the live path: offline jobs only (checking Tamil/Hindi training data, translation backup) | Rules + classifiers only |
| Voice corrections | Rule grammar | LLM (same as above) | Rule grammar |
| Translation (client messages) | Sarvam Translate **[BUILT]** | Groq LLM (must keep the target script and every number) **[BUILT]** | Templates + phrase lexicon; unknown lines stay English and are flagged |
| Spoken answers / briefing | English: Groq Orpheus **[BUILT]**. Tamil/Hindi: Sarvam Bulbul **[NEXT]** | Phone's `speechSynthesis` | Phone's voice |
| Alternates | OpenAI, Gemini (LLM and STT) via the same interfaces | | |

Rules for every provider:
- Model IDs live in env (`LAWTION_LLM_MODEL`, `LAWTION_STT_MODEL`, …), picked from **our own eval**, not vendor claims (D7).
- A second Groq key (`LAWTION_GROQ_API_KEY_BACKUP`) is tried on rate limits.
- **Rate limits never slow the mic [BUILT] 2026-12-13** (`providers/limits.py`): a key and model that answered 429 (after the one short retry) cools down for the vendor's `retry-after` or `LAWTION_LLM_COOLDOWN_S`, whichever is longer, at most 10 min; while it cools, calls to it fail at once, so the backup key, `LAWTION_LLM_MODEL_FAST` (a second model on the same vendor with its own limits, e.g. `openai/gpt-oss-20b` on Groq) or the backup vendor answer, or the rules card stands with "AI check unavailable". The same prompt to the same model within `LAWTION_LLM_CACHE_S` is answered from memory (in-process; nothing stored or logged). Logs carry only provider, model and the cool-down length.
- Keep HTTP connections to providers open: one shared httpx client per provider, created at startup and closed at shutdown **[BUILT]** (`providers/http.py`), so a call no longer pays for a new TLS handshake (100–300 ms).
- The live LLM call has a **2 s hard timeout** (`LAWTION_LLM_TIMEOUT_S`), one retry only on a fast 429, then the backup provider inside the same 2 s; on a miss the rules card stands with the flag "AI check unavailable" **[BUILT]** (D51, D55). Hearing extraction from `/api/drafts/extract` and translation keep 8 s.
- Adding or swapping a provider means one adapter file plus a line in the registry and `.env.example`; nothing else changes.

### 6.5 Infra
| Concern | Choice |
|---|---|
| Image | One multi-stage Dockerfile: Node builds the SPA, `python:3.13-slim` serves SPA + API + WS on `$PORT` (3000); runs as a non-root user; `scripts/start.sh` runs `alembic upgrade head` then uvicorn |
| Local | `docker-compose.yml`: `app` + `db` (postgres:17); no fixed DB host port unless `LAWTION_DB_PORT` (D29) |
| Hosting | §18 |
| CI | GitHub Actions `ci.yml`: Biome, tsc, Vitest, Ruff, pyright, pytest, the eval (rules only), `alembic check`, contract drift on `web/src/lib/api/`, Playwright e2e, Docker build. `keep-warm.yml` for the Vercel era |
| Phone testing in dev | Vite on 5173 proxies `/api` and `/ws` to uvicorn on 8000; `cloudflared tunnel --url http://localhost:5173` for HTTPS |

---

## 7. The mic pipeline: speech to text

### 7.1 Engines [BUILT]
| Engine | When | Pieces |
|---|---|---|
| `stream` | `/api/capabilities` says STT is configured (key + consent) | `mic.ts` (getUserMedia → `pcm-worklet.ts`) → `sttSocket.ts` (`WS /ws/stt`) |
| `browser` | No STT, but the browser has Web Speech | `webSpeech.ts` |
| `none` | Neither | Capture goes straight to typing |

- `autoStop.ts` ends a recording after a 4 s pause following speech, after 10 s with no speech, or at 2 minutes. A mic level ≥ 0.1 counts as speech.
- If the stream fails before any words, the recording continues with the `browser` engine and the screen says so; the next tap tries the stream again.
- **Server side:** `speech/relay.py` runs one `StreamingSttProvider` session (§7.4): Sarvam realtime, or Groq Whisper re-reading the growing buffer every 3 s for live partials, slowing to every 6 s after 12 s on the free tier (`speech/chunked.py`, D24, D27) with a final pass on stop. If an engine fails, the next one hears the audio from the start (D54).
- Measured: ~1.3 s from stop to final transcript; ~18 s from mic tap to confirm card including speaking (D24).

### 7.2 `WS /ws/stt` protocol [BUILT]
```
connect   /ws/stt?lang=en-IN|ta-IN|codemix&sample_rate=16000
client →  binary: Int16 little-endian mono PCM, 16 kHz, 100 ms (1,600 samples) per frame
client →  text:   {"type":"stop"} once, when the lawyer stops; no audio after it
server →  text:   {"type":"partial","text":"…"}   the whole transcript so far, any number of times
server →  text:   {"type":"final","text":"…"}     exactly once, then the server closes
server →  text:   {"type":"error","message":"…"}  then close ("key not set", "AI consent not given", …)
```
The client queues audio until the socket opens and keeps the last partial if no final arrives within 4 s.

**Protocol additions** (D45; one round trip fewer, and the card can appear before auto-stop fires). `understood` and `patch` are [BUILT]; `preview` is [NEXT] (the hook on partials is in place); the web app does not use any of them yet:
```
connect   /ws/stt?lang=en|hi|ta|ta_en|hi_en&sample_rate=16000&case_id=<optional>
server →  text:   {"type":"preview","result":UnderstandResult}   after ~1.0–1.2 s of silence, from the text so far; replaced by any later preview
server →  text:   {"type":"understood","result":UnderstandResult} once, right after "final" (same body as POST /api/understand)
server →  text:   {"type":"patch","changed":{…},"result":UnderstandResult} at most once, when the LLM ran and changed fields
```
The old `lang` values (`en-IN`, `ta-IN`, `codemix`) stay accepted and map to `en`, `ta`, `ta_en`, but a client that connects with them gets only `partial`, `final` and `error`: `preview`, `understood` and `patch` go to clients using the new values (D49), so today's app never pays for two LLM calls per update. The event models are in the contract (`PreviewEvent`, `UnderstoodEvent`, `PatchEvent`) [BUILT]. The server closes after `understood`, or after `patch` when an LLM call is in flight (≤ 2 s, D51). `POST /api/understand` stays for typing, the browser engine and the outbox. The client's last-partial fallback drops from 4 s to 1.5 s, and tap-to-stop is the visible fast path; auto-stop keeps its 4 s pause.

### 7.3 iOS rules (keep these)
- Start listening synchronously in the tap handler (AudioContext and recognizer inside the user gesture).
- Hold the mic only while recording; never do a full page reload (it drops mic permission in standalone mode).
- The worklet output goes through a muted gain so every browser keeps pulling it.
- Real-device checks every week: Android Chrome, iOS in the Safari tab and installed.

### 7.4 STT engines and choosing between them [BUILT] (D36)
- **Interface:** `StreamingSttProvider` in `providers/base.py` (open a session for an input language with keyterms → send PCM frames → receive partials and committed text → finish), next to the batch `SttProvider` used by `/api/stt`. `providers/README.md` has the contract and the test every adapter must pass.
  - `sarvam` [BUILT]: Saaras realtime; `transcribe` mode for English, Tamil and Hindi, `codemix` for Tanglish and Hinglish, never verbatim.
  - `groq` [BUILT]: the Whisper re-read, kept as the last fallback.
  - `elevenlabs` [BUILT]: Scribe realtime (`scribe_v3_live` unless `LAWTION_ELEVENLABS_STT_MODEL` names another); `language_code` en, hi or ta, with `secondary_languages=en` for Tanglish and Hinglish; VAD commits; keyterms. Passes the contract test on a fake socket; not yet tried on a real one (the cloud dev sandbox can't open WebSockets).
- **Routing:** `LAWTION_STT_ROUTE` maps each input language to an engine, e.g. `en:elevenlabs,hi:sarvam,ta:sarvam,ta_en:sarvam,hi_en:elevenlabs`; a language not listed uses `LAWTION_STT_PROVIDER`. The chain tried is the routed engine, then `LAWTION_STT_PROVIDER`, then `LAWTION_STT_FALLBACK`, leaving out any without a key, model or adapter. The key is the language the lawyer picked, never per-utterance auto-detect. `/api/capabilities` shows the engine per language.
- **Failure (D54):** a socket gets 8 s to open, and one that fails within 3 s is tried once more. The session's audio is held in memory (never stored) so whoever tries next hears it from the start; the client sees the transcript restart and grow again. An engine that hasn't finished 10 s after the last frame has failed. If every engine fails, the most that was heard is the final; if nothing was heard, one `error` event ("key not set" for a rejected key).
- **Keyterms per session** (only with consent, as they are names): the case the mic was opened from, today's and the next court day's parties, court words (vakalat, HMOP, OS, CC, Crl MP, 498A, adjourned), then other cases soonest first; each adapter trims to its vendor's limit (Saaras ≤ 50 of 64 characters; Scribe ≤ 50 of 20 characters; Groq takes them as a prompt of ≤ 600 characters).
- **Choosing:** the team tests both engines by speaking into the running app (locally, `docker compose up` or the dev servers) in all five input languages: pure English, pure Hindi, pure Tamil, Tanglish, Hinglish. The deciding question is "was the card right with zero edits?", then names, dates, amounts and phone numbers. If quality is close, prefer Sarvam (India-based; ElevenLabs logs requests by default and zero retention is enterprise-only). No recorded test set and no parallel "run both and merge".
- **Checked on Sarvam's docs (2026-12-10), realtime socket `wss://api.sarvam.ai/speech-to-text-realtime/ws`:**
  - Keyterms **work on the realtime socket**: a JSON array in the `keyterms` query parameter, at most 50 terms of 64 characters each, `saaras:v4` only (its default model).
  - `mode` (so `codemix`) applies to **final transcripts only**; partials are always plain transcription, so a Tanglish or Hinglish preview may be written differently from the final.
  - An `error` event with `is_fatal: false` (e.g. `chunk_too_large`) does not end the session.
- **Checked on ElevenLabs' official Python SDK 2.82.0 and docs (2026-12-10), socket `wss://api.elevenlabs.io/v1/speech-to-text/realtime`:**
  - The default model is the older `scribe_v2_realtime`, so `scribe_v3_live` is always named; the default commit strategy is `manual`, we ask for `vad`.
  - **Keyterms on realtime:** a repeated `keyterms` query parameter. The SDK says at most 50 terms of at most 20 characters; ElevenLabs' live contract (`api.elevenlabs.io/speech-to-text-asyncapi.yml`) now says 100 terms and 1,000 characters in total, with a **20% price premium** on audio sent with keyterms. We send at most 50 of at most 20 characters, which fits both; a longer name is left out, never cut. The contract also offers `update_keyterms` mid-session and, on v3 Live, a `keyterm_library` of up to 10,000 terms (not used yet).
  - There is no end-of-audio message and the server does not close: `finish()` sends a chunk of **0.3 s of silence** with `commit: true`. A commit with less uncommitted audio than that closes the session with `commit_throttled` (live contract), which is likely right after VAD commits on a pause. After `finish()`, `commit_throttled` or the socket closing just ends the session with what was heard; and the adapter ends the session itself once the socket is quiet after a committed transcript (`FINAL_QUIET_S` 0.3 s), or after `TAIL_QUIET_S` (2.5 s) if no committed transcript follows. Tune both on the real socket.
  - Errors are their own message types (`auth_error` → "key not set"; `quota_exceeded`, `rate_limited`, `input_error`, `session_time_limit_exceeded`, … → the next engine); `warning` does not end the session.
  - **Code-mix:** `multilang_mode=true` (v3 Live only) writes each language in its own script mid-utterance; off by default; `LAWTION_ELEVENLABS_MULTILANG=true` sends it for Tanglish and Hinglish sessions, to compare in the real-voice test against `secondary_languages=en` alone. There is no option for Latin output.
  - **Free tier:** about 2.5 h of realtime a month, per community reports (not on an official page).
  - **Logging:** requests are logged by default; `enable_logging=false` (zero retention) is enterprise only, so we leave it.
  - **India data residency** (`api.in.residency.elevenlabs.io`) is **Enterprise only**, and it is a separate account with its own key. On our plan, audio is processed outside India. This is one more reason to prefer Sarvam if quality is close.
  - The API key needs the **Speech to Text** permission: a key restricted to other endpoints gets `missing_permissions`.
  - **Tried on a key (batch API, an English TTS clip, 2026-12-10):** without keyterms, "Murugan" came back as "Morrigan"; with `Murugan` and `Selvam` as keyterms the whole line was right, and the date came back as digits ("the 14th of January"). The realtime socket is still to try.
  - **Script, tried on synthetic voices (batch `scribe_v2`, ElevenLabs TTS clips, 2026-12-10):** Tamil and Hindi come back in **mixed script**: the Tamil or Hindi words in their own script, English words in English letters, numbers as digits ("ரேவதி case ஜனவரி 20க்கு adjourn ஆயிடுச்சு", "इमरान ने 5000 UPI से दिए"). A **Hinglish** line also came back in Devanagari + English, not in Latin letters. A Tanglish line read in Latin letters by an American TTS voice came back partly in **Telugu** script, even with `language_code=ta`. That is likely the synthetic voice, but `analysis_view` does not transliterate Telugu, so the real-voice test should watch for it. All five transcripts still routed correctly with the intent model.
- **Unknown until tested on a real voice:** whether real Tanglish/Hinglish speech also comes back in mixed native script (synthetic voices did, above) and whether `secondary_languages=en` changes it, whether it writes numbers as digits, and its latency to the final; whether Saaras realtime returns numbers as digits (its docs show this only for non-realtime examples) and accepts replayed audio faster than real time. The engine must handle native script whatever comes back (§8.7).

---

## 8. The mic pipeline: understanding

### 8.1 Router [BUILT] with rules + the intent model (D35, D50)
One entry point, `POST /api/understand {transcript, input_language, today?, context?: {case_id?, screen?}}` (and the same engine behind the `/ws/stt` `preview`/`understood` events). `input_language` is one of five: `en`, `hi`, `ta`, `ta_en` (Tanglish), `hi_en` (Hinglish); it is separate from a client's message language (`en`/`ta`/`hi`).

```
Layer 1, always on, < 5 ms:  rules + a small intent classifier
  "new case / new client / vakalat / file a case" + party words      → new_case
  "paid / received / gave / ₹ / rupees / advance" + an amount         → payment
  "what / when / who / how much / do I have / tell me / list"         → question
  outcome or next-date words (adjourned, posted to, next date, …)     → hearing_update
  context.case_id set (mic opened from a case) biases to hearing_update / payment
Layer 2, only when layer 1 is unsure, key + consent:
  one LLM call → {intent, confidence, payload for that intent}  (json_schema)
Decision:
  layers agree, or layer 1 sure                                    → that intent
  layers disagree / both unsure                                    → intent = "unclear", ask with 2 buttons
```
- **"Sure"** = rules and the intent model agree, the model's probability ≥ 0.85, and its margin over the second intent ≥ 0.3. With a key + consent, anything less goes to the LLM. With no key, p ≥ 0.6 and no rule conflict is accepted with a "Recorded as payment, change?" header; a **sure** model is also accepted, with the same header, when it disagrees with a single **money or intake** rule (the money rule fires on every intake that mentions an advance), never a hearing rule (outcome, date, or a duty such as "directed to pay 2,000") (D56); two rules in conflict, or a less sure model, give `unclear`. A **question** with no key goes straight to its answer only with a question cue, a sure model, or when the question-type model reads advice (refused); otherwise `unclear`, so a fragment like "next date" gets the two buttons instead of an answer. **A sure question never beats a hearing rule when a date is stated and nothing is asked** (2026-12-11: "the next date has been changed to 1 January" was answered as a question); it gets the two buttons. "Asked" is a "?", a leading auxiliary or a question word anywhere, in the five languages. Without a date the model still decides: on the readable sets every dateless line it called a sure question really was one ("Selvi next date eppo"), and blocking all of them cost 3–5 lines on every set. **A next-date word alone is no hearing rule** (no date, outcome or duty: "no case order yet", "wants a protection order"): a sure model decides, key or not (on the readable sets it was right every one of the 121 times it was sure of something else). **A new client told as a story** (introduced as "my client is …", "came to me for …", "I have taken this case", with the other side or a per-appearance fee, no outcome, date or question) is a new case unless the model is sure of something else (2026-12-11). Thresholds are tuned on the hold-out so a confidently wrong route stays ≤ 1%.
- **Without `extraction/models/intent.json`** (D50), rules alone decide: a payment needs a money cue **and** an amount; a leading question word means a question; hearing cues, including duty phrases ("client to bring", "directed to pay"), outrank money cues ("client to bring 2,000 for the clerk" is an update). A "new case" cue is a new case even with a next date; with an outcome word too, it is `unclear`. One clear rule cue counts as sure; conflicting cues, or none, are `unclear` (the LLM first, with a key and consent).
- **`unclear`** returns `choices` = the top two intents, each labelled with what its card would hold ("Payment ₹2,000 from Murugan" / "Update to Murugan v Selvam"), and **both drafts precomputed**, so a tap shows the card with no second request. A question never needs the buttons: if the top intent is a question, answer it.
- **Field-level LLM trigger** (D18, extended): also call the LLM when a field the intent requires is missing or ambiguous (update: next date or outcome; payment: amount or client; new case: client name).
- The intent classifier is trained like the existing ones (D17, D19): LLM-generated, judge-checked, fictional examples; a hand-written hold-out never trained on (§8.8).
- **Why not an agent loop:** an agent makes 3–6 AI calls in a row (5–15 s), is harder to predict, harder to keep honest, costs more and needs a key. The mic only ever does four things.

### 8.2 Extraction per intent
| Intent | Draft model | Fields (each `Extracted[T]` unless noted) | Status |
|---|---|---|---|
| hearing_update | `HearingDraft` | case_match, outcome, next_date, next_purpose, directions[], tasks[] (owner + description + evidence), flags, warnings | [BUILT] |
| | | **+** `appeared` (bool, default true), stage change, summary | [NEXT] |
| new_case | `NewCaseDraft` | petitioner, respondent, our_side, client name, client phone, client language, case_type (+ inferred), category, opposite party's phone, opposite advocate and their phone, allegations (these four: in the contract, not read from speech yet), court_name, court_hall, case_number (optional), next_date (optional), fee agreement (kind, amounts, instalments by stage), advance amount + advance status (`paid` / `not_paid` / `not_said`), contacts[] (name, role, relation, phone) | AI fill [BUILT] (not instalments or contacts); rules [BUILT] 2026-12-11 (`understand/extract/new_case.py`): phone (digits said in Hindi or Tamil, नौ आठ शून्य… / ஒன்பது எட்டு பூஜ்யம்…, are read by the card readers but not yet by the router, `find_phones(spoken=False)`; fee words include फ़ीस and பீஸ்; `ok`; two are `ambiguous`); client after "client / naya client / புது கிளையன்ட் / கட்சிக்காரர் / new vakalat / vakalat from / engaged by", or before "is my new client", "ki taraf se", சார்பா, "-kitte irundhu vakalat", "நாம் X-க்காக" (always `inferred`), past fillers ("client is basically / a person called / vandhu / hai na X"), the full name up to "versus" or a stop (2026-12-11); parties from "X versus / vs / எதிர் / बनाम Y", or a respondent from "against Y", "Y ke khilaaf", "Y mela", "opposite party / other side", "divorce from Y", the client then taken as filing (`inferred`, not when "I will defend" / "notice from"); our side when said, else from the client being a party; case type from the lawyer's words, never a legal judgement (bail, FIR, police, complaint, assault → criminal; sue, suit, damages, recovery, money back, a consumer complaint → civil; `inferred`; two kinds `ambiguous`, e.g. "assaulted … suing for damages"; where a criminal step is named (complaint, police, jail) and the civil words only ask for money, Criminal is shown, still `ambiguous`); our side is `complainant` when the client brings a complaint; "appearance fee", "hearing fee" and "per court appearance / for each hearing" are the per-appearance fee; category (the matter) as said, e.g. "assault, damages" or "498A" (`inferred`); each amount takes its nearest fee word (advance / per appearance / fee, total, tay), an amount with no fee word is not read; **naming an advance is not paying it** (`understand/extract/advance.py`, 2026-12-11): `paid` only on a plain paying verb about it, `not_paid` on a negation, a future or "pending / baaki", else `not_said` and flagged (conditions, guesses, requests, another object or amount); with AI the model only points at the words and the same rule reads them, and a longer name span holding the rules' name replaces it (`inferred`); the next date only with a hearing word; client language when said with "messages / bhasha / pesuvaanga"; court and case number as said (Latin script). Not read: hall, instalments, contacts |
| payment | `PaymentDraft` | client/case match, amount (paise), method (cash/upi/bank/cheque/other), date (default today), note | Case match, AI fill and rules [BUILT] (2026-12-11, `understand/extract/payment.py`): one amount said is `ok`, two are `ambiguous` with both named; Hindi and Tamil money words (pandrah hazaar, dedh, saade/sava/paune, ஏழாயிரம், ரெண்டாயிரத்து ஐநூறு, oru latsam); a method word (UPI/GPay/PhonePe, cash/नकद/ரொக்கம், cheque/செக், NEFT/bank) is `ok`, two are `ambiguous`; "yesterday"/நேத்து sets the day, Hindi "kal" is not read; the client's name next to a payment word ("from X", "X paid", "X ne/se", "X kitta irundhu", a name opening the line before the amount) is always `inferred`. The AI is asked only when the amount or the name is still weak (D18). The router keeps the English-only amount reading until the intent model is retrained (`find_amounts(spoken=False)`) |
| question | `QuestionPlan` | query type + parameters (§9); not a draft, nothing to confirm | English keyword rules, question-type model and AI fill [BUILT] |

Amounts, dates and phone numbers are parsed by our own normalisers (§8.7), never by the LLM.

### 8.3 Hearing extraction pipeline [BUILT]
```
transcript
  → rules (extraction/rules.py): date grammar, court-phrase lexicon, outcome/purpose keywords, task-owner cues; every value with evidence
  → classifiers (classifier.py, combine.py): outcome, task owner; agree → ok, disagree → amber
     a model-only task is kept only if its clause could be a duty (D22)
  → LLM when unsure (llm_policy="when_unsure", D18), key + consent (D15)
  → grounding (grounding.py): LLM values not in the transcript → ambiguous
  → merge (merge.py): field by field, disagreement flagged
  → case matching (matching/cases.py): case-number normalisation + party fuzzy match; several candidates when unsure
  → HearingDraft
```
**D47 is not followed here yet:** this LLM call returns an ISO date and its own task wording, checked by grounding, not verbatim spans parsed by our normalisers. In `/api/understand` it stays as it is while the router is sure, so the draft matches `/api/drafts/extract`; when the router is unsure, the one span-based call (§8.7) covers intent and fields. Moving the hearing path to spans needs an `--ai` eval comparison first.

Date rules: full date with weekday and year; an inferred year → `inferred`; a Sunday next date → flagged; "today" in client messages only when the hearing date is today in IST (D23).

### 8.4 Progressive card: server [BUILT], screen [NEXT]
The rules result is returned first and shown at once. When the LLM is called, its result arrives about a second later as the `patch` event on the WS and updates only the fields it changes (over plain HTTP, `POST /api/understand` simply returns once, with the LLM merged in, within its 2 s timeout), with the same highlight as voice corrections. The lawyer never waits on a spinner.

### 8.5 Voice corrections [BUILT]
`POST /api/drafts/correct {draft, utterance}` → rule grammar first ("change the date to 15th", "change owner to client", "task 2 is for them"), then the LLM with consent. A new date must be one the lawyer said. The app applies only the fields in `changed`; Undo restores the card; every change goes into the audit trail. **[NEXT]**: the same for `NewCaseDraft` and `PaymentDraft`.

### 8.6 Name matching [BUILT] → improved [NEXT]
Today: case-number normalisation, token-prefix search, then `pg_trgm` word similarity; rapidfuzz in Python. **[NEXT]** one shared normaliser for client names, parties and contacts:
- lowercase; strip honorifics (Mr, Mrs, Smt, Shri, Thiru, Tmt, -ji)
- collapse repeated letters; map variants: th→t, dh→d, sh/zh→s/l, aa/ee/oo→a/i/u, w→v, ph→f, ks→x, final y↔i
- remove spaces inside initials ("R. K." → "rk")
- Tamil or Devanagari script → Latin first, then the same rules
- Query: `word_similarity(q_norm, search_text) ≥ 0.45`, top 3; if the top two are close, ask ("Selvi Murugan or Selvi Raj?")
- a phonetic key that collapses the pairs Tamil script can't tell apart: k/g, c/ch/s, t/d, p/b, th/t, dh/d
- runs on the Latin analysis view (§8.7). **[BUILT] 2026-12-11, for case matching:** when the transcript has Tamil or Devanagari script, `matching/cases.py` also reads its Latin view ("செல்வி" is "selvi") and compares names by `sound_key` (k/g, t/d, p/b, s/c/ch, ksh/ts, long vowels, doubled letters; no final-vowel rule, since Selvi and Selva are different people). Typed Latin input is matched exactly as before. On a fictional 30-case roster with each first name in both scripts: Tamil 0 → 26 of 30 and Hindi 0 → 26 of 30 matched to the right case, with no wrong case and none of 18 names not on the roster matched. Lakshmi as "லட்சுமி" ("latsumi": Tamil puts a vowel inside "ksh") matches since 2026-12-11. Still missed: Joseph as "ஜோசப்", and Hindi's added vowel ("गुरप्रीत" as "gurapriit"). Honorifics, initials, `pg_trgm` and the shared normaliser for clients and contacts are still [NEXT]. Names that differ only in the final vowel are two people, not a mishearing (Selvi/Selva, Karthik/Karthika, Kamal/Kamala); spellings of one name still match (Selvy, Selvee, Priyaa, Gopaal). Across 152 common names, each alone on a roster and every other name said, confident matches of a different name fell from 70 to 57, with none added. **Still loose, by design, and a product decision:** the near-miss rule that lets a misheard "Karpik" find Karthik also lets Rajesh, Ramesh and Rakesh, Rajan and Raman, Deepa and Deepak find each other when the diary has only one of them. Offering such near misses in the picker instead of attaching them would cost the lawyer one tap.

### 8.7 The understanding engine: skeleton [BUILT] (D35, D45–D48)
One package, `server/src/lawtion/understand/`, used by `POST /api/understand`, the `/ws/stt` events and voice corrections. The existing `extraction/`, `matching/` and `corrections/` modules are reused inside it, not replaced.

**Built (2026-12-10):** one module per stage (`context`, `normalise`, `route`, `extract/`, `match`, `llm`, `answer`) run by `engine`, behind `POST /api/understand` and `/ws/stt`; per-stage timings; read-only. The hearing draft is the one `/api/drafts/extract` gives for the same `today` (with no `today`, the engine uses India's date, the older endpoint the server's). **Tamil and Hindi dates [BUILT] 2026-12-10** (`extraction/dates.py`, `lexicon.py`): months and weekdays in both scripts, in the Latin view and as typed; Tamil day suffixes (14ஆம், 8க்கு); "14 तारीख" / "14ஆம் தேதி" as a day alone (inferred); naalai / naalaikku / நாளைக்கு, naalai marunaal / naalannikku; adutha vaaram / agle hafte, and "next" before a weekday (inferred, like English). Hindi kal and parson stay unread (missing, flagged), never guessed; every Tamil weekday counts only with kizhamai, since each bare name is also an everyday word (month, Mars, Jupiter, silver, Saturn, sun). On the readable sets, Hindi hearing updates with a date found went from 21 to 30 of 46 and Tamil from 11 to 29 of 47. The trained models read a frozen month and weekday list (`lexicon.MODEL_MONTHS`), so growing the date tables never shifts their features without a retrain. **Day words and bare days [BUILT] 2026-12-11:** Hindi and Tamil day numbers as words, only next to a month or a date word ("चौदह जनवरी", "athaarah maarch", "பதினைந்தாம் தேதி ஜனவரி", "மார்ச் ஆறு", "இருபத்தி நாலாம்" read whole as the 24th); a date word then the day ("det 25", "தேதி 12", "agli date 10 hai"); Hindi "22 ko" / "5 को"; a bare "adjourn 16th" at the end of a clause; Latin-view months before a "।" ("21 maarcha"). All are read as inferred (the lawyer confirms the month). Left unread on purpose: "ek tareekh" (a date), "पहली तारीख" / "முதல் தேதி" (first hearing or the 1st?), "stay 4 vaaram" / "chaar hafte mein" (how long, not the next date), "date 10 days", "3rd week", "the 2nd petitioner", a spaced "26 12 2026". Hearing updates with a date found, Hindi and Tamil: readable sets 54 → 73 of 81 and 52 → 65 of 78; the clean blind3 + blind4 (totals only) 24 → 27 of 33 and 27 → 31 of 34. The intent router is unchanged on every set (the models read the frozen word lists, and the date cue moved no total), and the hearing, question, intent, intake and payment evals are unchanged. **A weekday said with its date is one date [BUILT] 2026-12-11:** "Tuesday, 12 January", "Tuesday ko 12 Jan", "12 January, Tuesday" were read as two dates, and the weekday (next Tuesday, 15 Dec) often won, shown as **ok**: a date the lawyer never said. Now the date said is kept; if the weekday doesn't fall on it, the field is `ambiguous` with "12 Jan 2027 is a Tuesday, but Monday was said.", never a guess. On 2,847 hearing updates (training and readable sets), 20 change, all in that direction: 13 wrong dates marked ok are replaced by the date said (2 now right, 11 flagged), 2 missing dates are now shown and flagged, and the hearing eval is still 25/25. "Monday the 15th" is read the same way (it was read as Monday alone): 27 more updates change, 12 now right ("judgment on Friday the 25th" was 18 Dec) and 15 flagged where the weekday doesn't fit. **Vague or doubled dates are left for the lawyer:** "the 2nd week of January" (was 2 Jan), "Monday week" and "Friday after next" (were this Monday or Friday, ok) and an impossible "31st February" (was 31 Dec) are now unread and flagged; "Monday or Tuesday", "12th or 13th January", "Monday ya Tuesday" are `ambiguous`, naming both. Bare Tamil "illa" is not "or" ("naalaikku illa Jan 14" is "not tomorrow"). None of the 2,847 hearing updates changes with these. **Past and corrected dates:** Hindi "pichli" and Tamil "pona date" / "போன தேதி" mark the previous date (bare "pona" also means "went", so it is not a cue); a past cue counts only for the date right after it, never across another date. A date corrected while speaking ("20th January, no wait, 22nd", "sorry", "actually", "nahi nahi") gives the later date, `ambiguous`, naming both. On the 2,847 updates, 2 change, both to the corrected date. A merged date carries its clash and the other date offered to every reader (AI date fields, voice corrections, question days and grounding), so none of them can save one of two offered dates as sure. **The intent model was retrained 2026-12-11** on this date reader, so its "has a date" input matches what it runs with (2.5% of training lines flip, nearly all hearing updates). Router totals are identical on every set; hold-out intent is 403/413. **Still [NEXT]:** voice corrections through the engine; people, phonetic keys and fee agreements in the context; Tamil and Hindi cue and number tables; number words rewritten in the Latin view (the parsers read them directly today); the shared name normaliser (matching still reads Latin letters of the original); `preview`. The LLM call is sent in strict mode where the vendor supports it, with the 2 s budget and backup vendor (D51, D55). The tables below describe the target.

| # | Stage | What runs | Budget |
|---|---|---|---|
| 0 | Context | `WorkspaceContext` from an in-memory cache: cases (id, number, parties, title, client, status, stage, type, next date, hall), people (clients, contacts, normalised names, phonetic keys, language), today's and the next court day's listed cases, fee agreements. Loaded when the WS opens; at 400 cases it is well under 1 MB | 0 ms hit / 10–40 ms miss |
| 1 | Clean up | Script detection per token; a **Latin analysis view** (Tamil and Devanagari tokens transliterated, with an alignment map back to the original); number words → digits; fillers stripped | < 5 ms |
| 2 | Route | Rule cue scores + intent classifier + context priors (§8.1). Words said on a card (`context.screen` `new_case` or `payment`) skip it: the card's screen is the intent | < 5 ms |
| 3 | Extract | Per-intent rule extractors: today's hearing pipeline, plus `NewCaseDraft`, `PaymentDraft`, `QuestionPlan`; question-type classifier; case-type rules | < 30 ms |
| 4 | Match | Shared name normaliser over the cached context; today's listed cases get a small prior | < 5 ms |
| 5 | Decide | Sure → return now. Unsure + key + consent → stage 6 (the rules card already sent on the WS). Unsure, no key → `unclear` | < 1 ms |
| 6 | LLM, only when unsure | One strict structured call (below) → spans parsed by our normalisers → grounding on both views → field-by-field merge | 0.6–1.5 s, 2 s hard timeout |
| 7 | Answer | Fixed workspace-scoped query → template in en/ta/hi (§9) | 5–30 ms |

**Expected timing** (estimates until stage timings are logged): card on screen ~0.4–0.8 s after the lawyer stops; LLM patch by ~1.3–2.2 s. Each stage's duration is logged (durations only, no text).

**Languages (D46).** The transcript of record is what the STT returned; the lawyer sees it and evidence points into it. Rules, classifiers and matching run on the Latin analysis view; evidence spans map back to the original for display; grounding accepts a span found in either view. **Never translate before extracting**: translation rewrites numbers and dates, breaks evidence spans, adds time and needs a key. Transliteration is deterministic (a small pure-Python library or a ~300-entry table for the two scripts), no model. The lexicon gains the Latin-view forms of Tamil and Hindi cues: outcome and next-date words, owners (client: kattchikkaarar; opposite party: ethir tharappu), payment verbs (kuduthaar, diya, received, advance), question words (enna, eppo, yaar, evvalavu / kya, kab, kaun, kitna), versus (ethir/எதிர், banaam/बनाम).

**Normalisers** (deterministic Python, zero-key):
- **Dates** (extend `extraction/dates.py`; DD/MM always): Tamil naalai/naalaikku/நாளை, naalanniki, adutha vaaram/maasam, weekdays Thingal…Nyayiru (+ kizhamai); Hindi agle hafte/mahine, Somvar…Ravivar. Hindi **kal/parson** mean both yesterday and tomorrow: resolved only by a tense cue ("kal rakha hai" → future), otherwise **ambiguous**. "next Monday" keeps today's rule plus the Sunday flag; an unsaid year is inferred.
- **Amounts → integer paise:** digits with Indian grouping, ₹/Rs; "1.5 lakh", "one and a half lakh", "15k"; Hindi sau, hazaar, lakh, crore, dedh (×1.5), dhai (×2.5), saade (+0.5), paune (−0.25); Tamil onnu…pathu, nooru, aayiram/ஆயிரம், latcham, arai. A bare number with no money cue is not an amount; a payment needs a money verb or a ₹/rupees cue.
- **Phone numbers:** digit runs incl. spoken "double nine", "triple five", "zero"/"oh", Tamil and Hindi digits; strip +91/91/0; must be 10 digits starting 6–9 → E.164; anything else is `ambiguous` and highlighted.
- **Case numbers:** today's `normalise_case_number`, plus spoken "slash"/"of" and lettered types (HMOP, OS, CC, Crl MP).

**The LLM call (D47: "the LLM points, our code parses").**
- One call returns `{intent, intent_evidence, confidence: high|medium|low, hearing?, new_case?, payment?, question?: {query_type, params}}`; only the chosen branch is filled. When the router is already sure and only fields are missing, send that intent's smaller schema instead.
- For dates, amounts, phone numbers and case numbers the LLM returns **only the verbatim span**; our normalisers compute the value. A span not found in the transcript, or that doesn't parse, makes the field `ambiguous`. Names are spans too; the LLM may pick one of the **≤ 5 candidates** we send (by index), never write a name of its own.
- Groq strict mode: every property in `required`, optional values as nullable unions, `additionalProperties: false`; no streaming or tools with structured outputs. `openai_compat.py` takes the schema name and `strict` per call and sends `strict` only to vendors that document it (Groq GPT-OSS, OpenAI); the older hearing extraction stays non-strict.
- Prompt: a static system prefix (an administrative diary assistant; never advice, predictions or strategy; questions are classified, never answered; copy spans verbatim in their original script; null when not said; never compute dates or amounts), six short few-shot examples across the five languages (one per intent, plus unclear and advice), then today's IST date, the original transcript, the Latin view and the candidates. Never the whole diary.
- Main Groq GPT-OSS with `reasoning_effort: low`; backup Gemini 3.5 Flash-Lite with minimal thinking (D37).

**Context cache.** In-process, keyed by `workspace_id`, invalidated in-process on every confirmed write and by a 10-minute TTL; when matching finds no confident case, the context is reloaded once and matched again (D53), so a case saved on another instance is still found; it replaces the `queries.case_records` call that today runs on every extract and every STT session. When the database work lands, a `workspace.data_version` counter (bumped in every confirmed-write transaction) makes it correct across several app instances.

**Speed rules.** Run the engine on the STT socket (D45); speculative preview after ~1.0–1.2 s of silence (Saaras VAD / Scribe commits), with at most one speculative LLM call, reused when the final text matches; one shared httpx client per provider; open the provider STT socket at mic tap; the 2 s LLM timeout.

### 8.8 Local models (D48): intent and question type [BUILT]
| Model | Status | How | Target on hand-written hold-out |
|---|---|---|---|
| Intent (new_case, hearing_update, payment, question, other) | [BUILT] 2026-12-10, round 5: through the router on the **blind** set **95.2%, wrong card 0.4%** (round 4: 94.4%, 1.2%; round 1: 91.6%, 3.2%), **blind3 93.5%, wrong card 0%** (round 4: 92.5%, 1.0%), blind2 95.0%, wrong card 0% (round 4: 90.0%, 3.5%; see the note on blind2 below); the model alone 99.2% / 99.5% / 100% on blind / blind2 / blind3, confidently wrong 0%; in the engine eval on the 413-line hold-out **98%** (en 99, hi 99, ta 95, ta_en 98, hi_en 98), wrong card 1.2% (round 4: 96%, 1.7%); all 25 hearing fixtures still route as updates; real Scribe transcripts (mixed script) route right | Same plain-Python logistic regression as `classifier.py` (char 3–4-grams, words, bigrams) on the Latin view, plus cue features: has amount, has date, has phone, question word, "new case/vakalat", and a word-count band (`route.length_mark`, so a fragment like "next date" reads differently from a sentence) | ≥ 97% overall, ≥ 94% in each of the five languages; confidently wrong ≤ 1%; ask rate ≤ 6% |
| Question type (§9 types incl. `advice`, `unknown`) | [BUILT] 2026-12-10, round 5: **type 97%** in the engine (round 4: 96%; round 1: 85%; en 97, hi 95, ta 93, ta_en 96, hi_en 96), right card 99%, `advice` refused 32/32, nothing invented, on the 282-line hold-out; the model alone 98.2% / 96.7% / 97.8% on blind / blind2 / blind3 (round 4: 97.8% / 96.7% / 99.4%; blind3 is three lines lower, mostly "what time is it" read as a schedule question), confidently wrong ≤ 0.4%; **all 37 lines of the advice stress set refused** (`fixtures/eval/blind/advice.jsonl`, checked by `tests/test_advice_refused.py`) | Same; slots come from rules; the advice rule always wins over the model; below p 0.6 the rules decide | ≥ 95%; `advice` caught 100% on an adversarial set |
| Case type | Rules [BUILT] (§8.2); model later | Keyword rules (bail, FIR, police, complaint, 498A, NI Act → criminal; divorce, maintenance, custody, DV → family; sue, suit, injunction, partition, recovery, damages, money back, rent → civil); words of two kinds are left to the lawyer; a model only for descriptive phrasing; always `inferred` until confirmed | ≥ 90%; 498A/DV always flagged |
| Outcome, task owner | Keep | Retrain on the Latin view with Tamil and Hindi examples | ≥ 85% (today) |
| Slot tagger, MuRIL/IndicBERT | Not for the final | ~250 MB more in the image, days of work, small gain on short text | Revisit only if intent stays < 95% |

Training data follows D19: ~400 generated, judge-checked fictional examples per intent per language (~10k), fictional names from a Tamil/Hindi/English list, with hard negatives ("client to bring 2,000 for the clerk" is an update; "Did Murugan pay?" is a question; "new date for Murugan" is an update). Hold-out: **hand-written**, 40 per intent per language, never trained on. Every model trains on the Latin view, so one feature space covers all five languages. Shipped models stay ~0.5 MB JSON each.

**How they are made and checked (2026-12-10):**

| Set | Where | Use |
|---|---|---|
| Training | `fixtures/eval/ml/train_{intent,question}*.jsonl` | ~16k intent, ~6.8k question lines, all fictional; base file plus targeted rounds `_rN` |
| Hold-out | `fixtures/eval/intent/holdout.jsonl`, `question/holdout.jsonl` | 413 / 282 lines; alternating dev and test halves; the engine eval (`lawtion-eval --set intent\|question`) runs on it |
| dev2 | `fixtures/eval/dev2/` | 300 / 270 lines; the trainer sets the temperature and sweeps on it |
| Blind | `fixtures/eval/blind/` | 250 / 225 lines; only ever measured, never used to choose anything |
| Blind2 | `fixtures/eval/blind2/` | 200 / 180 lines by a different writer, heavy on court jargon ("stood over", "PW1 cross", "batta"). Its round-4 misses were read once, and round 10 was written in that style, so it is **no longer fully blind**: read its gain as "the jargon style is learnt", not as a clean score |
| Blind3 | `fixtures/eval/blind3/` | 200 / 180 lines, a realistic mix. Meant as totals only, but a comparison script printed a handful of its changed lines during round 12, and one pattern from them ("what to bring next time") went into round 13 (which was then rejected). Treat it as **mostly blind** |
| **Blind4** | `fixtures/eval/blind4/` | 250 / 225 lines by a fresh writer that never saw the training data; all agreed on a blind relabel. **The clean measure: totals only**, never a single line read, printed or used to choose anything. Round 4 → round 5 on it: intent alone 96.0% → 97.6%, through the router 87.6% → 88.0% with wrong cards 9 → 5; question alone 94.7% → 95.6%; advice 25/25. Lower than the read sets, as a clean set should be |
| Advice stress | `fixtures/eval/blind/advice.jsonl` | 37 predictions and strategy questions in five languages; `tests/test_advice_refused.py` fails the build unless every one is routed to the question path and refused |

- **Retrain:** `cd server && uv run lawtion-ml-intent-train --kind intent --augment --min-count 5` and `--kind question --augment --min-count 3`. It drops training lines close to any test or tuning line, adds speech-to-text-like noisy copies of Latin-script lines, sets the temperature on dev2, reports dev, dev2, test and blind, checks that all hearing fixtures still route as updates, and saves the JSON with its scores in `meta`. Then run `lawtion-eval --set intent`, `--set question`, plain `lawtion-eval` (hearing) and `pytest`.
- **Where the data came from:** every line is fictional and AI-written; none is hand-written by the team, and the Tamil and Hindi need a native speaker's check. Round 1 was written from patterns and the intent part judged by Groq models (93% kept; the question part unjudged). From round 2 on, AI helpers wrote line by line with no templates, and a second helper relabelled every new line **blind**; only lines where both agreed were kept (about 98%). The blind sets agreed 99%+.
- **What was tried:** one model per language (−3 points) and a word/letter vote (much less sure) were rejected; a seed ensemble was skipped (little gain for logistic regression); a sweep of epochs, L2 and the feature cut-off found nothing better than epochs 40, L2 1e-4.

| Round | Lines | Aimed at |
|---|---|---|
| 1–4 | ~11k intent, 4.6k question | the base set; follow-up duties ("vakalat", "cause list") as hearing updates |
| 5 | 1.9k / 1.35k | Hindi and Tamil; fragments; case status vs advice; lapsed vs next date; tasks vs schedule |
| 6 | 1k / 270 | Tamil look-alikes; fragments in five languages; **mixed script as ElevenLabs Scribe writes it** (native script, English words in English letters, digits) |
| 7 | 55 | "should I …?" advice in Hindi, Tamil and code-mix |
| 8 | 1k / 530 | native court vocabulary (ஜாமீன், வாய்தா, जमानत, पेशी …); predictions as advice |
| 9 | 42 | "do we have a chance" as advice; "give me the update" as case status |
| 10 | 739 intent | court jargon (stood over, part-heard, PW1 cross deferred, NBW, batta, IA allowed); new cases told indirectly ("a lady came to the chamber…"); indirect payments. The 263 round-10 question-type lines were tried and **dropped**: no gain on the blind sets |
| 11 | 70 intent | contrast pairs: "will it be dismissed / allowed?" (a question, advice) next to "it was dismissed / allowed" (an update); "what should I argue / show / say?" in Tamil and code-mix. Written after one advice stress line slipped to `unclear`; the stress set was not copied (all lines below fuzz ratio 70 of it) |
| 12 | 360 question | Tamil and Tanglish question types with the hard contrasts (a case vs a day, what happened vs what will happen, the time of day as unknown); all 360 agreed blind. A small gain (+2 lines net over the five sets: +1 hold-out, +2 blind2, −1 blind3); Tamil type in the engine stays 93%, where most misses are the router asking, not the model |
| 14 | 122 intent (`train_intent_r13.jsonl`) | announcing a change ("I have an update on X's case", "the date has been moved / shifted to") vs asking about it, plus bare "X case next hearing" fragments, in five languages. Written by one AI assistant, not relabelled by a second |

Also new in round 3: a word-count band in the model input (`route.length_mark`), chosen on dev2 over the alternatives. **Fixed in round 5:** the bands were written with digits (`xlen1x`), and the classifier turns every digit into one number token, so 1, 2 and 3 words were the same feature and the 4–6 band added the word "to" to every line; the bands are now letters only (`xlenonex` … `xlenmanyx`). That fix alone gave most of round 5's gain. **Targets still open:** Tamil question type 93%; Tamil intent 95% (target 94% met, 97% overall met); the bare fragment "next date" (handled by the router change in §8.1 where merged). The router change in §8.1 (no key: a question needs a cue, a sure model or advice) took the blind set's wrong cards through the router from 3 to 0 and the hold-out's from 7 to 3 with the round-4 models; with round 5, 1 and 4 (round 5 alone: 1 and 5), at the cost of a few more "which did you mean?" asks. Letting a sure model win over one money or intake rule (no key only) then took blind4, the clean set, from 88.0% right with 25 asks to **96.4% with 4 asks, and no new wrong card on any of the six sets** (hold-out 97.8%, blind 97.2%, blind3 98.5%); 23 of blind4's 25 asks had been the money rule against a right model.

**Keeping it honest (overfitting guard).** Every set a person or helper has read lines of drifts towards being training data. The rules from round 5 on:
- Single lines are only ever read from the hold-out dev half, dev2 and the training files. blind and blind2 lines have been read (blind2 a lot), so they are tuning sets in practice now.
- New training lines are written from a description of a confusion (e.g. "the time of day vs the schedule"), never by copying or paraphrasing a test line, and are checked with fuzz ratio < 90 against every test line (the trainer drops anything closer).
- A round ships only if the engine eval on the hold-out does not drop and the clean sets do not drop; a gain on a set whose lines were read does not count on its own.
- Rejected rounds are recorded below, not silently dropped.

| Round | Result | Kept? |
|---|---|---|
| 10 (question part) | +/− 1–2 lines per set, no net gain | Dropped |
| 11 | fixed the one Tamil advice stress line; no set worse | Kept |
| 12 | +2 lines net, engine type 273 → 274 | Kept |
| 13 (time of day, what to bring) | engine type 274 → 271, hold-out −2; the blind3 gain came from a pattern read off blind3 | **Rejected** |
| 14 (2026-12-11) | the reported update goes straight to its card in all five languages; no new wrong card on any set. Through the router, no key: blind4 242 → 244 of 250 (wrong cards 6 → 4), blind2 +1, blind3 +1, blind −1, dev2 same. Engine eval: question 277 → 275 right card, payment 36 → 35, each now a "which did you mean?" | Kept, though the hold-out dipped (within the seed spread below) |

**How big is noise?** The same question data trained with five random orders (`--seed`) moves blind3 by up to 4 lines (97.2–99.4%), blind4 by 2 (95.1–96.0%), blind2 by 2 and blind by 1. **A gain of 1–3 lines on one set is noise**, so round 12's "+2" is noise, and so is part of the case against round 13. The large changes are well above it: the length-band fix (blind2 wrong cards 7 → 0) and the router change in §8.1 (blind4 88.0% → 96.4%). From now on, a round needs a gain larger than the seed spread on the clean sets to count.

Also tried on 2026-12-10, no gain, not shipped:
- Averaging the weights of the five seed models (one linear model, same speed): every set within noise; the file grows 1.6 → 2.1 MB.
- Raising the question model's own threshold (`MODEL_MIN_P` 0.6 → 0.7–0.85, so the rules decide more): worse on every set including blind4 (94.7% → 94.2%). Below 0.85 the model is right only about half the time, but the rules are right less often.
- Calibration check: on blind4 the "sure" band (p ≥ 0.85, margin ≥ 0.3) is right 238/242 for intent and 208/211 for question type, which supports trusting a sure model in §8.1.

**Learning from use, privacy-safe:** confirmed writes record the router's intent, confidence, source (rules/model/llm), whether the lawyer overrode it, the STT engine and stage durations. Only **counts** are used (e.g. "Hinglish payments often misrouted"); developers turn them into new fictional test lines by hand. Real transcripts never go into `fixtures/` or training.

---

## 9. Answering questions

**2026-12-13 (D61, approved):** `money_owed`, `earnings` (all time, from the ledger, per client, biggest first) and `tasks_due` (open tasks, who must do each: "you", "the client", "the other side"; for the case asked about or all) are now templates too. A question the templates can't answer well goes to the **diary agent** (`understand/agent.py`): the LLM picks from fixed read-only tools over this workspace's diary (find cases, a case's details, listings for a named period, tasks, money, rankings, clients), at most 3 steps inside `LAWTION_AGENT_TIMEOUT_S`. Our code does every count, sum and ranking and turns periods ("this week", "next month") into dates; the LLM only phrases. Every number, date, name and word of the answer must come from what the tools returned, the question or plain phrasing, or the answer is dropped and the template's stands. Phones never reach the LLM. It runs only when a template can't be trusted: the type isn't built, the question has analysis words (how many, most, total, compare, week, month, kitne, sabse, evlo, ellam…), the question model is unsure, or the template found nothing; a sure, built question ("next date for Ramesh vs Suresh") makes no AI call. No key or no consent: the templates answer, as before. Also fixed: on a Saturday or Sunday "tomorrow" is Monday (it was Tuesday).

**Status:** `day_schedule`, `next_date`, the `unknown` reply and the `advice` refusal are [BUILT], in English. **The advice rule reads Hindi and Tamil too [BUILT] 2026-12-11** (`understand/extract/question.py`): the English rule's own ideas (advice, strategy, chances, "is it worth it", "what do you think", will we win / lose) in the Latin view and as typed. It is a backstop under the trained model. Left out because they also occur in updates: Tamil "vaayppu" (a court gives a "last chance") and a past "we won". Across all 25,591 training and readable eval intent lines, it matches no hearing update, payment, new case or other line; the router totals and the question eval are unchanged on every set; and through the engine it catches one Hindi advice line that was slipping through on the blind set ("अपील करने का कोई फायदा है क्या"). `money_owed` and `earnings` answer that money isn't recorded yet. The other query types, Tamil and Hindi templates and LLM rephrasing are [NEXT].

The AI never queries the database. A question maps to one **fixed query type**; the server runs a workspace-scoped Python query function; the answer is built from the returned rows only.

| Query type | Example | Query (all `WHERE workspace_id = $ws`) | Answer template |
|---|---|---|---|
| `day_schedule(date)` | "What do I have tomorrow?" | active cases with `next_date = $day`, ordered by `court_hall`, `next_item_no` | "Three cases tomorrow, Friday 11 December. Hall 4: Murugan v Selvam, item 12, evidence. …" |
| `next_date(person/case)` | "When is Selvi's next date?" | fuzzy name match (§8.6), top 3 | "Selvi v Kannan is next on Monday 14 December 2026, for arguments." Two close matches → ask |
| `case_status(case)` | "What happened in Murugan's case?" | latest hearing + open tasks | Outcome, next date, open tasks |
| `money_owed(all or client)` | "Who owes me money?" | `SUM(amount_paise)` per case `> 0` | "₹17,000 due from 6 clients. Most: Murugan, ₹6,000." |
| `earnings(period)` | "How much did I earn this month?" | payments in the period (Indian financial year for "this year": 1 April–31 March) | "₹31,000 received this month from 14 payments." Totals only, no tax advice |
| `tasks_due(date range, owner?)` | "What do I need to do this week?" | open tasks with `due_before ≤ $day` or no date, cases soon | Grouped by owner |
| `lapsed_cases` | "Did I miss any dates?" | active cases with `next_date < today` | "2 cases have a date that passed with nothing recorded." |
| `unknown` | anything else | none | "I can answer about your diary: dates, cases, tasks and money." |
| `advice` (detected) | "What should I argue?" | none | "I can only help with your diary." |

- **"Today" and "tomorrow"** are computed once per request in the workspace's timezone (Asia/Kolkata), never with the server clock. "Tomorrow" means the **next court day** (`court_day()`; Sunday never; second Saturdays and holidays when the court calendar lands **[LATER]**).
- **With a key and consent**, the LLM may rephrase the rows into natural speech; it receives only the rows and must not add facts. With no key, the templates speak.
- **Response:** `{answer_text, items[], speech_lang}`; the phone speaks it (§6.4) and shows it. Questions are never stored.

---

## 10. Money: your diary is your bill

**Status: [BUILT] (2026-12-12, D57, D58):** the fee agreed at intake (and changed later), the appearance fee charged by each saved hearing, "yes, paid" for a hearing, payments with gap-free receipts, the fee reminder (item 8), and on the web: the fee on the intake card, the add-case form and the case page (balance, Paid and Remind per unpaid hearing, record a payment), the "I appeared" switch on the confirm card, "Did {client} pay?" after saving, the payment card's save (the lawyer names the hearing it pays, if any), Today's "fees not paid yet", and the 7 pm push (item 6; §12). **[NEXT]:** stages (item 3), the UPI line (item 5), money questions (item 7), receipts and year totals (item 9).

The lawyer never "does accounts". Fees follow from what they already say.

1. **Fee agreed once, at intake**, by voice: per appearance ("1,000 per appearance"), per stage ("5,000 now, 5,000 at evidence, 5,000 at arguments"), or fixed ("15,000 for the case"). **No contingency kind exists**: Bar Council rules ban success fees, so the database cannot store one. The new-case card offers two choices, no new enum: **Variable** is `per_appearance` with the amount in `appearance_fee_paise`, **Fixed** is `fixed` with the amount in `total_paise` (only appearances are billed so far, so a Fixed fee is on record but not yet charged). An advance is kept on the case even with no fee on record; it counts as paid when the ledger holds the payment noted "Advance".
2. **Every saved hearing accrues** the appearance fee (if `appeared` and the agreement is per appearance). The card shows "₹1,500 added to the bill", and the lawyer can untick it.
3. **Reaching a stage** makes that stage's instalment due (a `stage_fee` row is written only then, so an unreached stage never shows as owed).
4. **Payments by voice**: "Murugan paid 2,000." Gap-free receipt numbers per workspace.
5. **Client message fee line** (optional per message): "Fee for today's appearance: ₹1,000. Pay here", with a UPI link to the **lawyer's own UPI ID**. LAWTION never touches money.
6. **"Did Murugan pay the ₹1,500 for today?"** right after the hearing is saved: Yes records the payment (`POST /api/hearings/{id}/payment`); No drafts the fee reminder (item 8) for the lawyer to copy or share on WhatsApp. If the fee is still unpaid at **7 pm IST on the hearing day**, one push notification per unpaid appearance: "Payment for your last court appearance isn't in. Draft a message?" (no client name in the payload; §12). With no VAPID key, Today shows the same reminder in the app.
7. **Questions**: who owes me, earnings this month/year (§9).
8. **Polite dues reminder** drafted in the client's language from a template (client's name, case number, the hearing's day, the amount; no case facts, no AI): `POST /api/hearings/{id}/fee-reminder`. The lawyer decides whether to send.
9. **Receipts** on WhatsApp and a **year total** (Indian financial year) for tax time. Totals only, no tax advice.

### 10.1 Ledger rules
- **Money is `bigint` paise.** Never floats or decimal rupees; formatted only in the UI.
- **One line per rupee movement, append-only.** Charges positive (`appearance_fee`, `stage_fee`, `fixed_fee`), payments and write-offs negative, so a case balance is `SUM(amount_paise)`.
- **Never UPDATE or DELETE a ledger row.** A mistake gets a `reversal` row; a fix is a reversal plus a new row. A trigger blocks UPDATE (so no foreign key into the ledger may be `SET NULL`: that is an UPDATE).
- **Accrual happens only inside the confirmed-hearing transaction.** The scheduler only reads.
- **No stored balance column.** Balances are computed (a few ms per lawyer); add a cached total only if profiling demands it.
- **A payment belongs to one case.** If the client has several open cases, the card asks; never auto-split.
- **"Yes, paid" pays what is still owed for that hearing**, once: asking again returns the same payment. A payment card retried with the same `action_id` is saved once (a unique index on the ledger until `action_log`, D41, exists).
- **An advance is a payment only when the lawyer says it was paid** (`advance_paid`); naming an advance only records it on the fee agreement.
- **Soft duplicate warning**: same client, same amount within 24 h → "already recorded at 11:05?" (warns, doesn't block).

### 10.2 UPI link [PROPOSED] (D44)
- Format: `upi://pay?pa=<lawyer VPA>&pn=<payee name>&am=<rupees>&cu=INR&tn=<short note>`. No gateway, no fees, no money held.
- `upi://` links are not always tappable inside WhatsApp. So the message carries an https link to a small public page on our domain (`GET /pay/{token}`) that opens the client's UPI app or shows a QR code.
- The page shows only the lawyer's display name and the amount: no client name, no case details. Tokens are random and expire.
- Payment is **not** detected automatically; the lawyer records it (§10 item 4 and 6).

---

## 11. Client messages

**Status: [BUILT]; the fee line is [NEXT].**

1. Facts come **only from confirmed fields**: outcome, next date, purpose, client-owned tasks (and, **[NEXT]**, the fee line).
2. A checked template in the target language; Babel formats dates ("15 ஜனவரி 2027"). Messages name the hearing's own day unless it was today in IST (D23).
3. Free-text client tasks: Sarvam Translate with a key; with no key, a phrase lexicon (documents, receipts, ID proof, appear in person, fees); anything else stays in English and is flagged.
4. Translation backup: Groq LLM, accepted only if the output is in the target script and keeps every number (D27).
5. The regional text is shown with an English gloss; a validator checks the date and names match the facts.
6. The lawyer edits if needed, then **Share on WhatsApp** (`wa.me/<E.164>?text=…`), **Copy**, or the Web Share sheet. Never sent automatically. Sharing calls `POST /api/hearings/{id}/shared`.
7. On the phone, `web/src/features/messages/compose.ts` builds the same message from confirmed fields when the server's draft hasn't arrived or there's no signal.
8. **No case facts in messages**: dates, next steps, what the client must do, fees. **[LATER]**: a discreet "please call me" mode for sensitive family and criminal cases.

Languages: Tamil, Hindi, English **[BUILT]**. Malayalam, Kannada, Telugu, Marathi, Bengali **[LATER]**. A native speaker's review of the Tamil and Hindi templates is still to be done.

---

## 12. Notifications and the scheduler

**Status: [NEXT].**

### 12.1 What the lawyer is told
| Kind | When (workspace time, defaults) | Text (no client names) | Opens |
|---|---|---|---|
| `evening_check` | 19:00 | "2 hearings today have no update" | Day view, today |
| `hearing_tomorrow` | 19:00, with the evening check | "3 hearings tomorrow, first in Hall 4" | Day view, tomorrow |
| `client_must_appear` | 19:00 the day before | "A client must appear tomorrow" | That case, with "Send reminder" (WhatsApp, by tap) |
| `task_due` | 07:30 | "2 tasks due before tomorrow's hearings" | Tasks |
| `fee_due` | 19:00, when a fee accrued today is unpaid | "Did your clients pay today?" | Money, today |
| `lapsed_date` | 07:30 | "1 case has a date that passed with nothing recorded" | That case |

Notifications reach **only the lawyer**. Clients hear only from the lawyer's own WhatsApp tap. Lock screens are visible to anyone holding the phone, and push services store the encrypted payload, so payloads carry counts, not names; details load when the app opens.

### 12.2 How it runs (D39)
- **Timer:** an asyncio task started in the FastAPI lifespan, ticking every 60 s. It works only while holding `pg_try_advisory_lock(<constant>)`, so a second instance can never double-send.
- **Planner:** each tick finds workspaces whose local time has passed a reminder time and inserts `notification` rows with a `dedup_key` (e.g. `evening_check:2026-12-10`, `hearing_tomorrow:<case_id>:2026-12-11`) using `ON CONFLICT DO NOTHING`.
- **Sender:** claims due rows with `FOR UPDATE SKIP LOCKED`, sends via web push (VAPID, `pywebpush`), marks `sent` / `failed`, deletes a subscription on HTTP 404/410.
- **Housekeeping on the same tick:** purge sent notifications after 30 days; sweep demo workspaces older than 7 days.
- **A diary gets pushes only on phones its lawyer signed up** (Settings, then the browser's own prompt). Every diary is a demo one until sign-in (R3), so demo diaries get them too, but only that way (D58); the subscription goes when the diary is deleted or swept.
- **Built so far (D58):** the `fee_due` reminder only, one push per unpaid appearance (`dedup_key` `fee_due:<hearing_id>`), planned at 19:00 IST for hearings held and saved that day before 19:00; checked again just before sending, retried 3 times, 5 minutes apart. Subscriptions are accepted only on the browsers' own push-service hosts, so the server never posts to an address a client made up. The tick runs only when VAPID keys are set.
- **The app must stay always-on**: if the host sleeps it, reminders stop (another reason for D38).
- **iOS:** web push works only for apps added to the home screen (iOS 16.4+). The install prompt is part of onboarding; with no subscription the app shows "notifications off".
- **Keys:** `LAWTION_VAPID_PUBLIC_KEY`, `LAWTION_VAPID_PRIVATE_KEY`, `LAWTION_VAPID_SUBJECT`. Missing → `/api/capabilities` says "key not set" and the feature is hidden.

---

## 13. Data model

### 13.1 Conventions
- UUID primary keys (`gen_random_uuid()` / `uuid4`).
- `workspace_id` on every row, `ON DELETE CASCADE` to `workspace`.
- Enums are VARCHAR. **[NEXT]**: with real CHECK constraints (`create_constraint=True`, named constraints) — today `native_enum=False` creates **no** CHECK, so any string can be stored.
- `date` for calendar dates, `timestamptz` for moments. Money in `bigint` paise.
- Index order: **`workspace_id` first** in every composite index.

### 13.2 Entity relationships (current + [NEXT])
```mermaid
erDiagram
  workspace ||--o{ auth_session : "NEXT"
  workspace ||--o{ client : has
  workspace ||--o{ cases : has
  workspace ||--o{ push_subscription : "NEXT"
  workspace ||--o{ notification : "NEXT"
  workspace ||--o{ action_log : "NEXT"
  client ||--o{ cases : "primary client"
  cases ||--o{ case_contact : "NEXT"
  client ||--o{ case_contact : "NEXT"
  cases ||--o{ hearing_entry : has
  hearing_entry ||--o{ task : creates
  cases ||--o{ task : has
  hearing_entry ||--o{ client_message : drafts
  cases ||--o{ fee_agreement : "NEXT"
  fee_agreement ||--o{ fee_instalment : "NEXT"
  cases ||--o{ ledger_entry : "NEXT"
  hearing_entry |o--o{ ledger_entry : "NEXT accrues"
  fee_instalment |o--o{ ledger_entry : "NEXT"
  cases ||--o{ day_note : "NEXT"
```

### 13.3 Tables today [BUILT] (migrations `0001`–`0007`; the push tables of `0005` are in §12)
| Table | Columns |
|---|---|
| `workspace` | id, kind (`demo`/`real`), name, ai_consent, next_receipt_no (default 1), created_at |
| `client` | id, workspace_id, name (NULL until known, since `0007`), phone_e164, preferred_language (`en`/`ta`/`hi`), created_at |
| `cases` | id, workspace_id, case_number, case_number_norm (GIN trgm), petitioner, respondent, title (GIN trgm), category, court_name, court_hall, client_id → client SET NULL, status (`active`), next_date, next_purpose, last_outcome, next_item_no, our_side, case_type, opposite_advocate, opposite_advocate_phone, opposite_party_phone, allegations text[] (the lawyer's words, ≤ 10), advance_paise, corrections jsonb (edits after filing: field, from, to, at), created_at |
| `hearing_entry` | id, workspace_id, case_id, hearing_date, outcome (`adjourned`/`heard`/`order_reserved`/`disposed`), next_date, next_purpose, directions text[], raw_transcript, input_language, stt_provider (never written), extraction_source (`rules`/`llm`/`merged`), corrections jsonb, confirmed_at, appeared (default true), created_at |
| `task` | id, workspace_id, case_id, hearing_entry_id, owner (`lawyer`/`client`/`opposite_party`), description, due_before, status (`open`/`done`), created_at |
| `client_message` | id, workspace_id, hearing_entry_id, language, body, gloss_en, source (`template`/`translated`), shared_at, created_at |
| `case_contact` | id, workspace_id, case_id → cases CASCADE, client_id → client CASCADE, role (`family`/`surety`/`witness`/`other`), relation, created_at; `UNIQUE (case_id, client_id)` |
| `fee_agreement` | id, workspace_id, case_id, kind (`per_appearance`/`per_stage`/`fixed`, or NULL since `0007`: an amount whose kind isn't clear yet, never charged), appearance_fee_paise, total_paise, advance_paise, effective_from, superseded_at, created_at; one current row per case; CHECK the amount matches the kind |
| `ledger_entry` | id, workspace_id, case_id, client_id → client (no action), kind, amount_paise (CHECK sign by kind), occurred_on, recorded_at, hearing_entry_id, reverses_id, method, receipt_no, note, action_id; unique: one appearance fee per hearing, receipt per workspace, action per workspace, one reversal per line; trigger blocks UPDATE |

`cases.next_date`, `next_purpose`, `last_outcome`, `next_item_no` are denormalised from the latest saved hearing (D16) so lists, search and the briefing need no join. Audio is never stored. Migration `0004` built the parts of §13.4 marked **(built)** below.

### 13.4 Changes for the next version [NEXT] (from the database review, 2026-12-10)

**`workspace`** (add): `timezone` (default `Asia/Kolkata`), `lawyer_name`, `upi_vpa`, `upi_payee_name`, `next_receipt_no int default 1`, `evening_check_at time default 19:00`, `morning_brief_at time default 07:30`, `notifications_on bool default false`; CHECK on `kind`.

**`auth_session`** (new): id, workspace_id, `token_hash bytea UNIQUE` (SHA-256 of a random 32-byte token), created_at, last_seen_at, expires_at. The cookie carries the token, **never the workspace UUID** (today it does: §17).

**`client`** (keep the name; it now means "a person"): add `name_norm` (GIN trgm), `notes`, `updated_at`.

**`cases`** (change):
- `case_number` optional at intake (**built**), add `filed_on date`; `UNIQUE (workspace_id, case_number_norm) WHERE case_number_norm IS NOT NULL`.
- `petitioner`, `respondent` nullable; `title NOT NULL`, built from what is known (e.g. "Murugan (intake)").
- add `case_type` (`criminal`/`civil`/`family`), `case_type_status` (`ok`/`inferred`), `our_side` (`petitioner`/`respondent`/`complainant`/`accused`/`other`), `stage NOT NULL default 'pre_filing'`, `stage_changed_at`, `last_hearing_date`, `updated_at`, `search_text` (normalised parties + client + contacts + number, GIN trgm).
- One stage list for all types: `pre_filing, filed, notice, pleadings, evidence, arguments, orders, disposed, execution, appeal` (criminal: bail→filed, charges→pleadings, trial→evidence).
- CHECK `status IN ('active','disposed','closed')`. Keep `category` as free-text sub-type.

**`case_contact`** (new, **built**): id, workspace_id, case_id → cases CASCADE, client_id → client CASCADE, role (`family`/`surety`/`witness`/`other`), relation, created_at; `UNIQUE (case_id, client_id)`. The primary client stays `cases.client_id` (who gets messages and pays).

**`fee_agreement`** (new, versioned; **built** without `action_id`, with `advance_paise`): id, workspace_id, case_id, kind (`per_appearance`/`per_stage`/`fixed`), appearance_fee_paise, total_paise, effective_from, superseded_at, action_id, created_at; `UNIQUE (case_id) WHERE superseded_at IS NULL`; CHECK fields match the kind. A change closes the old row and inserts a new one.

**`fee_instalment`** (new): id, workspace_id, agreement_id → fee_agreement CASCADE, seq, due_at_stage (a stage, or NULL = at intake), amount_paise > 0; `UNIQUE (agreement_id, seq)`.

**`ledger_entry`** (new, append-only; **built** without `instalment_id`): id, workspace_id, case_id, client_id → client (no ON DELETE action: SET NULL would be an UPDATE, which the trigger refuses), kind (`appearance_fee`/`stage_fee`/`fixed_fee`/`payment`/`write_off`/`reversal`), amount_paise ≠ 0, occurred_on (IST date), recorded_at, hearing_entry_id, instalment_id, reverses_id, method (`cash`/`upi`/`bank`/`cheque`/`other`), receipt_no, note, action_id.
- CHECK sign by kind (fees > 0; payment, write_off < 0).
- `UNIQUE (hearing_entry_id) WHERE kind='appearance_fee'`; `UNIQUE (instalment_id) WHERE kind='stage_fee'`; `UNIQUE (reverses_id)`; `UNIQUE (workspace_id, receipt_no) WHERE receipt_no IS NOT NULL`.
- Trigger blocks UPDATE; DELETE only via the workspace cascade.

**`hearing_entry`** (add): `action_id uuid UNIQUE NOT NULL` (backfilled), `appeared bool default true` (**built**), `summary`. Drop or start writing `stt_provider`.

**`task`** (add): `done_at`, `updated_at`, CHECK on status; `due_before` defaults to the hearing's next date when not said.

**`day_note`** (new): id, workspace_id, case_id → cases CASCADE, day, body (≤ 500 chars), updated_at, action_id; `UNIQUE (workspace_id, case_id, day)`; upserted (versions kept in `action_log`).

**`action_log`** (new; audit + idempotency for every confirmed write): `id` = the client-generated `action_id`, workspace_id, kind (`new_case`/`hearing`/`payment`/`fee_agreement`/`stage_change`/`case_edit`/`task_status`/`day_note`/`reversal`), router_intent, router_confidence, transcript, input_language, extraction_source, corrections jsonb, request_hash, result jsonb, confirmed_at. **Questions are never written here.**

**`push_subscription`** (new): id, workspace_id, endpoint UNIQUE, p256dh, auth, device_label (e.g. "iPhone Safari"), created_at, last_ok_at, fail_count, disabled_at.

**`notification`** (new): id, workspace_id, kind (§12.1), dedup_key, due_at, status (`pending`/`sent`/`failed`/`skipped`), attempts, sent_at, last_error (code only), payload jsonb; `UNIQUE (workspace_id, dedup_key)`; partial index `(due_at) WHERE status='pending'`.

**`deletion_log`** (new): workspace_id, deleted_at. No personal data; used to re-delete after a backup restore.

### 13.5 Indexes [NEXT] (replace the single-column ones)
- `cases (workspace_id, next_date) WHERE status = 'active'`
- `hearing_entry (workspace_id, hearing_date)`
- `task (workspace_id, status, due_before)`
- `ledger_entry (workspace_id, case_id) INCLUDE (amount_paise)`
- `ledger_entry (workspace_id, occurred_on) WHERE kind = 'payment'`
- GIN trigram on `cases.search_text` and `client.name_norm`

### 13.6 Integrity rules [NEXT]
- **Idempotency:** the phone creates `action_id = crypto.randomUUID()` when the confirm card opens (the outbox reuses it on retry). Every confirmed write: `INSERT INTO action_log … ON CONFLICT (id) DO NOTHING`; no row → it's a retry, return the stored `result` (different `request_hash` → 409).
- **Save hearing, one transaction:** action_log → `SELECT … FOR UPDATE` the case → hearing + tasks → appearance fee (if appeared, per-appearance agreement) → stage change + due instalments → update `next_*` **only if** `hearing_date >= last_hearing_date` (a back-dated entry never moves the date backwards; today it does) → `disposed` sets status and stage → COMMIT.
- **Payment, one transaction:** action_log → `UPDATE workspace SET next_receipt_no = next_receipt_no + 1 RETURNING …` (gap-free receipts) → ledger row.
- **Workspace delete:** every FK cascades (or SET NULL for `client_id`, except the ledger's, which has no action and goes in the same statement); a test deletes a workspace with one row in every table and checks all are empty, with the table list from `Base.metadata`.

### 13.7 Database hosting and settings [PROPOSED] (D38)
- Railway managed Postgres, same project and Singapore region as the app, Pro plan; private URL only, no public TCP proxy; point-in-time recovery on from day one (it only covers time after it's enabled).
- Pool (single app instance, no PgBouncer): `pool_size=5, max_overflow=5, pool_pre_ping=True, pool_recycle=1800`, `connect_args={"command_timeout": 10, "server_settings": {"application_name": "lawtion", "statement_timeout": "5000", "idle_in_transaction_session_timeout": "10000", "timezone": "UTC"}}`. If PgBouncer is ever added in transaction mode, asyncpg needs `statement_cache_size=0`.
- Migrations take a `pg_advisory_lock` in `migrations/env.py` (start.sh migrates on every boot).

---

## 14. API

FastAPI → OpenAPI → `pnpm gen:api` → typed client in `web/src/lib/api/`. Generated files are never hand-edited; CI fails on drift. Every `/api` route except `session/demo`, `capabilities`, `health*`, `drafts/extract` and `understand` needs the session cookie (401 without). AI-backed routes answer **503 "key not set"** without a key and **403 "AI consent not given"** without consent.

### 14.1 Endpoints today [BUILT]
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health`, `/api/health/ready` | Liveness; readiness (DB reachable) |
| GET | `/api/capabilities` | Which providers are configured (`stt`, `llm`, `translate`, `tts`) → "key not set" UI. `stt_languages` gives the engine serving each input language, or `browser` with the reason; `stt` is the English one |
| POST | `/api/session/demo` | Create a demo workspace seeded from `fixtures/seed/demo.yaml`, set the httpOnly `lawtion_session` cookie |
| GET, PATCH, DELETE | `/api/workspace` | The workspace; set `ai_consent`; delete everything (DPDP) |
| GET | `/api/diary` | The whole diary (workspace, cases with history, tasks) in one call |
| GET, POST | `/api/cases` | List/search (token prefix, then pg_trgm); quick add (both parties required; the case number can come later) |
| GET | `/api/cases/{id}` | Case detail: history (each hearing with its `fee` and whether it is paid), open tasks, contacts, the money lines (`ledger`) and `billed_paise`/`paid_paise`/`balance_paise`; case lists and `/api/diary` carry the fee and totals too |
| POST | `/api/drafts/extract` | `{transcript, input_language, today?, case_id?}` → `HearingDraft`; works with no session (rules only) |
| POST | `/api/drafts/correct` | `{draft, utterance, today?}` → updated draft + `changed` fields |
| POST | `/api/understand` | The one mic (§8.7): `{transcript, input_language, today?, context?}` → `UnderstandResult` = `{intent: new_case \| hearing_update \| payment \| question \| unclear, confidence, source, choices?, new_case?, hearing?, payment?, question?, answer?, flags, ai_pending, timings_ms}`. Never writes; works with no session (rules only, no diary) |
| POST | `/api/cases` (extended 2026-12-12) | Also our side, case type, the opposite party's phone, allegations, opposite advocate and phone, contacts, `fee` (`FeeAgreementIn`), advance amount, `advance_paid` and method (a paid advance becomes a payment with a receipt). Every phone is stored as E.164; one that is not a number is a 422 |
| PATCH | `/api/cases/{id}` | Set or clear the case number, matter, court, hall, next date, our side, case type, allegations, the opposite party's phone, the opposite advocate and their phone, the advance agreed, the client's name, phone and language; correct a party's name (never cleared; the case is renamed) or one `contact`. Only the fields sent change; each change is kept in `cases.corrections`; 409 for a client detail with no client, unless `client_name` is sent too (null is fine with a phone), which adds them |
| PUT | `/api/cases/{id}/fee` | Agree a new fee; fees already charged keep their amount, the advance carries over |
| POST | `/api/hearings` | Confirm and save a hearing (`ConfirmedHearing`, with corrections audit); with `appeared` (default true) and a per-appearance fee, charges it in the same transaction and returns `fee` |
| POST | `/api/hearings/{id}/message` | `{language}` → `ClientMessageOut` (body, gloss_en, flags, source) |
| POST | `/api/hearings/{id}/payment` | "Yes, paid": `{method?, action_id?}` → `PaymentOut` for what is still owed on the hearing's fee (409 if it charged none) |
| POST | `/api/hearings/{id}/fee-reminder` | `{language}` → `ClientMessageOut`: the polite reminder for the hearing's fee (template only) |
| POST | `/api/hearings/{id}/shared` | Record that the lawyer shared it |
| POST | `/api/payments` | `PaymentCreate {case_id, amount_paise, method, occurred_on?, hearing_entry_id?, note?, action_id?}` → `PaymentOut` with the next receipt number |
| GET, POST, PATCH | `/api/tasks`, `/api/tasks/{id}` | Open/done tasks; add one by hand (`TaskCreate`); tick or undo |
| GET | `/api/briefing?date=` | The next court day's hearings grouped by hall |
| POST | `/api/speech` | Read-aloud audio for a line (Groq Orpheus; key + consent) |
| POST | `/api/stt` | Batch audio (multipart `audio` + `language`) → text |
| WS | `/ws/stt` | Streaming STT, then `understood`/`patch` for the new `lang` values (§7.2) |

### 14.2 Endpoints for the next version [NEXT]
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/cases` (extended further) | `action_id` (the rest is built, §14.1) |
| PATCH | `/api/cases/{id}` (extended further) | Change stage; `action_id` |
| POST | `/api/hearings` (extended further) | adds `action_id`, stage change (`appeared` is built) |
| POST | `/api/ledger/{id}/reverse` | Reverse a ledger line (`action_id`, reason) |
| GET | `/api/money/summary?period=` | Owed by client, received in period, financial-year total |
| POST | `/api/payments/{id}/message` | Receipt text in the client's language (shared by tap); the hearing fee reminder is built (§14.1) |
| GET | `/api/day?date=` | Day view: hearings by hall, notes, tasks due, fees due |
| PUT | `/api/cases/{id}/notes/{day}` | Upsert a day note (`action_id`) |
| POST, DELETE | `/api/push/subscription` | Register / remove this phone's web-push subscription **[BUILT]** |
| GET | `/api/push/public-key` | The VAPID public key (or null: "key not set") **[BUILT]** |
| POST | `/api/push/test` | "Notifications are on", sent to this diary's phones right after turning them on **[BUILT]** |
| PATCH | `/api/workspace` (extended) | `lawyer_name`, `upi_vpa`, `upi_payee_name`, reminder times, `notifications_on` |
| GET | `/pay/{token}` | Public UPI page (§10.2): opens the UPI app or shows a QR; lawyer name + amount only **[PROPOSED]** |
| POST | `/api/drafts/correct` (extended) | Also accepts `NewCaseDraft` and `PaymentDraft` |

### 14.3 Contract rules
- Change Pydantic models in `server/src/lawtion/domain/schemas.py` first, in their own PR on `backend-api`, run `pnpm gen:api`, commit the output, merge to `main`; then build on both sides.
- `HearingDraft`, `NewCaseDraft`, `PaymentDraft` use `Extracted[T]` for every value.
- Money crosses the API as integer paise.
- Errors: 401 no session, 403 no consent, 404 not in this workspace, 409 `action_id` reused with a different body, 422 validation, 503 key not set.

---

## 15. Frontend

### 15.1 Routes [BUILT]
| Route | Screen |
|---|---|
| `/` | Today (home) |
| `/welcome` | First-open story intro |
| `/capture` | Full-screen capture (glass mic, live transcript, language switch EN / தமிழ் / Tanglish, Type instead) → confirm card → client update |
| `/cases`, `/cases/$caseId` | Case shelf and case detail |
| `/tasks` | Tasks ("Whose court is the ball in?") |
| `/briefing` | Tomorrow's board, read aloud |
| `/settings` | AI consent, provider status, install, delete my data |

**[NEXT]**: Home becomes the **day view** (today's hearings with notes, tasks due, fees due) with the big mic at the bottom; a **Money** screen (owed, received, receipts); the mic's result screen switches on `intent` (new-case card, hearing card, payment card, spoken answer, "which one?" prompt). The exact layout is workstream A's call within Style 2 Calm and the law layer.

### 15.2 Feature folders (`web/src/features/`) [BUILT]
`briefing`, `capture` (VoiceCapture, store = Zustand state machine `idle → listening → processing → review → correcting → saving → share`, KeptOnPhone), `cases` (AddCaseForm, CaseShelf, CaseFile, CaseDetailPage), `confirm` (ConfirmCard, VoiceFix, editors, `draft.ts` with `applyCorrection`), `diary` (data hook `useDiary()`, formatting), `messages` (ClientUpdate, `compose.ts`, `whatsapp.ts`), `onboarding`, `settings` (InstallApp), `tasks`, `today` (CauseListBoard, HearingTicket, WaitingSlip).
**[NEXT]**: `router` result handling in `capture`, `intake` (new-case card), `money` (payment card, account, summary), `day` (day view + notes), `notifications` (permission + subscription).

### 15.3 Libraries (`web/src/lib/`) [BUILT]
`api/` (generated `schema.d.ts`, `client.ts`, `queries.ts`, `session.ts` auto-starts a demo session), `audio/` (mic, worklet, sttSocket, webSpeech, autoStop, speech), `offline/` (Dexie `db.ts`, `outbox.ts`, `copy.ts`, `network.ts`), `pwa/` (install, register), `haptics.ts`, `motion.ts`.

### 15.4 UX rules
- Touch targets ≥ 48 px; primary actions in the bottom third; high contrast for sunlight; haptic tick on start/stop (Android).
- Every voice action has a tap equivalent; typing is always one tap away; every AI value is editable.
- Dates the lawyer acts on are always in full with weekday and year; inferred values amber, missing red.
- Budgets: ≤ 170 KB gzipped JS before first interaction; mic live ≤ 300 ms after tap.
- The update toast never shows on the capture screen (updating reloads the page and can drop the mic).
- Visual system: Style 2 Calm (https://claude.ai/artifact/HNz9K8ToiNjLwxvXibHLNv), colour roles in `web/src/styles.css` (never raw hex), `caution` amber for inferred/ambiguous; law layer in `components/law/`; glass mic in `components/glass/`.

### 15.5 PWA
Manifest (maskable icons, standalone, shortcut to `/capture`), Apple touch icons and launch screens, update prompt, Android install prompt and iOS "Add to Home Screen" sheet **[BUILT]**. Push handler in `sw.ts` (show the notification, open the right screen on tap: an open window is routed in place, never reloaded) and the permission asked only after install on iOS **[BUILT]** (D58).

---

## 16. Offline

**[BUILT]**
- Dexie outbox keeps **words, not audio** (D25). Each queued item goes through the confirm card when online; nothing is extracted or saved in the background.
- The last diary is kept on the phone for reading (`lib/offline/copy.ts`).
- Requests use `networkMode: "always"` so they fail at once with no signal.

**[NEXT]**
- Dexie `version(2)`: keep `outbox` (now with `action_id` and `intent`), add `diary`, `dayView` (next 7 court days), `meta` (lastSyncedAt, workspaceId).
- Server-authoritative snapshot sync on open and on `online`; `?since=` sync using `updated_at` **[LATER]**.
- New cases and payments are never confirmed offline; they queue as words like hearings.
- "Delete my data" deletes the whole Dexie database, not just the outbox.

---

## 17. Privacy and security

**DPDP Act 2023 [BUILT]**
- Fictional demo data only; demo workspaces swept after 7 days.
- Nothing reaches an AI provider without the workspace's `ai_consent` (D15, D16); demo workspaces start with consent on, real ones off (D28).
- No audio stored; no PII in logs (structlog never logs transcripts or client data).
- One-tap delete of the whole workspace (server and phone copy).

**Known gap, fix before any real lawyer [NEXT]:** the `lawtion_session` cookie **is the workspace UUID** (`api/deps.py`). Anyone with it owns the diary forever; it never expires and can't be revoked. Replace with `auth_session` (random token, stored hashed, expiry, deleted on logout/delete). Real sign-in (phone OTP) **[LATER]**.

**[NEXT] / [PROPOSED]**
- **Logs:** never request bodies, transcripts, names, phones or amounts. Log only the exception class and constraint name for DB errors (asyncpg `IntegrityError` details contain values). SQLAlchemy `echo=False` in prod; Postgres `log_statement=none`.
- **Push payloads** carry no names (§12).
- **Encryption:** TLS, private DB network, no public DB proxy, the host's disk encryption (to confirm with Railway). No column encryption before the final (it breaks name search); later, encrypt `client.phone_e164` and transcripts with an app key.
- **Backups vs erasure:** deleted data stays in backups for the retention window (~4 weeks). The privacy notice says "erased from backups within 30 days"; `deletion_log` lets us re-delete after a restore.
- **Cookies:** httpOnly, `Secure`, `SameSite=Lax`; JSON-only write endpoints.
- **Rate limits** per workspace on AI-backed routes, to protect provider quotas **[LATER]**.
- **Providers:** Sarvam is India-hosted and preferred where quality is equal.

---

## 18. Deployment and operations

### 18.1 Local (what the judges run) [BUILT]
```
docker compose up --build            → http://localhost:3000   (LAWTION_PORT=3100 if 3000 is busy)
```
No `.env`, no keys. The `app` container migrates (`alembic upgrade head`) and serves; demo sessions seed themselves. Postgres gets no fixed host port unless `LAWTION_DB_PORT` is set.

### 18.2 Hosted today [BUILT] (D26)
- https://lawtion.vercel.app: Vercel container runtime (Hobby) builds the root Dockerfile as is (`PORT=3000` in project env); Neon Postgres (free, us-east-1) via `DATABASE_URL_UNPOOLED` (preferred; `sslmode`/`channel_binding` rewritten for asyncpg in `config.py`).
- Redeploy by hand: `vercel deploy --prod` from a checkout of `platform-deploy` (the project isn't linked to GitHub).
- Keep warm before judging: `gh variable set KEEP_WARM --body true` turns on `.github/workflows/keep-warm.yml`, plus a cron-job.org job on `/api/health` every 10 minutes.
- Checked on the URL: the image runs and migrates, the zero-key flow and all e2e pass (`E2E_BASE_URL=https://lawtion.vercel.app pnpm e2e`), `/ws/stt` works.

### 18.3 Target: Railway [PROPOSED] (D38)
| | |
|---|---|
| Region | Singapore (nearest to India; Railway has no India region) |
| Plan | Pro (~$20/month incl. $20 usage); needed for DB backups and point-in-time recovery |
| Services | `app` (root Dockerfile, always on: never enable sleeping) + managed Postgres, same project, private network |
| Deploy | Auto-deploy from `platform-deploy` (fed only from `main`) |
| Env | `DATABASE_URL` (private URL), `PORT=3000`, `LAWTION_ENV=prod`, provider keys, VAPID keys |
| Why | Closer to users (US East today), no cold starts or keep-warm hacks, DB beside the app, the scheduler needs an always-on process, GitHub deploys |
| Risks | Not free; community reports of WebSocket drops at Railway's edge (our STT sockets last 10–60 s and fall back); some India traffic reported routed to a distant edge |

**Switch checklist:**
1. Deploy to Railway Singapore; run the full e2e suite against it, including `/ws/stt`.
2. Measure tap-to-card time from a real phone in India on both hosts.
3. Turn on point-in-time recovery; confirm backups and encryption at rest on Railway's own pages.
4. Point the domain; update `CLAUDE.md`, this section and the decision log; retire `keep-warm.yml`.

### 18.4 Environment variables
| Variable | Default | Purpose | Status |
|---|---|---|---|
| `LAWTION_PORT`, `LAWTION_DB_PORT` | 3000 / random | Host ports, docker compose only | [BUILT] |
| `LAWTION_DATABASE_URL` (or `DATABASE_URL_UNPOOLED`, `DATABASE_URL`) | local compose URL | Postgres; `postgres://` rewritten to asyncpg | [BUILT] |
| `LAWTION_ENV` | `dev` | `dev` / `prod` / `test` | [BUILT] |
| `LAWTION_STATIC_DIR`, `LAWTION_SEED_PATH` | set in the image | SPA files; demo seed | [BUILT] |
| `LAWTION_SARVAM_API_KEY`, `LAWTION_OPENAI_API_KEY`, `LAWTION_GEMINI_API_KEY`, `LAWTION_GROQ_API_KEY`, `LAWTION_GROQ_API_KEY_BACKUP` | unset | Provider keys | [BUILT] |
| `LAWTION_ELEVENLABS_API_KEY` | unset | ElevenLabs Scribe (live STT); the key needs the Speech to Text permission | [BUILT] |
| `LAWTION_ELEVENLABS_MULTILANG` | false | ElevenLabs only: send `multilang_mode` for Tanglish and Hinglish (each language in its own script, v3 Live) | [BUILT], to try |
| `LAWTION_STT_ROUTE` | unset → `LAWTION_STT_PROVIDER` for every language | Engine per input language (`sarvam`/`elevenlabs`/`groq`), e.g. `ta_en:sarvam,hi_en:groq`; a bad entry stops start-up | [BUILT] |
| `LAWTION_LLM_FALLBACK`, `LAWTION_LLM_FALLBACK_MODEL` | unset | Backup LLM provider and model (e.g. `gemini` + a Flash-Lite model ID) | [BUILT] |
| `LAWTION_LLM_TIMEOUT_S` | `2.0` | Hard timeout for the LLM in `/api/understand` and voice corrections, backup included (D51) | [BUILT] |
| `LAWTION_LLM_MODEL_FAST` | unset | A second model on the main vendor, tried when the main model fails or is rate-limited (own limits on Groq) | [BUILT] |
| `LAWTION_LLM_COOLDOWN_S` | `20` | After a 429, skip that key and model this long (or the vendor's `retry-after`, up to 600 s) | [BUILT] |
| `LAWTION_LLM_CACHE_S` | `600` | Same prompt, same model within this time: answered from memory; `0` turns it off | [BUILT] |
| `LAWTION_AGENT_TIMEOUT_S` | `4.5` | The question agent (D61), all its steps together; the web waits 5 s for a spoken answer | [BUILT] |
| `LAWTION_SARVAM_STT_MODEL`, `LAWTION_GROQ_STT_MODEL`, `LAWTION_ELEVENLABS_STT_MODEL` | unset | Model per STT engine; `LAWTION_STT_MODEL` is the fallback for `LAWTION_STT_PROVIDER` (D52) | [BUILT] |
| `LAWTION_STT_PROVIDER` | `sarvam` | `sarvam`/`elevenlabs`/`groq`/`openai`/`gemini`/`browser` (the live mic uses the first three) | [BUILT] |
| `LAWTION_LLM_PROVIDER` | `openai` | `openai`/`gemini`/`sarvam`/`groq`/`none` | [BUILT] |
| `LAWTION_TRANSLATOR`, `LAWTION_TRANSLATE_FALLBACK` | `sarvam` / unset | Translation and its backup | [BUILT] |
| `LAWTION_STT_FALLBACK` | unset | STT tried when the others fail (live mic and `/api/stt`) | [BUILT] |
| `LAWTION_LLM_MODEL`, `LAWTION_STT_MODEL`, `LAWTION_TRANSLATE_MODEL` | unset | Model IDs (LLM runs only with key **and** model) | [BUILT] |
| `LAWTION_TTS_PROVIDER`, `LAWTION_TTS_MODEL`, `LAWTION_TTS_VOICE` | `sarvam` / unset | Read-aloud voice | [BUILT] |
| `LAWTION_ROUTER_SURE_P`, `LAWTION_ROUTER_SURE_MARGIN`, `LAWTION_ROUTER_ACCEPT_P` | `0.85` / `0.30` / `0.60` | When the intent model counts as sure, and what is accepted with no key (§8.1); unused until the model is trained | [BUILT] |
| `LAWTION_ROUTER_MODEL` | unset → `LAWTION_LLM_MODEL` | A smaller model just for intent, if the eval allows | [NEXT] |
| `LAWTION_VAPID_PUBLIC_KEY`, `LAWTION_VAPID_PRIVATE_KEY`, `LAWTION_VAPID_SUBJECT` | unset, unset, `https://lawtion.vercel.app` | Web push (the 7 pm fee reminder); a pair from `uv run lawtion-vapid-keys`; missing → "key not set" | [BUILT] |
| `LAWTION_PUBLIC_BASE_URL` | request host | Absolute links in messages (`/pay/{token}`) | [NEXT] |
| `LAWTION_SCHEDULER` | `on` | Turn the in-app scheduler off (tests, extra replicas) | [NEXT] |

Every new variable goes into `.env.example` with a comment and a safe default.

### 18.5 Observability
- `/api/health` (liveness), `/api/health/ready` (DB) [BUILT].
- structlog JSON logs, no PII [BUILT].
- `pg_stat_statements` and the host's metrics panel [PROPOSED].
- Per-request timing of STT, router, LLM, DB in logs (durations only) to track the 2–3 s target [NEXT].

---

## 19. Testing, eval and quality gates

**Definition of done** for any change (CLAUDE.md): lint, typecheck, tests, the eval if extraction/matching/messaging/routing changed, the contract (`pnpm gen:api` no diff), the zero-key path still works, docs updated.

| Layer | What | Status |
|---|---|---|
| Server | `uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest` (API tests on a real Postgres `lawtion_test` DB) | [BUILT] |
| Web | `pnpm lint && pnpm typecheck && pnpm test && pnpm build` | [BUILT] |
| E2E | Playwright `web/e2e`, Pixel 7 + iPhone 14 viewports, fake mic through the real AudioWorklet; `E2E_LIVE_STT=1` for a real key | [BUILT] |
| Eval | `uv run lawtion-eval`: 25 fixtures, next date / outcome / task owner / task precision / purpose all 100% (rules + ML); `--ai` compares providers | [BUILT] |
| ML hold-out | 260 hand-written updates never trained on; outcome 39% (rules) → 85% combined; retrain `uv run lawtion-ml-train` | [BUILT] |
| Migrations in tests | Switch `tests/conftest.py` from `create_all` to `alembic upgrade head`; upgrade → downgrade → upgrade round trip | [NEXT] |
| Eval harness for the one mic (`lawtion-eval --set intent\|intake\|payment\|question`) | Each line of `fixtures/eval/<set>/*.jsonl` goes through the engine; split by input language; `--ai` shows what the LLM adds or breaks; for parties, names, phones, amounts and dates, a value nobody said is counted. 10–13 example lines per set, no gates | [BUILT] |
| Eval sets at full size, with gates | Intent: 40 × 5 intents × 5 languages, hand-written, ≥ 97% overall and ≥ 94% per language, confidently wrong ≤ 1%. Intake (100): parties/client ≥ 95%, phone exact ≥ 95%, amount exact ≥ 98%, case type ≥ 90%. Payments (80): amount exact ≥ 98%, client ≥ 95%. Questions (120 incl. 20 advice): type ≥ 95%, advice refused 100%. Normalisers: 300 unit cases at 100% (lakh, dedh, rendu aayiram, kal, next Monday on a Monday). Names (`--set names`: Selvi/Selvy, Lakshmi/Laxmi, Karthik/Karthick, Tamil and Devanagari script): top-1 ≥ 95%. The 4 demo sentences × 5 languages × keys/no keys: 100% in CI. Speed: rules path p95 ≤ 100 ms server-side, LLM path p95 ≤ 2 s | [NEXT] |
| New tests | Idempotency (same `action_id` twice → one row; different body → 409); concurrent saves; back-dated hearing doesn't move `next_date`; ledger arithmetic (fee → payment → reversal → balance); instalment due exactly once; money CHECKs; full workspace delete; IST "today" at 23:30 UTC | [NEXT] |
| STT choice | The team speaks into the running app in all five input languages with each engine (§7.4); no recorded test set | [NEXT] |
| Devices | Weekly by hand: Android Chrome; iOS Safari tab and installed (WebKit can't fake a mic in CI) | [BUILT] |

Never lower eval accuracy without saying so in the PR.

---

## 20. Decision log

### Accepted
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
| D31 | 2026-12-09 | Target user: one district-court lawyer working alone, in criminal, civil (incl. small business) and family practice; India-wide | District courts hold ~88% of the backlog; these practices have many short hearings, clients who must act or appear, and regional-language clients | All lawyers; High Court/Supreme Court; firms; teams with juniors |
| D32 | 2026-12-09 | One screen, one mic: the mic decides between new case, hearing update, payment and question | One action to learn; the demo tells one story; voice is the product | Separate buttons/screens per job |
| D33 | 2026-12-09 | Money model "your diary is your bill": fee agreed at intake, accrued per saved hearing or stage, payments by voice, optional UPI fee line, questions about money | Money follows from what the lawyer already says, with no "accounts" work; it is the lawyer's livelihood (the hackathon theme) | A separate expense/fee tracker the lawyer fills in |
| D34 | 2026-12-09 | Cut from the final-round version: clashes and colleague handoff, juniors/clerks, per-practice special tools; offline and privacy hardening deferred to production-readiness | Single-lawyer scope and one clear demo story | Building all researched features |
| D35 | 2026-12-10 | The mic runs a router with four fixed actions (rules + small models, then one LLM call only when unsure), not an open-ended agent loop | Speed (card in under a second on the rules path), predictable, honest, cheap, works with no key | Agent loop with tools (3–6 sequential AI calls, 5–15 s) |
| D36 | 2026-12-10 | STT: Sarvam Saaras v4 realtime and ElevenLabs Scribe v3 Live behind one `StreamingSttProvider`, with the diary's names as keyterms; the engine per input language is a setting (`LAWTION_STT_ROUTE`), chosen by the team speaking into the running app in all five languages; Groq Whisper stays as the last fallback | Both are strong on Indian speech and support streaming and keyterms; a per-language setting means no single winner is needed; a 200-clip recorded test was not practical | A recorded 200-clip bake-off; running both engines at once and merging; Groq Whisper as main (D27) |
| D37 | 2026-12-10 | LLM (only when rules are unsure): Groq GPT-OSS (120B, or 20B if within 1 point on our eval) in strict `json_schema`, backup Gemini 3.5 Flash-Lite; 2 s timeout. Sarvam-105B for offline jobs only | Groq is the fastest with constrained output; Gemini is a different failure domain; Sarvam-105B's ~2 s to first token is too slow for the live path | Sarvam-105B as backup; OpenAI small models |
| D45 | 2026-12-10 | `/ws/stt` also returns the understanding: `preview` after ~1 s of silence, `understood` after the final, `patch` when the LLM changes fields; `POST /api/understand` for typing and the outbox | Saves a round trip; the card can be on screen before auto-stop's 4 s pause ends; the lawyer never waits on the LLM | A second HTTP request after every recording; shortening auto-stop (cut real updates early) |
| D46 | 2026-12-10 | Five input languages (`en`, `hi`, `ta`, `ta_en`, `hi_en`); the STT transcript is the record; rules, models and matching run on a deterministic Latin transliteration with an alignment map; never translate before extracting | One feature space for all five languages; evidence spans stay true; works with no key | Translate to English first (rewrites numbers, breaks evidence, needs a key); relying on one vendor's translit mode |
| D47 | 2026-12-10 | "The LLM points, our code parses": the LLM returns verbatim spans for dates, amounts, phone numbers, case numbers and names (or a candidate index); our normalisers compute every value | Makes invented numbers impossible by construction, not just caught afterwards | LLM returns ISO dates, paise and digits, checked after |
| D48 | 2026-12-10 | New local models (intent, question type) are the same plain-Python logistic regression as D17, on the Latin view; no transformer models in the image for the final | Under 5 ms, ~0.5 MB each, no new runtime; the gain from MuRIL/IndicBERT on short text doesn't justify ~250 MB and days of work | MuRIL/IndicBERT exported to ONNX; a slot tagger |
| D49 | 2026-12-10 | `/ws/stt` sends `preview`, `understood` and `patch` only to clients that connect with the new `lang` values | Today's app calls `/api/drafts/extract` after the final; running the engine for it too would cost two LLM calls per update | An opt-in query parameter; sending the events to everyone |
| D50 | 2026-12-10 | Until the intent model is trained, temporary router rules decide (§8.1) | §8.1's "sure" needs the model, which would otherwise make every zero-key request `unclear` | Wait for the model; call the LLM for every utterance |
| D51 | 2026-12-10 | LLM timeouts per call site: 2 s for `/api/understand` and voice corrections, the Gemini backup inside the same 2 s; `/api/drafts/extract` and translation keep their longer timeout | The mic must answer fast; slower calls that succeed today shouldn't start failing | One 2 s timeout everywhere |
| D52 | 2026-12-10 | One model variable per STT engine, with `LAWTION_STT_MODEL` as the fallback for `LAWTION_STT_PROVIDER` | With an engine per language, one shared variable would send a Whisper model name to Sarvam | One shared `LAWTION_STT_MODEL` |
| D53 | 2026-12-10 | When matching finds no confident case, reload the workspace context once and rematch | The cache is per instance; this finds a newly saved case without a database change | A `data_version` column now (needs a migration) |
| D54 | 2026-12-10 | A live speech engine that fails is replaced within the session: the next in the chain gets the audio from the start, held in memory only | The lawyer shouldn't have to speak twice; replaces D27's batch re-read of a failed final | Sending the error and falling back to the phone; a batch call per backup vendor |
| D55 | 2026-12-10 | Inside the mic's 2 s, the main LLM gets 60% of the time and the backup the rest; a quick failure hands over at once | A slow main must still leave the backup time to answer | An equal split; running both at once (twice the cost and data sent) |
| D56 | 2026-12-10 | Proposed in PR #56 (agreed once merged): with no key, a sure intent model wins over a single money or intake rule, with a "Read as …" header; hearing rules (outcome, date, duty) are never overruled | On blind4, 23 of 25 asks were the money rule firing on intakes that mention an advance while the model was right; 88.0% → 96.4%, no new wrong card on any set | Always ask on a rule conflict (D50 as written); let a sure model overrule any one rule (also overruled court duties such as "directed to pay") |
| D57 | 2026-12-12 | Money, first part: a per-appearance fee in the case file (set at intake, changeable), charged by each saved hearing the lawyer appeared at; after saving, "Did {client} pay the ₹X?" (Yes records it, No drafts a reminder in the client's language for the lawyer to share); a 7 pm IST push on the hearing day, once per unpaid appearance, with an in-app reminder when no VAPID key is set. Accepts D40 (append-only ledger in paise) for this; `action_id` only on payments until D41 | Nikhil's flow for the lawyer's livelihood, with Vishaal's go-ahead to connect the web to the backend (2026-12-12); the ledger keeps every rupee explainable | Fees as a column on the hearing; a balance column on the case; asking only in the evening |
| D58 | 2026-12-12 | The 7 pm fee push (D57) is built on D39 (a `notification` queue in Postgres and an in-process tick under an advisory lock) and D43 (VAPID, `pywebpush`, no names in payloads), for this one reminder only. Demo diaries get it too, but only on a phone the lawyer signed up in Settings (§12.2 said demo workspaces never get notifications). Subscriptions only on the browsers' push-service hosts | Every diary is a demo one until sign-in (R3), so the rule as written meant nobody, judges included, would ever get the reminder; signing up is the lawyer's own tap and the browser's prompt either way. Proposed by Nikhil; approved by Vishaal on 2026-12-12 | Keep the rule (push unseen until R3); a push vendor; a hosted cron |
| D59 | 2026-12-13 | The new-case card's details live on `cases`: allegations as `text[]`, the other side's own phone, the agreed advance, and the history of later edits (`corrections` jsonb). "Advance paid" is read from the ledger, never stored twice. Every typed phone is normalised to E.164 or refused | Allegations are read and written whole and never queried one by one (like `hearing_entry.directions`); an unpaid advance with no fee was being dropped; a wrong number must not receive a client's message | A child table for allegations; an `advance_paid` column beside the ledger; waiting for `action_log` |
| D60 | 2026-12-13 | A detail is kept even before the rest of it is known (migration `0007`): a client or contact with a phone and no name, and a fee amount whose kind isn't clear, which charges nothing until the lawyer sets it. The web files the matter's words as `allegations`, and leaves `category` empty unless both were heard | Filing was dropping what the lawyer said; asking first would hold up the save, and guessing the kind would bill on a guess | Refusing to file until complete; taking "fixed" or "each hearing" as the default |
| D61 | 2026-12-13 | A small diary agent answers the questions the templates can't (§9): fixed read-only tools over this workspace's diary, max 3 steps, our code computes, every fact in the answer checked against the tool results, template answer kept on any failure. The new-case card reads allegations by their usual names, whose phone is whose and the other side's advocate (`understand/extract/other_side.py`). Amends §9 and CLAUDE.md principle 5 ("the AI never writes the answer") for those questions only | Off-script questions ("how many clients", "who paid me most") got a wrong template answer from a confidently wrong type Approved by Vishaal on 2026-12-13. | LLM writes every answer (slower, costs quota on every question); more templates only (never covers off-script questions) |
| D62 | 2026-12-13 | The mic does a fifth fixed thing: change one detail of a case already in the diary ("change the opposing party's name in X versus Y from A to B", "correct the client's phone in Z's case to …"). A fixed rule ahead of the router sends these to a change card (`CaseEditDraft`, `understand/extract/case_edit.py`): the case found by matching, what changes (the `CasePatch` field names; "the other side" resolved to petitioner or respondent from the matched case), the diary's value now and the new value as said. Nothing is saved until the lawyer taps; the save is `PATCH /api/cases/{id}`, which keeps the old value. The intent model is unchanged (it never sees this intent). Approved by Vishaal on 2026-12-13. | In phone testing the request was offered "New case / Update" and the update built a hearing card with a guessed outcome. Editing by voice is a real job a lawyer has; one more fixed action keeps it a router (D35), fast and honest | Open the case page and let the lawyer tap the line (no voice edit); a free-form agent |
| D62a | 2026-12-13 | The change card (D62) also covers a case's fee and advance: fees through `PUT /api/cases/{id}/fee`, so what was already charged keeps its amount. `case_status` answers one detail of one case from its file (`QuestionPlan.asked_about`); a detail not in the diary is said to be missing. | Phone tests: "change the fee in X's case from 1,500 to 2,000" was read as a payment; "what is the fee for X's case?" got "I can't answer that yet". | Leave fees to the case page only (no voice); let the diary agent (D61) answer detail questions (needs a key). |

### Proposed (not yet signed off: hosting, database, money, sessions, push and UPI; discuss before building on them)
| # | Date | Proposal | Why | Alternatives considered |
|---|---|---|---|---|
| D38 | 2026-12-10 | Move hosting to Railway Singapore (Pro): app always on, managed Postgres in the same project with point-in-time recovery, auto-deploy from `platform-deploy` | Today's US East hosting adds a long round trip from India per request; no cold starts; the scheduler needs an always-on process; backups | Stay on Vercel + Neon; Vercel Mumbai functions; Neon Singapore; Supabase; Render |
| D39 | 2026-12-10 | Postgres is the only store: notification queue table + in-process scheduler tick under an advisory lock; no Redis, Celery or pg_cron | Same behaviour under `docker compose` with zero config; fewer moving parts | Redis + worker; pg_cron; a hosted cron |
| D40 | 2026-12-10 | Money as an append-only ledger in integer paise; no stored balances; reversals instead of edits (**accepted 2026-12-12 with D57**) | Every rupee explainable; receipts and year totals always add up | Mutable balance columns; numeric rupees |
| D41 | 2026-12-10 | Client-generated `action_id` on every confirmed write + `action_log` for idempotency and audit | Flaky mobile networks and the offline outbox must never save twice | Server-side dedup by content |
| D42 | 2026-12-10 | `auth_session` with a random hashed token replaces the workspace UUID cookie | The current cookie never expires and can't be revoked | Signed JWT cookie |
| D43 | 2026-12-10 | Web push (VAPID, `pywebpush`) for lawyer notifications; payloads without client names | No paid service; works on Android and installed iOS PWAs | A push vendor (OneSignal, FCM SDK); SMS |
| D44 | 2026-12-10 | UPI fee line links to our own `/pay/{token}` page that opens the UPI app or shows a QR, with the lawyer's own UPI ID | `upi://` links aren't reliably tappable in WhatsApp; no gateway, no money held | A payment gateway; raw `upi://` links only |

---

## 21. Team, ownership and roadmap

### 21.1 Workstreams
The contract between them is the **OpenAPI schema** and the draft models (`HearingDraft`, and **[NEXT]** `NewCaseDraft`, `PaymentDraft`, `UnderstandResult`) in `server/src/lawtion/domain/schemas.py`.

| | Workstream | Owner | Paths | Branch |
|---|---|---|---|---|
| **A** | Voice & PWA client: capture, cards, day view, money screens, offline, PWA, push on the phone | Nikhil | `web/**` | `web-frontend` |
| **B** | Intelligence: router, extraction, grounding, matching, corrections, answers, messaging, providers, eval | Karur | `server/src/lawtion/{extraction,matching,corrections,messaging,speech,providers,eval}` (+ **[NEXT]** `router`, `answers`), `fixtures/eval` | `ai-voice` |
| **C** | Platform & integration: API routes, contract, DB and migrations, money and scheduler plumbing, sessions, Docker, CI, deploy, e2e, seed | Karur (was Vishaal, the lead, until 2026-11-30); database design by the assigned database engineer | `server/src/lawtion/{api,db,domain,main.py,config.py}` (+ **[NEXT]** `money`, `scheduler`), `server/migrations`, infra files, `fixtures/seed` | `backend-api` |

Vishaal (lead) owns product decisions and this document.

### 21.2 Working agreement
- **Branches** (D30): work on your area's branch; merge `main` into it daily; PR into `main` every day or two (CI green, one teammate reviews, merge commit, **never delete the branch**). Going live: PR `main` → `platform-deploy`.
- **Contract first:** `schemas.py` changes land on `backend-api` → `main` first; then the other branches pull `main` and build.
- **Ownership:** don't edit another workstream's paths without telling the owner. Shared files (`schemas.py`, `CLAUDE.md`, this document) change by PR.
- **Data:** fictional only. Never commit real client data or keys.
- **Commits:** title `[ Type ] brief line`; plain messages; **no `Co-Authored-By` or any AI attribution**.
- **Sync:** a 10-minute daily check-in: what merged, what's blocked, what changes in the contract.

### 21.3 History
- **Round 2 (M0–M5, done 2026-11-30):** P0 contract, typed and voice flows on real Android and iPhone, voice corrections, case picker, offline outbox, spoken briefing, hosted on Vercel, eval 100%. Selected for the final round.

### 21.4 Roadmap for the final round, in order
| # | Step | Area | Depends on |
|---|---|---|---|
| 1 | Engine set-up: contract for `/api/understand` and the WS events, the `understand/` skeleton, `StreamingSttProvider` + Sarvam and ElevenLabs adapters, LLM main/backup adapters, shared clients, context cache (decisions D35–D37, D45–D48). Sign off D38–D44 after the database review | Lead | |
| 2 | Contract PR: `UnderstandResult`, `NewCaseDraft`, `PaymentDraft`, `CaseIntake`, `PaymentConfirmed`, `Answer`, `action_id` + `appeared` on hearings, money and day-view responses; `pnpm gen:api` | C | 1 |
| 3 | Migrations `0004` (new tables, nullable columns, indexes concurrently) and `0005` (backfill, NOT NULL, CHECKs `NOT VALID` then `VALIDATE`, case-number unique) | C + DB engineer | 2 |
| 4 | Safe `save_hearing`: lock, forward-only next date, fee accrual, stage instalments, idempotency | C | 3 |
| 5 | Fill the engine: normalisers, router + intent and question-type models, intake/payment/question extractors, LLM call, eval sets (§8.7, §8.8, §19) | B | 1, 2 |
| 6 | Question query types + answers (IST-aware) + spoken answers (Groq/Sarvam/phone) | B + C | 3 |
| 7 | Web: result screen per intent, new-case card, payment card, day view with notes, money screen | A | 2 (stubs), 4–6 (real) |
| 8 | Seed with fees, payments, an intake case without number, a lapsed case, day notes; tests on migrations; full-delete test | C | 3–4 |
| 9 | Railway Singapore: deploy, e2e, latency check, PITR on, switch | C | 1 |
| 10 | `auth_session` (before any real lawyer; ideally before the demo) | C + A | 3 |
| 11 | Push subscriptions + scheduler + evening check, then the other reminders | C + A | 3, 9 |
| 12 | UPI fee line + `/pay/{token}` page; receipts | B + C + A | 4 |
| 13 | Dexie v2 day-view cache, `action_id` in the outbox | A | 2 |
| 14 | Deletion log, privacy notice text, log scrubbing | C | 3 |
| 15 | Rehearse the 3-minute demo (§1) on a real Android and a real iPhone | All | all |

Court visits (Chennai family court and a magistrate court, 15 minutes with 2–3 lawyers each) run in parallel to validate dates, fees and client-communication habits.

---

## 22. Scale, risks and what to revisit

### 22.1 Load estimate
- Per lawyer: 50–400 open cases, ~10k hearings and ~20k ledger rows over years; 20–40 mic presses a day.
- Every query is scoped by workspace and indexed `workspace_id`-first, so it stays a small index scan for thousands of lawyers on one Postgres.
- One app instance handles the hackathon and early real use; the scheduler's advisory lock and `SKIP LOCKED` already allow a second instance.
- AI cost per lawyer (rough): ~10 minutes of speech a day ≈ 5 hours a month → about ₹150/month on Saaras v4 at ~₹30/hour, or well under a dollar on Groq Whisper turbo; LLM calls only when rules are unsure, a fraction of a rupee each.

### 22.2 Risks
| Risk | Mitigation |
|---|---|
| Wrong intent (e.g. a payment read as an update) | Two layers, "unclear" asks with two buttons, intent eval set, nothing saved without the card |
| Names, phone numbers and amounts misheard | Names hint to STT, top-3 matching with "which one?", amounts and phones highlighted, typing one tap away |
| Indian name spellings break matching | Shared normaliser (§8.6), name-variant eval fixtures |
| Fee accrued wrongly | Accrual only inside the confirmed transaction; unique per hearing; untick "appeared"; reversals |
| iOS web push needs home-screen install | Install prompt in onboarding; "notifications off" state |
| Railway WebSocket edge drops | Short sockets, existing fallback to the phone's recognizer, e2e on Railway before switching |
| Provider rate limits (Groq free tier) | Backup key, Sarvam fallback, slower previews |
| Deleted data in backups for ~4 weeks | Notice text + `deletion_log` re-delete after restore |
| Session cookie = workspace UUID | `auth_session` (D42) before any real lawyer |

### 22.3 Revisit as it grows
- A cached balance per case, only if money queries show up in profiling.
- PgBouncer and more app instances when one instance is not enough.
- Column encryption for phones and transcripts.
- `?since=` incremental sync for the phone.
- Court holiday calendars per state (and second Saturdays).
- Real sign-in (phone OTP) and multi-member workspaces for chambers with juniors.
- Self-hosted Indic STT/LLM if volume makes provider costs matter.

---

## 23. Open questions
- [ ] Should the UPI fee line be on by default in client messages, or turned on per case?
- [ ] What script does Scribe write for Tanglish and Hinglish, and Saaras for Tamil in each mode? (Saaras v4 keyterms do work on its realtime socket, §7.4.)
- [ ] Does Saaras realtime accept a replayed session faster than real time (D54)? (Scribe's keyterm limits: 50 × 20 characters, §7.4.)
- [x] Does ElevenLabs' India data residency need an enterprise plan? Yes, and it is a separate account and key (§7.4).
- [ ] Railway: confirm on its own pages that Hobby has no backups, the storage price, and encryption at rest for volumes and backups.
- [ ] Does Groq cache our static prompt prefix for GPT-OSS? Did its prices change on 1 Dec 2026?
- [ ] How strict is Gemini's OpenAI-compatible `json_schema`, and its time to first token on short prompts? Does 3.5 Flash-Lite accept `reasoning_effort: minimal` (documented for 3.1 Flash-Lite and 3 Flash)?
- [ ] What should the evening check time default to for district courts (19:00 assumed)?
- [ ] Native speaker review of the Tamil and Hindi templates.
- [ ] Court visits: how lawyers note dates today, what they missed last month, how clients hear updates, how fees are tracked.

---

## 24. Glossary
| Term | Meaning |
|---|---|
| Cause list | The court's daily list of cases to be heard, with item numbers |
| Court hall | The courtroom a case is listed in |
| Next date | The date the court gives for the next hearing |
| Adjourned | The hearing was put off to a next date |
| Order reserved | The judge will give the order later |
| Disposed | The case is decided or closed |
| Vakalat / vakalatnama | The client's written authority for the lawyer to act |
| Munshi | A lawyer's clerk; LAWTION is "your voice munshi" |
| Surety | A person who guarantees an accused will appear (bail) |
| Tanglish / Hinglish | Tamil-English / Hindi-English mixed speech |
| Stage | Where a case is: pre-filing, filed, notice, pleadings, evidence, arguments, orders, disposed, execution, appeal |
| Paise | 1/100 of a rupee; all money is stored in paise |
| VPA | A UPI ID, e.g. `name@bank` |
| IST | India Standard Time (Asia/Kolkata, UTC+5:30) |
| DPDP | Digital Personal Data Protection Act, 2023 |
| PITR | Point-in-time recovery: restoring the database to any moment in the retention window |
| `Extracted[T]` | A value with `status`, `evidence` and `note` |
| `action_id` | A client-generated UUID that makes a confirmed write safe to retry |

---

## 25. Sources
- Sarvam realtime STT: https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-api · https://docs.sarvam.ai/api-reference/speech-to-text/transcribe/realtime/ws
- Sarvam Saaras v4: https://www.marktechpost.com/2026/09/26/sarvam-ai-releases-saaras-v4-a-speech-to-text-model-for-all-22-indian-languages-and-global-english/ · pricing: https://docs.sarvam.ai/api/getting-started/pricing · https://www.dograh.com/hub/blogs/sarvam-ai-pricing
- Sarvam models (30B retired): https://docs.sarvam.ai/changelog/2026/8/18 · chat/structured output: https://docs.sarvam.ai/api/chat-completion/overview
- Groq pricing: https://plugsky.com/articles/groq-pricing · https://paywithlocus.com/guides/groq-api-pricing
- Gemini 3.5 Flash-Lite pricing: https://www.eesel.ai/blog/gemini-3-5-flash-lite-pricing · Gemini transcribe: https://ai.google.dev/gemini-api/docs/transcribe
- OpenAI speech models: https://developers.openai.com/api/docs/models/gpt-live-transcribe
- Indian-language STT benchmark: https://www.businessworld.in/article/global-ai-firms-lag-indian-rivals-in-speech-recognition-benchmark-finds-593680 · WER vs CER for Tamil: https://benchmarks.speko.ai/blog/wer-vs-cer/
- Railway: managed Postgres https://blog.railway.com/p/managed-postgres · backups https://docs.railway.com/guides/postgres-backups-restores · PITR https://docs.railway.com/volumes/point-in-time-recovery · plans https://docs.railway.com/pricing/plans · regions https://docs.railway.com/deployments/regions · app sleeping https://docs.railway.com/reference/app-sleeping · WebSocket edge reports https://station.railway.com/questions/edge-proxy-closes-all-websocket-connecti-72fd57b6 · India routing report https://station.railway.com/questions/indian-traffic-routed-to-gru1-sao-paulo-12543241
- Neon regions: https://neon.com/docs/introduction/regions · Supabase pricing: https://supabase.com/pricing
- District-court pendency: https://eparlib.sansad.in/bitstream/123456789/2997516/1/AU1020_lPso3F.pdf
- Web Speech API support: https://bugs.webkit.org/show_bug.cgi?id=225298 · iOS PWA mic issues: https://bugs.webkit.org/show_bug.cgi?id=319706 · https://firt.dev/notes/pwa-ios/
- Wispr (no public API verified): https://techcrunch.com/2026/05/09/voice-ai-in-india-is-hard-wispr-flow-is-betting-on-it-anyway/
- Team plan doc: https://claude.ai/artifact/JEH9B6WgW8hdpEV6cea6qn
