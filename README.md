<div align="center">

# LAWTION

**Your voice munshi.** A voice-first court diary for India's district-court lawyers.

Speak for ten seconds after a hearing. LAWTION files the case diary and drafts the client's
update in the client's own language.

**[Demo video](https://youtu.be/iCu7irKQo9U)** · **[Live demo](https://lawtion.vercel.app)** · **[Pitch deck](docs/pitch-deck/lawtion-pitch-deck.pdf)** · [Run it locally](#run-it-locally) · [Try the flow](#try-the-flow-in-two-minutes) · [Architecture](docs/ARCHITECTURE.md)

<a href="https://youtu.be/iCu7irKQo9U"><img src="https://i.ytimg.com/vi/iCu7irKQo9U/hqdefault.jpg" width="480" alt="Watch the LAWTION demo video on YouTube"></a>

[![CI](https://github.com/VishaalPillay/Lawtion/actions/workflows/ci.yml/badge.svg)](https://github.com/VishaalPillay/Lawtion/actions/workflows/ci.yml)

<sub>Scaler × Wispr · India Runs on Voice · Round 2 · Team Claude Coders · Theme: Livelihoods and small business</sub>

</div>

---

## Run it locally

You need Docker with Compose v2.24 or newer (any recent Docker Desktop). No `.env` and no API keys.

```bash
git clone https://github.com/VishaalPillay/Lawtion.git
cd Lawtion
docker compose up --build
```

Open **http://localhost:3000**. The first build takes a few minutes. Postgres starts beside the app, and migrations and the demo data run on their own.

- **No keys needed.** The core flow runs on rules, checked templates and the browser's own speech recognition. **Settings** lists each AI service as `key not set` and names the fallback it uses.
- **It's a phone app.** On a laptop it opens in a phone-width column. Your browser's device toolbar (Chrome DevTools → phone) gives the truest view.
- **Port 3000 busy?** Run `LAWTION_PORT=3100 docker compose up` and open http://localhost:3100.
- **Start over:** `docker compose down -v` clears the database.

**Working on the screens (teammates):** keep the app above running, then in a second terminal:

```bash
cd web
pnpm install   # once, and after a pull that changes package.json
npm run dev    # http://localhost:5173, live reload; /api and /ws go to the app on :3000
```

Pull new server code? Run `docker compose up -d --build` again. API keys go in a root `.env` (copy `.env.example`); both commands read it.

### Hackathon requirements

| Requirement | How this repo meets it |
|---|---|
| Public GitHub project | This repository |
| `docker-compose.yml`, one command | `docker compose up --build` at the root starts the app and Postgres |
| App on a port in `docker-compose.yml` | The `app` service publishes **3000:3000** (`LAWTION_PORT` changes the host side only if you set it). Postgres takes no fixed host port, so it never clashes with one already on your machine |
| Main screen with no secret keys | Yes. Every AI feature falls back and shows `key not set`; nothing crashes |
| `.env.example`, starts without `.env` | [`.env.example`](.env.example) lists every optional variable with a comment. Compose loads `.env` only if it exists |
| Own code written during the hackathon | About 15,000 lines of app code and 5,800 lines of tests, all written in Round 2 (first commit 28 Nov 2026) |

## Try the flow in two minutes

All cases, clients and phone numbers in the demo are fictional. Every visitor gets their own demo diary.

1. **Skip intro** (or swipe up) to land on **Today**: today's cause list and the week's hearings as tickets.
2. Tap the orange **mic**. With no keys it uses the browser's own speech recognition where there is one (Chrome, Safari). Or tap **Type instead** and paste:
   > Ramesh versus Suresh, rental dispute. Matter adjourned to 14th January. Opposite party has to file their reply. I need to collect the original rent receipts from my client.
3. **Check the entry.** The next date is written out as *Thursday, 14 January 2027* with the assumed year flagged. You also see the outcome, the purpose, and tasks grouped by owner, each with the words it came from. Tap any field to fix it, or tap the small mic and say the fix ("change the date to 15 January").
4. **Confirm and save.** The client update appears in Tamil, Hindi or English with an English gloss. **Share on WhatsApp** opens WhatsApp with the text; LAWTION never sends anything itself.
5. Then look around:
   - **Cases**: search case numbers the way lawyers type them ("os 412")
   - **Tasks**: tick one off; **Overrule** undoes it
   - **Hear tomorrow's board** on Today: the next court day, read aloud
   - **Settings**: the AI consent switch and **Delete my data**

The [live demo](https://lawtion.vercel.app) runs the same image with Groq and Sarvam keys set, so speech goes through the server there. Open it on a phone: the mic needs HTTPS, which the live link has. The first visit can take a few seconds while the server wakes.

## Pitch deck

All 13 slides are below. To download the deck, use the PDF: [docs/pitch-deck/lawtion-pitch-deck.pdf](docs/pitch-deck/lawtion-pitch-deck.pdf).

<details open>
<summary><b>The slides</b> (click to fold)</summary>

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

## The problem

After every hearing, a district-court lawyer does the same work twice:

1. They write the outcome, next date and tasks into a paper diary, usually standing in a crowded corridor.
2. They call or WhatsApp each client to repeat the same facts, often in Tamil or Hindi.

When the first job slips, dates and tasks get missed. When the second slips, clients are left in the dark about their own case.

## The solution

**One spoken update does both jobs.**

```mermaid
flowchart LR
    A(["🎙️ Speak<br/><sub>~10 s, en-IN / Tamil</sub>"]) --> B["🧠 Understand<br/><sub>match case,<br/>extract fields</sub>"]
    B --> C{"✅ Confirm<br/><sub>review card,<br/>fix by voice</sub>"}
    C --> D[("📒 Save<br/><sub>case diary</sub>")]
    D --> E["💬 Share<br/><sub>client message in<br/>their language</sub>"]
    D -.-> F["🔊 Brief<br/><sub>'What do I have<br/>tomorrow?'</sub>"]
```

| Lawyer says | LAWTION produces |
|---|---|
| *"Ramesh versus Suresh, rental dispute. Matter adjourned to 14th January. Opposite party has to file their reply. I need to collect the original rent receipts from my client."* | **Diary entry:** outcome *Adjourned* · next date *Thursday, 14 January 2027 (year assumed, flagged)* · purpose *reply by opposite party* · tasks: *opposite party: file their reply*, *me: collect the original rent receipts*, *client: bring original rent receipts (flagged to check)*<br/>**Client message (Tamil):** what happened, the next date and what to bring, shared on WhatsApp with one tap |

Nothing is saved or sent until the lawyer confirms. Unclear values are **flagged, never guessed**.

## What's built

- **Speak or type an update.** The case is matched from the diary, and the fields are pulled out: outcome, next date, purpose, court directions, and tasks with an owner (me, client, opposite party). Each field carries a status and the words it came from.
- **Confirm card.** Fix any field by tap or by voice. An unclear next date blocks saving. If the update could be about more than one case, the card asks which.
- **Client update** in Tamil, Hindi or English with an English gloss, built only from confirmed fields. The lawyer shares it on WhatsApp with one tap, and the diary records that it was shared.
- **Diary:** Today (cause list and hearing tickets), Cases (search and history), and Tasks ("whose court is the ball in?").
- **Daily briefing:** the next court day's board, grouped by hall and read aloud.
- **Offline:** an update made with no signal waits on the phone until the lawyer checks it. The last diary stays readable offline.
- **Installable PWA** for Android Chrome and iOS Safari: install prompt, iPhone launch screens, update toast.
- **Privacy:** an AI consent switch, one-tap delete of the whole workspace, and no audio stored.

## Architecture

```mermaid
flowchart TB
    subgraph PHONE["📱 Phone · PWA (Android + iOS)"]
        direction LR
        MIC["🎙️ Mic capture<br/><sub>16 kHz audio stream</sub>"] --> UI["Confirm card · Diary · Tasks<br/><sub>React app</sub>"]
        UI --> WA["💬 WhatsApp share<br/><sub>lawyer taps · never auto-sent</sub>"]
        OUT[("Offline outbox<br/><sub>checked when online</sub>")]
    end

    subgraph SERVER["⚙️ FastAPI · port 3000"]
        direction LR
        STT["Speech relay"] --> EXT["Extraction<br/><sub>rules + classifiers + LLM when unsure<br/>+ grounding check</sub>"]
        EXT --> MATCH["Case matching"]
        MSG["Client messages<br/><sub>templates + translation</sub>"]
        BRIEF["Daily briefing"]
    end

    subgraph AI["☁️ Optional AI (works without keys)"]
        direction LR
        GROQ["Groq<br/><sub>Whisper speech · LLM · read-aloud</sub>"]
        SARVAM["Sarvam<br/><sub>translation · backup speech</sub>"]
        ALT["OpenAI / Gemini<br/><sub>alternates</sub>"]
    end

    DB[("🐘 Postgres<br/><sub>cases · hearings · tasks · messages</sub>")]

    PHONE <==>|"audio · drafts · confirmed entries (JSON)"| SERVER
    SERVER ==>|"save only after confirm"| DB
    SERVER -.->|"only with a key and AI consent"| AI
```

<details>
<summary><b>One hearing update, step by step</b></summary>

```mermaid
sequenceDiagram
    autonumber
    actor L as Lawyer
    participant P as PWA
    participant S as FastAPI
    participant AI as Groq / Sarvam (optional)
    participant DB as Postgres

    L->>P: Tap mic, speak ~10 s
    P->>S: Stream audio (WS /ws/stt)
    S-->>AI: Speech-to-text (if key set)
    S-->>P: Live transcript
    P->>S: POST /api/drafts/extract
    Note over S: Rules and two small classifiers always run.<br/>LLM only when they are unsure.<br/>Values not in the transcript → flagged.
    S-->>P: HearingDraft (fields + status + case match)
    L->>P: Review card, fix by tap or voice, Confirm
    P->>S: POST /api/hearings
    S->>DB: Save hearing + tasks (the only write)
    P->>S: POST /api/hearings/{id}/message
    S-->>P: Tamil / Hindi / English message + English gloss
    L->>P: Share on WhatsApp (one tap)
```

</details>

**Design rules:**
- **Works with zero API keys.** A rule-based extractor, two small trained classifiers and checked message templates power the core flow. AI keys only improve accuracy.
- **Never invent.** Every field carries a status (`ok`, `inferred`, `ambiguous` or `missing`) and the transcript span it came from. An AI value that isn't in the transcript is flagged.
- **Nothing is saved before confirmation, and nothing is sent automatically.**
- **Privacy first (DPDP Act 2023):** no audio is stored, there's consent before any AI call, and the lawyer can delete their whole workspace in one tap.

The full design, API and decision log are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Accuracy and tests

- **Extraction eval** ([`fixtures/eval`](fixtures/eval)): 25 hearing updates, rules only, no keys, run in CI on every change. Next date 25/25, outcome 25/25, task owner 27/27, task precision 27/27, purpose 15/15.
- **Classifier hold-out:** 260 hand-written updates the models never trained on. Outcome: 39% with rules alone, 85% with rules plus the classifier. Task owner: 89%, then 93%.
- **Spoken, not typed:** the team spoke every test update into the app on a phone.
- **Automated tests:** 357 server tests, 132 web unit tests, and 8 Playwright end-to-end runs on Pixel 7 and iPhone 14 screen sizes with a fake mic. CI also runs lint, type checks, a migration check, a check that the generated API client is current, and a Docker build.

## Tech stack

| Layer | Choice |
|---|---|
| **App** | React 19 · Vite · TypeScript · Tailwind v4 · shadcn/ui · TanStack Router + Query · Zustand · Dexie · vite-plugin-pwa |
| **API** | Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · Alembic · uv |
| **Data** | Postgres 17 with `pg_trgm` for fuzzy case matching |
| **Extraction** | Own date grammar and court-phrase rules · rapidfuzz · two small logistic-regression classifiers (plain Python, shipped as JSON) · an LLM only when those are unsure |
| **Voice & language** | Groq Whisper (speech-to-text, given the diary's party names) · Sarvam (translation, backup speech-to-text) · Groq Orpheus read-aloud · OpenAI / Gemini as alternates · the browser's own speech and voice with no key |
| **Contract** | FastAPI OpenAPI → generated TypeScript client (`openapi-typescript`) |
| **Ship** | One Docker image on `:3000` · docker compose · GitHub Actions · hosted on Vercel (container runtime) with Neon Postgres |

Why these choices: see the [decision log](docs/ARCHITECTURE.md#decision-log).

## Optional AI keys

Copy `.env.example` to `.env`, fill in any keys, and run `docker compose up` again. Every variable is explained in [`.env.example`](.env.example). For example, live server speech with one Groq key:

```bash
LAWTION_GROQ_API_KEY=your-key
LAWTION_STT_PROVIDER=groq
LAWTION_STT_MODEL=whisper-large-v3-turbo
```

AI is used only while the workspace's AI consent is on (Settings). Demo diaries start with it on, since their data is fictional.

## Development

| What | Command (from the repo root) |
|---|---|
| Database for local dev | `LAWTION_DB_PORT=5432 docker compose up -d db` (or put `LAWTION_DB_PORT=5432` in `.env`) |
| API with reload | `cd server && uv run alembic upgrade head && uv run uvicorn lawtion.main:app --reload --port 8000` |
| PWA dev server | `cd web && pnpm install && pnpm dev` → http://localhost:5173 (proxies `/api` and `/ws` to the docker compose app on :3000; set `LAWTION_API_URL=http://localhost:8000` for uvicorn) |
| Server checks | `cd server && uv run ruff check . && uv run pyright && uv run pytest` |
| Web checks | `cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build` |
| Extraction eval | `cd server && uv run lawtion-eval` |

Prerequisites: Docker, Node 24 (`.nvmrc`), pnpm 12, uv. The full list, team conventions and product guardrails are in [CLAUDE.md](CLAUDE.md).

## Repository

```
web/                  React PWA (mobile-first)
  src/features/       capture, confirm, diary, today, cases, tasks, messages, briefing, settings,
                      onboarding
  src/lib/            api (generated client), audio (mic and speech), offline (outbox), pwa
  e2e/                Playwright tests on phone profiles with a fake mic
server/               FastAPI app
  src/lawtion/        api, db, extraction, matching, corrections, messaging, speech, providers,
                      briefing, eval
  migrations/         Alembic migrations
  tests/
fixtures/
  eval/               hearing updates with expected fields, and the classifiers' train and test sets
  seed/demo.yaml      the fictional demo diary
docs/                 architecture and decision log, work plan
  pitch-deck/         the pitch deck as a PDF, and each slide as an image for this README
Dockerfile            one image: builds the PWA, then serves it and the API on port 3000
docker-compose.yml    the app and Postgres
.env.example          every optional setting, with comments
```

## Status and what's next

| Stage | Scope | Status |
|---|---|---|
| **P0** | Voice hearing update → extracted fields → confirm card → case diary → client message (Tamil, Hindi, English) | ✅ Built |
| **P1** | Voice corrections · choosing between similar cases · offline outbox | ✅ Built |
| **P2** | Daily briefing: "What do I have tomorrow?", read aloud | ✅ Built (English voice) |
| **Round 3** | Client intake by voice · eCourts sync by CNR · shared chamber diary · client reminders · voice search · Tamil read-aloud | Next |

Not done yet: a native speaker's review of the Tamil and Hindi messages, and stored audio for the eval set.

## What LAWTION will not do

It won't give legal advice, predict outcomes, draft pleadings, invent court orders, file anything with a court, or message a client without the lawyer's approval. **LAWTION is an administrative and communication assistant, not an AI lawyer.**

---

<sub>Docs: [System design, owners & roadmap](docs/ARCHITECTURE.md) · [Pitch deck (PDF)](docs/pitch-deck/lawtion-pitch-deck.pdf) · [Team conventions (CLAUDE.md)](CLAUDE.md). All demo data is fictional.</sub>
