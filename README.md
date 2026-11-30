<div align="center">

# LAWTION

**Your voice munshi.** A voice-first court diary for India's district-court lawyers.

Speak for ten seconds after a hearing. LAWTION files the case diary and drafts the client's
update in the client's own language.

[![CI](https://github.com/VishaalPillay/Lawtion/actions/workflows/ci.yml/badge.svg)](https://github.com/VishaalPillay/Lawtion/actions/workflows/ci.yml)

<sub>Scaler × Wispr · India Runs on Voice · Round 2 · Team Claude Coders · Theme: Livelihoods and small business</sub>

</div>

---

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
| *"Ramesh versus Suresh, rental dispute. Matter adjourned to 14th January. Opposite party has to file their reply. I need to collect the original rent receipts from my client."* | **Diary entry:** outcome *Adjourned* · next date *Thu, 14 Jan 2027 (year inferred, check)* · tasks: *opposite party: file reply*, *lawyer: collect receipts*, *client: bring original rent receipts*<br/>**Client message (Tamil):** what happened, the next date and what to bring, shared on WhatsApp with one tap |

Nothing is saved or sent until the lawyer confirms. Unclear values are **flagged, never guessed**.

## Architecture

```mermaid
flowchart TB
    subgraph PHONE["📱 Phone · PWA (Android + iOS)"]
        direction LR
        MIC["🎙️ Mic capture<br/><sub>16 kHz audio stream</sub>"] --> UI["Confirm card · Diary · Tasks<br/><sub>React app</sub>"]
        UI --> WA["💬 WhatsApp share<br/><sub>lawyer taps · never auto-sent</sub>"]
        OUT[("Offline outbox<br/><sub>syncs when online</sub>")]
    end

    subgraph SERVER["⚙️ FastAPI · port 3000"]
        direction LR
        STT["Speech relay"] --> EXT["Extraction<br/><sub>rules + LLM + grounding check</sub>"]
        EXT --> MATCH["Case matching"]
        MSG["Client messages<br/><sub>templates + translation</sub>"]
    end

    subgraph AI["☁️ Optional AI (works without keys)"]
        direction LR
        SARVAM["Sarvam<br/><sub>speech · translation · Tamil voice</sub>"]
        LLM["OpenAI / Gemini<br/><sub>extraction · speech</sub>"]
    end

    DB[("🐘 Postgres<br/><sub>cases · hearings · tasks · messages</sub>")]

    PHONE <==>|"audio · drafts · confirmed entries (JSON)"| SERVER
    SERVER ==>|"save only after confirm"| DB
    SERVER -.->|"only if a key is set"| AI
```

<details>
<summary><b>One hearing update, step by step</b></summary>

```mermaid
sequenceDiagram
    autonumber
    actor L as Lawyer
    participant P as PWA
    participant S as FastAPI
    participant AI as Sarvam / LLM (optional)
    participant DB as Postgres

    L->>P: Tap mic, speak ~10 s
    P->>S: Stream audio (WS /ws/stt)
    S-->>AI: Speech-to-text (if key set)
    S-->>P: Live transcript
    P->>S: POST /api/drafts/extract
    Note over S: Rules always run.<br/>LLM merged if configured.<br/>Values not in the transcript → flagged.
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
- **Works with zero API keys.** A rule-based extractor and checked message templates power the core flow. AI keys only improve accuracy.
- **Never invent.** Every field carries a status (`ok`, `inferred`, `ambiguous` or `missing`) and the transcript span it came from.
- **Nothing is saved before confirmation, and nothing is sent automatically.**
- **Privacy first (DPDP Act 2023):** no audio is stored, there's consent before any AI call, and the lawyer can delete their whole workspace in one tap.

## Tech stack

| Layer | Choice |
|---|---|
| **App** | React 19 · Vite · TypeScript · Tailwind v4 · shadcn/ui · TanStack Router + Query · Zustand · Dexie · vite-plugin-pwa |
| **API** | Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · Alembic · uv |
| **Data** | Postgres 17 with `pg_trgm` for fuzzy case matching |
| **Voice & language** | Sarvam (speech-to-text, translation, Tamil TTS) · OpenAI / Gemini as alternates · Web Speech API as the no-key fallback |
| **Contract** | FastAPI OpenAPI → generated TypeScript client (`openapi-typescript`) |
| **Ship** | One Docker image on `:3000` · docker compose · GitHub Actions · Vercel + Neon |

Why these choices: see the [decision log](docs/ARCHITECTURE.md#decision-log).

## Quick start

```bash
docker compose up --build
```

Open **http://localhost:3000**. No `.env` is needed. To enable AI features, copy `.env.example` to `.env` and add keys. If port 3000 is busy: `LAWTION_PORT=3100 docker compose up`.

For local development, see [CLAUDE.md → Commands](CLAUDE.md#commands).

## Repository

```
web/        React PWA (mobile-first)
server/     FastAPI API, extraction, matching, messaging, migrations, eval
fixtures/   eval set (spoken updates + expected fields) and fictional demo data
docs/       architecture, decision log, work plan
```

## Roadmap

| Stage | Scope |
|---|---|
| **P0 (the demo)** | Voice hearing update → extracted fields → confirm card → case diary → client message (Tamil, Hindi, English) |
| **P1** | Voice corrections ("change the date to 15 January") · choosing between similar cases |
| **P2** | Spoken daily briefing: "What do I have tomorrow?" |
| **Round 3** | Client intake by voice · eCourts sync by CNR · shared chamber diary · client reminders · voice search |

## What LAWTION will not do

It won't give legal advice, predict outcomes, draft pleadings, invent court orders, file anything with a court, or message a client without the lawyer's approval. **LAWTION is an administrative and communication assistant, not an AI lawyer.**

---

<sub>Docs: [Architecture & product design](docs/ARCHITECTURE.md) · [Work plan](docs/WORKPLAN.md) · [Team conventions (CLAUDE.md)](CLAUDE.md). All demo data is fictional.</sub>
