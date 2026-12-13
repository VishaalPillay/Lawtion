<div align="center">

<img src="docs/images/banner.webp" alt="The lawtion wordmark with an orange studio microphone standing in front of it">

# LAWTION

**Your voice munshi.** A voice-first court diary for India's district-court lawyers.

Speak one sentence after a hearing. LAWTION fills in the case diary, adds the fee and drafts the
client's update in Tamil, Hindi or English.

**[Live app](https://lawtion.onrender.com)** · [Run it locally](#run-it-locally) · [Try it in two minutes](#try-it-in-two-minutes) · [Architecture](#architecture) · [ML models](#the-ml-models) · [Full system design](docs/ARCHITECTURE.md)

[![CI](https://github.com/VishaalPillay/Lawtion/actions/workflows/ci.yml/badge.svg)](https://github.com/VishaalPillay/Lawtion/actions/workflows/ci.yml)

<sub>Scaler × Wispr · India Runs on Voice · Final round · Team Claude Coders · Theme: Livelihoods and small business</sub>

</div>

---

## One mic, five jobs

The lawyer taps one button and talks, in English, Hindi, Tamil, Tanglish or Hinglish. LAWTION works out what they meant and shows the right card.

![Five phone screens, one for each job: a hearing update, a new case, a payment, a question and a changed detail](docs/images/five-jobs.webp)

| Job | Say something like | What you get |
|---|---|---|
| **Hearing update** | *"Ramesh versus Suresh case, January 18ku adjourn aagiduchu for evidence. Client original rent receipts kondu varanum."* | Outcome, next date, purpose and tasks on one card, then a message for the client |
| **New case** | *"New case, Murugan against Selvam, property dispute, my client is Murugan, he speaks Tamil"* | A case file with the parties, case type, phone, language and fee |
| **Payment** | *"Ramesh paid 2,000 by UPI"* | A payment card, then a receipt and an updated balance |
| **Question** | *"What do I have tomorrow?"* | An answer from the lawyer's own diary, which can be read aloud |
| **Change a detail** | *"Change the opposing party's name in Ramesh versus Suresh from Suresh to Ravi"* | The old and new value side by side |

If it can't tell which job was meant, it asks with buttons. **Nothing is saved until the lawyer taps, and nothing is ever sent automatically.**

## Run it locally

You need Docker with Compose v2.24 or newer (any recent Docker Desktop). No `.env` and no API keys.

```bash
git clone https://github.com/VishaalPillay/Lawtion.git
cd Lawtion
docker compose up --build
```

Open **http://localhost:3000**. The first build takes a few minutes. Postgres starts beside the app, and migrations and the demo data run on their own.

- **No keys needed to start.** Without keys, the app uses our own rules and ML models, checked message templates and the browser's own speech recognition (or typing). The [live app](https://lawtion.onrender.com) has keys set and also uses ElevenLabs, Groq and Sarvam. See [AI services and keys](#ai-services-and-keys).
- **It's a phone app.** On a laptop it opens in a phone-width column. Your browser's device toolbar (Chrome DevTools → phone) gives the truest view.
- **Port 3000 busy?** Run `LAWTION_PORT=3100 docker compose up` and open http://localhost:3100.
- **Start over:** `docker compose down -v` clears the database.

### Hackathon requirements

| Requirement | How this repo meets it |
|---|---|
| Public GitHub project | This repository |
| `docker-compose.yml`, one command | `docker compose up --build` at the root starts the app and Postgres |
| App on a port in `docker-compose.yml` | The `app` service publishes **3000:3000** (`LAWTION_PORT` changes the host side only if you set it). Postgres takes no fixed host port, so it never clashes with one already on your machine |
| Main screen with no secret keys | Yes. Every AI feature falls back and shows `key not set`; nothing crashes |
| `.env.example`, starts without `.env` | [`.env.example`](.env.example) lists every optional variable with a comment. Compose loads `.env` only if it exists |
| Own code written during the hackathon | About 33,000 lines of app code and 14,000 lines of tests (first commit 28 Nov 2026) |

## Try it in two minutes

All cases, clients and phone numbers in the demo are fictional. Every visitor gets their own demo diary. Open the [live app](https://lawtion.onrender.com) on a phone: the mic needs HTTPS, which the live link has.

1. **Swipe up to step inside.** Home shows the next hearing, with your court board below it.
2. Tap the **mic** and speak, or tap **Type instead** and paste:
   > Ramesh versus Suresh, rental dispute. Matter adjourned to 18th January for evidence. Client has to bring the original rent receipts. I need to file the memo of appearance.
3. **Check the entry.** The next date is written out in full as *Monday, 18 January 2027*, with the assumed year marked. Each value shows the words it came from. Tap a field to fix it, or say the fix ("change the date to 19 January").
4. **Confirm and save.** The client's message appears in Tamil, Hindi or English. **Share on WhatsApp** opens WhatsApp with the text; LAWTION never sends it.
5. Tap the mic again and try the other jobs: *"What do I have tomorrow?"*, *"Ramesh paid 2,000 by UPI"*, or any line from the [table above](#one-mic-five-jobs).
6. Look around: the **case files**, each with its hearings and fees, the **tasks** list, and **Settings**, where you can switch AI off or delete all your data.

![Three app screens: Home with the next hearing, the card to check, and the Tamil message to the client](docs/images/app-screens.webp)

<sub>Home, the card to check, and the client's message in Tamil. Real screens, fictional data.</sub>

## The problem

After every hearing, a district-court lawyer who works alone does the same work twice:

1. They write the outcome, next date and tasks into a paper diary, usually standing in a crowded corridor.
2. They call or WhatsApp each client to repeat the same facts, often in Tamil or Hindi.

The 2 to 3 practising lawyers we spoke to told us the biggest problem is **no time to type**. Dates get missed, clients keep calling and fees go unpaid. That is why LAWTION starts with a mic.

## What's built

- **Voice in five languages:** live words on screen as you speak. If one speech engine fails, the next one hears the same audio. Typing is always one tap away.
- **Confirm cards:** every field carries a status and the words it came from. Fix a hearing update by tap or by voice. An unclear next date blocks saving, and if two cases could match, the card asks which.
- **Client message** in Tamil, Hindi or English, built only from confirmed details and shared by the lawyer's own tap.
- **Case files:** parties, contacts, allegations, hearings, tasks and fees. Any detail can be corrected later, and the old value is kept.
- **Money:** agree the fee once, and each hearing the lawyer appeared at adds it. Record payments, see who owes what, and draft a polite fee reminder. Amounts sit in an append-only ledger.
- **Ask your diary:** a day's cases, next dates, dues, tasks, or one detail of a case. Requests for legal advice are refused.
- **Offline:** words spoken or typed with no signal wait on the phone until the lawyer is back online and checks them. The last diary stays readable.
- **Installable app** for Android Chrome and iOS Safari.
- **7 pm fee reminder to the lawyer** by push notification. It's built, but needs VAPID keys, which the live app doesn't have yet.

## Architecture

![System architecture: the phone app talks to our FastAPI server over WebSocket and HTTPS. The server runs the speech relay, the understanding engine with four ML models, the message writer and the diary API. Outside services are ElevenLabs, Sarvam, Groq with Gemini as backup, and PostgreSQL](docs/images/architecture.webp)

### Workflow: from voice to saved case

![Workflow: speak, words appear live, pick one of five jobs, read the details, check the values. The lawyer checks the card and taps, and only then is it saved. Questions are answered from the diary and save nothing](docs/images/workflow.webp)

**Design rules**

- **The AI points, our code checks.** For dates, amounts, phone numbers and names, the language model returns only the words it found. Our code works out the value and marks it if those words weren't said.
- **Flagged, never guessed.** Every field is `ok`, `inferred`, `ambiguous` or `missing`.
- **The engine never writes.** Only the lawyer's confirm saves to the database.
- **Privacy first (DPDP Act 2023).** Audio is never stored, AI needs the workspace's consent, and the lawyer can delete everything.

The API, data model and decision log are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## The ML models

We trained four small text classifiers. All are multinomial logistic regression in plain Python, stored as JSON and run inside our own server: no GPU, no API call and no ML library at runtime.

| Model | What it decides | Training lines | Accuracy on lines kept out of training |
|---|---|---|---|
| **Intent** | New case, hearing update, payment, question or other | 24,910 | 98.6% |
| **Question type** | Which of 9 kinds of question, including requests for legal advice | 10,340 | 97.9% |
| **Hearing outcome** | Adjourned, heard, order reserved or disposed | 1,743 | 90.0% |
| **Task owner** | Lawyer, client, the other side, or not a task | 1,899 | 82.9% |

**How they work.** A sentence is split into words, word pairs, 3 to 4 letter chunks and who the sentence is about. Each piece has a learned weight for each answer; the weights are added up and turned into probabilities. Letter chunks help with Tanglish and Hinglish, where the same word is spelled many ways.

**Why not only keywords?** "Ramesh paid" is a payment, but "Did Ramesh pay?" is a question. The models also know when they are unsure, and then the app asks the language model or the lawyer.

**What they don't do.** They never read dates, amounts or phone numbers. Our rules do that, because those must be exact.

**Their limit.** The intent and question training lines are fictional and AI-written, and the counts include automatic noisy copies. They have not been tested on real courtroom speech yet.

## Accuracy and tests

Measured on 13 December 2026 with **our own rules and models only, no AI keys**. The lines are fictional and typed, so this measures understanding, not hearing.

| Check | Result |
|---|---|
| Picked the right job, five languages | 437 of 446 (98%) |
| Hearing updates: next date / outcome / task owner | 25 of 25 / 25 of 25 / 27 of 27 |
| Right card: new case / payment / question | 92 of 97 / 35 of 36 / 278 of 285 |
| Requests for legal advice refused | 32 of 32 |
| New-case, payment and question lines with nothing invented | 418 of 418 |

**Automated tests:** 1,276 server tests, 276 web unit tests and 8 end-to-end runs on Pixel 7 and iPhone 14 screen sizes with a fake mic, all passing in [CI](https://github.com/VishaalPillay/Lawtion/actions/workflows/ci.yml). CI also checks lint, types, migrations, the generated API client and the Docker build.

## Tech stack

| Layer | Choice |
|---|---|
| **App** | React 19 · Vite · TypeScript · Tailwind v4 · shadcn/ui · TanStack Router + Query · Zustand · Dexie · vite-plugin-pwa |
| **API** | Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · Alembic · uv |
| **Data** | PostgreSQL 17 |
| **Understanding** | Our own date, money and court-phrase rules · four logistic-regression models · RapidFuzz for case matching · a language model only when those are unsure |
| **Speech to text** | ElevenLabs Scribe v3 Live · Sarvam Saaras v4 · Groq Whisper as a last fallback · the browser's own with no key |
| **Language model** | GPT-OSS on Groq with a strict JSON schema · Gemini Flash-Lite as an optional backup |
| **Translation and read-aloud** | Sarvam · Groq · the browser's own voice with no key |
| **Contract** | FastAPI OpenAPI → generated TypeScript client (`openapi-typescript`) |
| **Ship** | One Docker image on `:3000` · docker compose · GitHub Actions · hosted on Render |

Why these choices: see the [decision log](docs/ARCHITECTURE.md#decision-log).

## AI services and keys

All keys are optional. Copy `.env.example` to `.env`, fill in the ones you have, and run `docker compose up` again. Every variable is explained in [`.env.example`](.env.example). **Never commit `.env`.**

| Key | What it adds | Without it |
|---|---|---|
| `LAWTION_ELEVENLABS_API_KEY` | Live speech to text | Sarvam, Groq, the browser's speech or typing |
| `LAWTION_SARVAM_API_KEY` | Live speech to text, translation, read-aloud | Checked templates for client messages, the browser's voice |
| `LAWTION_GROQ_API_KEY` | The language model, for when our rules and models are unsure | Rules and models decide, and unclear values are flagged |
| `LAWTION_GEMINI_API_KEY` | A backup language model | No backup |

A key alone isn't always enough: some services also need a provider or model name. For example, ElevenLabs speech and the Groq language model:

```bash
LAWTION_ELEVENLABS_API_KEY=your-key
LAWTION_STT_PROVIDER=elevenlabs
LAWTION_ELEVENLABS_STT_MODEL=scribe_v3_live

LAWTION_GROQ_API_KEY=your-key
LAWTION_LLM_PROVIDER=groq
LAWTION_LLM_MODEL=openai/gpt-oss-120b
```

AI is used only while the workspace's AI consent is on (Settings). Demo diaries start with it on, since their data is fictional.

## Development

Prerequisites: Docker, Node 24 (`.nvmrc`), pnpm 12 and uv.

**Working on the screens:** keep `docker compose up` running, then in a second terminal run `cd web && pnpm install && pnpm dev` and open http://localhost:5173. After pulling new server code, run `docker compose up -d --build` again.

| What | Command (from the repo root) |
|---|---|
| Database for local dev | `LAWTION_DB_PORT=5432 docker compose up -d db` (or put `LAWTION_DB_PORT=5432` in `.env`) |
| API with reload | `cd server && uv run alembic upgrade head && uv run uvicorn lawtion.main:app --reload --port 8000` |
| PWA dev server | `cd web && pnpm install && pnpm dev` (proxies `/api` and `/ws` to the app on :3000; set `LAWTION_API_URL=http://localhost:8000` for uvicorn) |
| Regenerate the API client | `cd web && pnpm gen:api` |
| Server checks (database up) | `cd server && uv run ruff check . && uv run pyright && uv run pytest` |
| Web checks | `cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build` |
| Hearing eval | `cd server && uv run lawtion-eval` |
| One-mic evals | `cd server && uv run lawtion-eval --set intent` (also `intake`, `payment`, `question`) |

Team conventions and product guardrails are in [CLAUDE.md](CLAUDE.md).

## Repository

```
web/                  React PWA (mobile-first)
  src/features/       capture, confirm, diary, today, cases, tasks, money, messages, briefing,
                      settings, onboarding
  src/lib/            api (generated client), audio (mic and speech), offline (outbox), pwa
  e2e/                Playwright tests on phone profiles with a fake mic
server/               FastAPI app
  src/lawtion/        understand (the one mic's engine), extraction, matching, corrections,
                      messaging, speech, providers, scheduler, briefing, api, domain, db, eval
  src/lawtion/extraction/models/   the four trained models, as JSON
  migrations/         Alembic migrations
  tests/
fixtures/
  eval/               fictional test lines with expected answers, and the models' training lines
  seed/demo.yaml      the fictional demo diary
docs/                 system design, decision log, images for this README and the Round 2 pitch deck
Dockerfile            one image: builds the PWA, then serves it and the API on port 3000
docker-compose.yml    the app and Postgres
.env.example          every optional setting, with comments
```

## What we don't know yet, and what's next

- **Real sign-in comes first.** Today every visitor gets a demo diary, so please don't enter real client data.
- **A loud court corridor.** We still need recordings from real lawyers, with their consent, to measure how well it hears.
- **Tamil and Hindi wording** needs a review by native-speaker lawyers.
- **Next:** a pilot with 20 lawyers, the evening check for hearings with no update, more reminders, and a UPI link in fee messages.

## What LAWTION will not do

It won't give legal advice, predict outcomes, draft pleadings, invent court orders, file anything with a court, or message a client without the lawyer's tap. **LAWTION is an administrative and communication assistant, not an AI lawyer.**

## Round 2 submission

The [demo video](https://youtu.be/iCu7irKQo9U) and [pitch deck (PDF)](docs/pitch-deck/lawtion-pitch-deck.pdf) below are from Round 2. They show an earlier version of the app.

<details>
<summary><b>Round 2 slides</b> (click to open)</summary>

![Slide 1: lawtion, your voice munshi](docs/pitch-deck/slide-01.webp)

![Slide 2, the problem: after every hearing, a lawyer does the same job twice](docs/pitch-deck/slide-02.webp)

![Slide 3, the solution: one spoken update does both jobs](docs/pitch-deck/slide-03.webp)

![Slide 4, the app: built for the corridor, one thumb, one mic](docs/pitch-deck/slide-04.webp)

![Slide 5, guardrails: an assistant, not an AI lawyer](docs/pitch-deck/slide-05.webp)

![Slide 6, who it's for: the lawyer who is their own small business](docs/pitch-deck/slide-06.webp)

![Slide 7, dependencies: what it runs on, and what happens if it stops](docs/pitch-deck/slide-07.webp)

![Slide 8, cost and pricing: cheap to run, free to start](docs/pitch-deck/slide-08.webp)

![Slide 9, launch plan: from one corridor in Chennai to every district court](docs/pitch-deck/slide-09.webp)

![Slide 10, proof: it works today, with or without AI keys](docs/pitch-deck/slide-10.webp)

![Slide 11, roadmap: next, for the finale](docs/pitch-deck/slide-11.webp)

![Slide 12, the team: Team Claude Coders](docs/pitch-deck/slide-12.webp)

![Slide 13: speak once, diary filed, client told](docs/pitch-deck/slide-13.webp)

</details>

---

<sub>Docs: [System design, decisions and roadmap](docs/ARCHITECTURE.md) · [Team conventions (CLAUDE.md)](CLAUDE.md). All demo data is fictional.</sub>
