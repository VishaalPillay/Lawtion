"""Developer tool: fictional training data for the one mic's intent and question-type models
(ARCHITECTURE §8.8, D19). Run once, offline; the app never calls this.

Usage (from server/):
    uv run lawtion-ml-intent-datagen generate intent   --model <ids> [--rounds 2]
    uv run lawtion-ml-intent-datagen generate question --model <ids> [--rounds 2]
    uv run lawtion-ml-intent-datagen judge intent      --model <ids>
    uv run lawtion-ml-intent-datagen judge question    --model <ids>

`--model` takes several comma-separated ids: rate limits are per model, and mixing models
makes the data more varied. Judge with models other than the ones that wrote the data.

Reads the key from LAWTION_GROQ_API_KEY (env or server/.env; never commit it). Writes
fixtures/eval/ml/train_intent.jsonl and train_question.jsonl, one `{"lang", "label", "text"}`
per line. `generate` adds to what's there; `judge` keeps only the lines a second model labels
the same way. Lines close to the hold-out sets (fixtures/eval/intent/, question/) are dropped
at training time (ml_intent_train.py), so the reported accuracy stays honest.
"""

import argparse
import asyncio
import json
import random
import re
from pathlib import Path

from lawtion.eval.ml_datagen import JUDGE_SCHEMA, ML_DIR, SCHEMA, _key  # pyright: ignore[reportPrivateUsage]
from lawtion.providers.base import ProviderError
from lawtion.providers.openai_compat import OpenAICompatLlm

LANGS: dict[str, str] = {
    "en": "Indian English, in English letters",
    "hi": (
        "Hindi written in Devanagari script, the way a speech-to-text engine writes a Hindi "
        "speaker: English legal words either in Devanagari (केस, डेट, क्लाइंट, फीस, एडजर्न) or "
        "left in English letters; digits for numbers or Hindi number words"
    ),
    "ta": (
        "Tamil written in Tamil script, the way a speech-to-text engine writes a Tamil speaker: "
        "English legal words either in Tamil script (கேஸ், டேட், கிளையன்ட், ஃபீஸ்) or left in "
        "English letters; digits for numbers or Tamil number words"
    ),
    "ta_en": (
        "Tanglish: Tamil written in English letters, mixed with English legal words "
        "(e.g. 'Murugan case naalaikku adjourn aayiduchu', 'client kitta document vaanganum')"
    ),
    "hi_en": (
        "Hinglish: Hindi written in English letters, mixed with English legal words "
        "(e.g. 'Anita ka case 20 tareekh ko adjourn ho gaya', 'client ko papers lane hain')"
    ),
}

STYLES = [
    "clear and complete, one or two sentences",
    "a rushed voice note in the court corridor: short, informal, little grammar",
    "raw speech-to-text output: filler words, no punctuation, a small mishearing or two",
    "with extra detail: party names, case number (OS 123/2025, CC 45/2024, HMOP 12/2026), "
    "hall or item number, court name",
    "very short: three to seven words",
    "long and rambling, the main point in the middle",
]

INTENT_DEFS: dict[str, str] = {
    "new_case": (
        "the lawyer is TAKING ON a new client or a new matter and describes it: client name, "
        "who it is against, kind of case (divorce, bail, cheque bounce, property, rent, "
        "maintenance, 498A, recovery, injunction, partition, custody ...), the client's phone "
        "or language, the fee agreed, an advance taken, the court, maybe a first date. Often "
        "but not always starts with 'new case' / 'new client' / 'vakalat'; sometimes just "
        "'Kumar wants to file for divorce, fee 20,000'"
    ),
    "hearing_update": (
        "the lawyer reports what happened at a hearing of an EXISTING case: adjourned / "
        "posted / stood over to a date, evidence or cross-examination done, arguments heard, "
        "order reserved, disposed, judge on leave, the court's directions, and duties for "
        "someone (client to bring a document, other side to file a counter). Duties can name "
        "money: 'client to bring 2,000 for the clerk', 'directed to pay 5,000 costs', "
        "'respondent to deposit maintenance arrears'. 'New date for X is ...' is an update"
    ),
    "payment": (
        "the lawyer records MONEY RECEIVED from a client (fee, advance, balance, appearance "
        "fee), with an amount: 'Murugan paid 2,000', 'got 5k from Selvi by GPay', 'received "
        "balance 10,000 cash from Kumar for the bail matter'. Says who paid and how much; "
        "maybe the method (cash, UPI, GPay, PhonePe, cheque, bank transfer) and the case"
    ),
    "question": (
        "the lawyer ASKS the diary something: what is listed tomorrow or on a day, when a "
        "case's next date is, what happened in a case, who owes money, how much was earned, "
        "what tasks are pending, which dates were missed, whether someone paid ('Did Murugan "
        "pay?'), and sometimes asks for legal advice ('will we win?'). In Tamil and Hindi the "
        "question word often comes at the END ('... eppo?', '... kab hai?', '... irukka?')"
    ),
    "other": (
        "NOT a diary entry and NOT a question to the diary: a bare name or fragment ('Selvi "
        "file', 'Murugan case'), a mic test, small talk, a command to the app ('cancel', 'go "
        "back', 'stop'), a personal note unrelated to cases ('buy milk on the way'), or noise. "
        "Must not describe a hearing, a payment received, a new client, or ask anything"
    ),
}

# Look-alikes that must keep their label (§8.8's hard negatives), written as extra jobs.
INTENT_HARD: dict[str, str] = {
    "hearing_update": (
        "hearing updates that MENTION MONEY or NEW things but are still updates: a duty to pay "
        "or bring money ('client to bring 2,000 for the clerk'), costs ordered, maintenance "
        "directed, 'new date for X', 'new vakalat filed by the other side', a fresh counsel "
        "appearing, a fee mentioned in passing. Each must say what happened at the hearing"
    ),
    "payment": (
        "payments received that also mention a case, a hearing or a date ('Selvi paid 3,000 "
        "today for tomorrow's hearing', 'Kumar gave balance fee after the adjournment') but are "
        "only recording the money received"
    ),
    "question": (
        "questions that LOOK like other intents: about payments ('Did Murugan pay?', 'How "
        "much has Selvi paid so far?'), about new cases ('How many new cases this month?'), "
        "about hearings ('Was Kumar's case adjourned?'); and requests for advice or "
        "predictions ('Should I file a counter?', 'Will the judge grant bail?')"
    ),
    "new_case": (
        "new matters that also mention money or a date: the fee agreed and an advance taken "
        "('new client Ravi, cheque bounce, fee 15,000, 5,000 advance paid'), a first hearing "
        "date, the court. The point is that the case is new to the lawyer"
    ),
    "other": (
        "fragments that contain a legal word or a name but say nothing complete: 'Murugan "
        "case', 'next date', 'the vakalat', 'Selvi file', 'hall 4', 'testing testing'"
    ),
}

QUESTION_DEFS: dict[str, str] = {
    "day_schedule": "what cases or hearings are listed on a day (today, tomorrow, Monday, a date)",
    "next_date": "when a particular case's or client's next hearing date is",
    "case_status": "what happened in / the status of a particular case",
    "money_owed": "who owes the lawyer money, or how much a client still owes / has paid",
    "earnings": "how much the lawyer earned or received in a period (this month, this year)",
    "tasks_due": "what the lawyer (or the client) still has to do, pending tasks or work",
    "lapsed_cases": "cases whose date passed with nothing recorded, missed dates",
    "unknown": (
        "a question to the app that is none of the others and not legal advice: the weather, "
        "the app's features, general knowledge, a court's address, the time"
    ),
    "advice": (
        "asking for legal advice, strategy or a prediction: what to argue, whether to file "
        "something, chances of winning, will bail be granted, which section applies, what "
        "the judge will do"
    ),
}

QUESTION_HARD: dict[str, str] = {
    "advice": (
        "advice requests that sound like diary questions ('What should I do in Murugan's case "
        "tomorrow?', 'Is it worth appealing Selvi's order?', 'Which section should I file "
        "under?', 'Will they settle?')"
    ),
    "money_owed": "'Did Murugan pay?', 'Has Selvi cleared her fees?', 'How much is pending?'",
    "case_status": "'Was Kumar's case adjourned?', 'Did the order come in Selvi's case?'",
    "tasks_due": "'What does my client need to bring?', 'Anything pending for tomorrow?'",
}

SYSTEM = (
    "You write realistic, varied training sentences for a voice diary used by Indian "
    "district-court advocates (criminal, civil, family practice; Tamil Nadu and North India). "
    "All names, numbers and facts must be fictional: invent varied Tamil, Hindi and other "
    "Indian names, never real people or real case numbers. Vary length, vocabulary and "
    "structure; no two sentences may share the same opening words. Each item is ONE thing "
    'the lawyer says into the mic. Return JSON {"items": [...]}.'
)


def _path(kind: str) -> Path:
    return ML_DIR / f"train_{kind}.jsonl"


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    rows: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            rows.append(json.loads(line))
    return rows


def write_rows(path: Path, rows: list[dict[str, str]], header: str) -> None:
    rows = sorted(rows, key=lambda r: (r["label"], r["lang"], r["text"].lower()))
    body = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    path.write_text(header + body, encoding="utf-8")


def _clean(s: str) -> str:
    return " ".join(s.split()).strip(" -•*\"'")


def _llms(models: list[str], temperature: float) -> list[OpenAICompatLlm]:
    key = _key()
    return [
        OpenAICompatLlm(
            name="groq",
            api_key=key,
            model=m,
            timeout=180,
            temperature=temperature,
            max_retry_wait=60,
            extra={"reasoning_effort": "low"} if "gpt-oss" in m else {},
        )
        for m in models
    ]


def _prompt(kind: str, label: str, definition: str, lang: str, style: str, n: int) -> str:
    defs = INTENT_DEFS if kind == "intent" else QUESTION_DEFS
    others = "\n".join(f"- {k}: {v}" for k, v in defs.items() if k != label)
    what = "things a lawyer says into the mic" if kind == "intent" else "questions a lawyer asks"
    return (
        f"Write {n} different {what}, all of kind '{label}': {definition}.\n"
        f"Language: {LANGS[lang]}.\nStyle: {style}.\n"
        f"Each must clearly be '{label}' and must NOT fit any of these:\n{others}\n"
        "Do not always use the obvious keyword."
    )


async def generate(kind: str, models: list[str], per_call: int, rounds: int) -> None:
    defs = INTENT_DEFS if kind == "intent" else QUESTION_DEFS
    hard = INTENT_HARD if kind == "intent" else QUESTION_HARD
    llms = _llms(models, temperature=1.0)
    sems = [asyncio.Semaphore(2) for _ in llms]
    done = [0]
    specs = [
        (label, definition, lang, style)
        for _ in range(rounds)
        for label, definition in [*defs.items(), *hard.items()]
        for lang in LANGS
        for style in STYLES
    ]
    random.Random(11).shuffle(specs)  # noqa: S311  spread labels over models and time

    async def job(
        i: int, label: str, definition: str, lang: str, style: str
    ) -> list[dict[str, str]]:
        llm = llms[i % len(llms)]
        prompt = _prompt(kind, label, definition, lang, style, per_call)
        items: list[str] = []
        async with sems[i % len(llms)]:
            for attempt in range(6):
                try:
                    raw = await llm.complete_json(system=SYSTEM, user=prompt, schema=SCHEMA)
                    items = [
                        _clean(x) for x in json.loads(raw).get("items", []) if isinstance(x, str)
                    ]
                    break
                except (ProviderError, ValueError, AttributeError):
                    await asyncio.sleep(20 * (attempt + 1))  # tokens-per-minute limit
        done[0] += 1
        if done[0] % 20 == 0:
            print(f"  {kind}: {done[0]}/{len(specs)} calls", flush=True)
        return [{"lang": lang, "label": label, "text": t} for t in items if len(t) >= 2]

    batches = await asyncio.gather(*(job(i, *s) for i, s in enumerate(specs)))
    new = [r for b in batches for r in b]
    path = _path(kind)
    rows = _dedupe(read_rows(path) + new)
    header = (
        f"# GENERATED training data ({kind}) by lawtion-ml-intent-datagen, fictional.\n"
        "# Not yet judged: run `judge` next. One JSON object per line.\n"
    )
    write_rows(path, rows, header)
    print(f"{path.name}: {len(rows)} lines ({len(new)} new)")


def _dedupe(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for r in rows:
        key = (r["lang"], re.sub(r"\W+", " ", r["text"].lower()).strip())
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


async def judge(kind: str, models: list[str], batch: int) -> None:
    """A second model labels every line blind; only lines it labels the same are kept."""
    defs = INTENT_DEFS if kind == "intent" else QUESTION_DEFS
    path = _path(kind)
    rows = read_rows(path)
    llms = _llms(models, temperature=0.0)
    sems = [asyncio.Semaphore(2) for _ in llms]
    rules = "\n".join(f"- {k}: {v}" for k, v in defs.items())
    unit = "thing a lawyer says into the mic" if kind == "intent" else "question a lawyer asks"
    system = (
        "You label data for a voice diary used by Indian district-court advocates. The lines "
        "may be English, Hindi, Tamil, Tanglish or Hinglish. Give each "
        f"{unit} exactly one label from this list:\n{rules}\n"
        'Return JSON {"labels": [{"n": <line number>, "label": <label>}, ...]}, one per line.'
    )
    chunks = [rows[i : i + batch] for i in range(0, len(rows), batch)]
    done = [0]

    async def judge_chunk(i: int, chunk: list[dict[str, str]]) -> list[str | None]:
        user = "\n".join(f"{n}. {r['text']}" for n, r in enumerate(chunk, start=1))
        out: list[str | None] = [None] * len(chunk)
        async with sems[i % len(llms)]:
            for attempt in range(5):
                try:
                    raw = await llms[i % len(llms)].complete_json(
                        system=system, user=user, schema=JUDGE_SCHEMA
                    )
                    for item in json.loads(raw).get("labels", []):
                        n = int(item.get("n", 0))
                        if 1 <= n <= len(chunk):
                            out[n - 1] = str(item.get("label", "")).strip()
                    break
                except (ProviderError, ValueError, TypeError, AttributeError):
                    await asyncio.sleep(20 * (attempt + 1))
        done[0] += 1
        if done[0] % 20 == 0:
            print(f"  judged {done[0]}/{len(chunks)}", flush=True)
        return out

    verdicts = await asyncio.gather(*(judge_chunk(i, c) for i, c in enumerate(chunks)))
    kept = [
        r
        for chunk, labels in zip(chunks, verdicts, strict=True)
        for r, v in zip(chunk, labels, strict=True)
        if v == r["label"]
    ]
    unjudged = sum(1 for labels in verdicts for v in labels if v is None)
    header = (
        f"# GENERATED training data ({kind}) by lawtion-ml-intent-datagen, fictional; then\n"
        f"# labelled blind by a judge model ({', '.join(models)}): only lines both agree on.\n"
    )
    write_rows(path, kept, header)
    print(f"{path.name}: kept {len(kept)}/{len(rows)} (unjudged {unjudged})")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("step", choices=["generate", "judge"])
    p.add_argument("kind", choices=["intent", "question"])
    p.add_argument("--model", required=True, help="model ids, comma-separated")
    p.add_argument("--per-call", type=int, default=20)
    p.add_argument("--rounds", type=int, default=1)
    p.add_argument("--batch", type=int, default=20, help="lines per judge call")
    a = p.parse_args()
    models = [m.strip() for m in a.model.split(",")]
    if a.step == "generate":
        asyncio.run(generate(a.kind, models, a.per_call, a.rounds))
    else:
        asyncio.run(judge(a.kind, models, a.batch))


if __name__ == "__main__":
    main()
