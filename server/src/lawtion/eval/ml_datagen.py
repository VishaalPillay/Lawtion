"""Developer tool: generate fictional labelled training data with an LLM (run once, offline).

Usage:
    uv run lawtion-ml-datagen --model <model-id> [--per-call 25] [--rounds 2]

Reads the key from LAWTION_GROQ_API_KEY (env or server/.env; never commit it). Writes
fixtures/eval/ml/train_outcome.txt and train_tasks.txt. The app never calls this: it only
ships the small model trained on the output. Anything close to the hand-written hold-out
sets (test_*.txt) is dropped, so the reported accuracy stays honest.
"""

import argparse
import asyncio
import json
import os
import re
from pathlib import Path

from rapidfuzz import fuzz

from lawtion.extraction.classifier import read_labelled
from lawtion.providers.base import ProviderError
from lawtion.providers.openai_compat import OpenAICompatLlm

ML_DIR = Path(__file__).resolve().parents[4] / "fixtures" / "eval" / "ml"
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

STYLES = [
    "clear, polite Indian English, one or two sentences",
    "a rushed voice note in the court corridor: short, informal, little grammar",
    "Tanglish: Tamil words written in English letters mixed with English legal words",
    "Hinglish: Hindi words written in English letters mixed with English legal words",
    "raw speech-to-text output: filler words (uh, um, so), no punctuation, small mishearings",
    "with extra context the lawyer mentions: party names, case number, hall or item number",
    "terse court shorthand a senior advocate might use (e.g. 'call on', 'P.H.', 'R.O.')",
    "Tamil script (தமிழ்), as a Tamil-speaking lawyer would say it",
]

OUTCOME_DEFS = {
    "adjourned": "the case was NOT decided and NOT argued to completion today; it was given a "
    "next date (posted, adjourned, stood over, call on, judge on leave, not reached, time sought)",
    "heard": "arguments or evidence actually happened today (part heard, witness examined, "
    "cross examination done, arguments heard) and will continue; no final order yet",
    "order_reserved": "all arguments are over and the court will give its order/judgment later "
    "(reserved for orders, judgment reserved, orders on <date>, posted for pronouncement)",
    "disposed": "the case ended today (dismissed, allowed, decreed, settled, withdrawn, "
    "acquitted, convicted, closed, disposed of with directions)",
}

TASK_DEFS = {
    "lawyer": "a job the advocate speaking must do (I need to, I have to, I'll, we must, or an "
    "imperative note to self like 'file memo')",
    "client": "a job the advocate's own client must do (client should bring, my client must "
    "come, petitioner has to sign)",
    "opposite_party": "a job the other side must do (respondent must file, opposite party has "
    "to pay, defendant should produce, accused must appear)",
    "none": "NOT a task: case names, what happened in court, who was present, past events, "
    "statements about the judge, negated duties ('client need not come'), dates",
}

SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {"type": "string"}}},
    "required": ["items"],
    "additionalProperties": False,
}

SYSTEM = (
    "You write realistic, varied training sentences for a voice diary used by Indian "
    "district-court advocates. All names, numbers and facts must be fictional. Never use "
    "real people or real case numbers. Vary length, vocabulary and structure; no two "
    'sentences may share the same opening words. Return JSON {"items": [...]}.'
)


def _key() -> str:
    key = os.environ.get("LAWTION_GROQ_API_KEY")
    if not key and ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith("LAWTION_GROQ_API_KEY="):
                key = line.split("=", 1)[1].strip()
    if not key:
        raise SystemExit("Set LAWTION_GROQ_API_KEY (env or server/.env)")
    return key


def _clean(s: str) -> str:
    return " ".join(s.replace("|", "/").split()).strip(" -•*\"'")


async def _ask(llm: OpenAICompatLlm, prompt: str) -> list[str]:
    for attempt in range(6):
        try:
            raw = await llm.complete_json(system=SYSTEM, user=prompt, schema=SCHEMA)
            items = json.loads(raw).get("items", [])
            return [_clean(x) for x in items if isinstance(x, str) and _clean(x)]
        except (ProviderError, ValueError):
            await asyncio.sleep(15 * (attempt + 1))  # tokens-per-minute limit: wait it out
    print(f"  gave up on one batch ({llm.model})")
    return []


def _outcome_prompt(label: str, style: str, n: int) -> str:
    others = "; ".join(f"{k} = {v}" for k, v in OUTCOME_DEFS.items() if k != label)
    return (
        f"Write {n} different spoken updates a lawyer says right after a hearing, where the "
        f"outcome today is '{label}': {OUTCOME_DEFS[label]}.\nStyle: {style}.\n"
        f"Make it unambiguous for '{label}' but do not always use the obvious keyword. "
        f"It must NOT fit these other outcomes: {others}."
    )


def _task_prompt(label: str, style: str, n: int) -> str:
    return (
        f"Write {n} different single clauses (one duty or statement each, under 20 words) a "
        f"lawyer might say in a hearing update, labelled '{label}': {TASK_DEFS[label]}.\n"
        f"Style: {style}. Use many different verbs and documents."
    )


def _dedupe(rows: list[tuple[str, str]], holdout: list[tuple[str, str]]) -> list[tuple[str, str]]:
    seen: set[str] = set()
    held = [re.sub(r"\W+", " ", t.lower()) for t, _ in holdout]
    out: list[tuple[str, str]] = []
    for text, label in rows:
        norm = re.sub(r"\W+", " ", text.lower()).strip()
        if len(norm) < 6 or norm in seen:
            continue
        if any(fuzz.ratio(norm, h) >= 90 for h in held):
            continue  # too close to a hold-out sentence: keep the test honest
        seen.add(norm)
        out.append((text, label))
    return out


HARD_TASKS = {
    "none": "statements that MENTION the advocate, the client or the other side but give NO "
    "duty to anyone: what happened in court, who was present or absent, past events, facts "
    "about the case, negated duties ('need not come', 'no need to file'). Many should start "
    "with 'My client', 'The respondent', 'The other side', 'I', 'We' or 'Opposite counsel'",
    "lawyer": "duties the ADVOCATE speaking must do that mention the client or the other side "
    "only as the object (serve notice on the respondent, call the client, collect papers from "
    "the client, file a memo against the defendant). Subject is I / we, or an imperative",
    "client": "duties the advocate's OWN CLIENT must do (my client, the petitioner, plaintiff, "
    "complainant, he, she) that also mention the other side, the court or the advocate",
    "opposite_party": "duties of the OTHER SIDE (respondent, defendant, accused, opposite party, "
    "they, the husband or landlord when they are the other side) that also mention our client "
    "or us (serve copies on us, pay our client, hand over to the petitioner)",
}


async def _generate_hard(models: list[str], per_call: int, rounds: int) -> None:
    """Targeted examples for the owner model's confusions (party mentioned != party acting,
    and statements that aren't tasks). Written to train_tasks_hard.txt; judge them next."""
    key = _key()
    llms = [
        OpenAICompatLlm(
            name="groq",
            api_key=key,
            model=m,
            timeout=120,
            temperature=1.0,
            extra={"reasoning_effort": "low"} if "gpt-oss" in m else {},
        )
        for m in models
    ]
    sems = [asyncio.Semaphore(1) for _ in llms]

    async def job(i: int, label: str, style: str) -> list[tuple[str, str]]:
        prompt = (
            f"Write {per_call} different single clauses (under 20 words each) a lawyer might say "
            f"in a hearing update, labelled '{label}': {HARD_TASKS[label]}.\nStyle: {style}. "
            "Vary verbs, documents and sentence shapes."
        )
        async with sems[i % len(llms)]:
            return [(t, label) for t in await _ask(llms[i % len(llms)], prompt)]

    specs = [(lab, sty) for _ in range(rounds) for lab in HARD_TASKS for sty in STYLES]
    batches = await asyncio.gather(*(job(i, lab, sty) for i, (lab, sty) in enumerate(specs)))
    rows = [r for b in batches for r in b]
    path = ML_DIR / "train_tasks_hard.txt"
    existing = read_labelled(path) if path.is_file() else []
    rows = _dedupe(existing + rows, read_labelled(ML_DIR / "test_tasks.txt"))
    rows.sort(key=lambda r: (r[1], r[0].lower()))
    header = (
        f"# GENERATED hard examples (tasks) by lawtion-ml-datagen ({', '.join(models)}).\n"
        "# Fictional. Format: label | text. Hold-out sets (test_*.txt) are hand-written.\n"
    )
    path.write_text(header + "".join(f"{y} | {t}\n" for t, y in rows), encoding="utf-8")
    counts = {lab: sum(1 for _, x in rows if x == lab) for lab in HARD_TASKS}
    print(f"{path.name}: {len(rows)} examples {counts}")


async def _generate(models: list[str], per_call: int, rounds: int) -> None:
    """Round-robins jobs over several models: rate limits are per model, and mixing
    models makes the training data more varied. Adds to any existing train_*.txt."""
    key = _key()
    llms = [
        OpenAICompatLlm(
            name="groq",
            api_key=key,
            model=m,
            timeout=120,
            temperature=1.0,
            extra={"reasoning_effort": "low"} if "gpt-oss" in m else {},
        )
        for m in models
    ]
    sems = [asyncio.Semaphore(1) for _ in llms]  # one call at a time per model

    async def job(i: int, kind: str, label: str, style: str) -> list[tuple[str, str]]:
        prompt = (_outcome_prompt if kind == "outcome" else _task_prompt)(label, style, per_call)
        async with sems[i % len(llms)]:
            return [(t, label) for t in await _ask(llms[i % len(llms)], prompt)]

    for kind, defs, fname, test in (
        ("outcome", OUTCOME_DEFS, "train_outcome.txt", "test_outcome.txt"),
        ("tasks", TASK_DEFS, "train_tasks.txt", "test_tasks.txt"),
    ):
        specs = [(lab, sty) for _ in range(rounds) for lab in defs for sty in STYLES]
        jobs = [job(i, kind, lab, sty) for i, (lab, sty) in enumerate(specs)]
        rows = [r for batch in await asyncio.gather(*jobs) for r in batch]
        existing = read_labelled(ML_DIR / fname) if (ML_DIR / fname).is_file() else []
        rows = _dedupe(existing + rows, read_labelled(ML_DIR / test))
        rows.sort(key=lambda r: (r[1], r[0].lower()))
        header = (
            f"# GENERATED training data ({kind}) by lawtion-ml-datagen ({', '.join(models)}).\n"
            "# Fictional. Format: label | text. Hold-out sets (test_*.txt) are hand-written.\n"
        )
        (ML_DIR / fname).write_text(
            header + "".join(f"{lab} | {txt}\n" for txt, lab in rows), encoding="utf-8"
        )
        counts = {lab: sum(1 for _, x in rows if x == lab) for lab in defs}
        print(f"{fname}: {len(rows)} examples {counts}")


JUDGE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "labels": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"n": {"type": "integer"}, "label": {"type": "string"}},
                "required": ["n", "label"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["labels"],
    "additionalProperties": False,
}


async def _judge(models: list[str], kind: str, batch: int) -> None:
    """Second opinion on every generated example; keep only those the judge agrees with.
    Generated labels are noisy ("Arrange the translation" labelled 'none'); this cleans them."""
    defs = OUTCOME_DEFS if kind == "outcome" else TASK_DEFS
    path = (
        ML_DIR
        / {
            "outcome": "train_outcome.txt",
            "tasks": "train_tasks.txt",
            "tasks_hard": "train_tasks_hard.txt",
        }[kind]
    )
    rows = read_labelled(path)
    key = _key()
    llms = [
        OpenAICompatLlm(
            name="groq",
            api_key=key,
            model=m,
            timeout=120,
            extra={"reasoning_effort": "low"} if "gpt-oss" in m else {},
        )
        for m in models
    ]
    sems = [asyncio.Semaphore(1) for _ in llms]
    done = [0]
    rules = "\n".join(f"- {k}: {v}" for k, v in defs.items())
    unit = "spoken update" if kind == "outcome" else "clause"
    system = (
        "You label training data for a court-diary assistant used by Indian advocates. "
        f"Give each {unit} exactly one label from this list:\n{rules}\n"
        "For clauses: the speaker is the advocate; 'my side' / 'we' / imperatives addressed to "
        "oneself are the lawyer; the accused / respondent / other side are opposite_party. "
        'Return JSON {"labels": [{"n": <line number>, "label": <label>}, ...]}, one per line.'
    )

    async def judge_batch(i: int, chunk: list[tuple[str, str]]) -> list[str | None]:
        user = "\n".join(f"{n}. {t}" for n, (t, _) in enumerate(chunk, start=1))
        out: list[str | None] = [None] * len(chunk)
        async with sems[i % len(llms)]:
            for attempt in range(4):
                try:
                    raw = await llms[i % len(llms)].complete_json(
                        system=system, user=user, schema=JUDGE_SCHEMA
                    )
                    for item in json.loads(raw).get("labels", []):
                        n = int(item.get("n", 0))
                        if 1 <= n <= len(chunk):
                            out[n - 1] = str(item.get("label", "")).strip()
                    break  # partial answers are fine: unlabelled lines just aren't kept
                except (ProviderError, ValueError, TypeError, AttributeError):
                    await asyncio.sleep(10 * (attempt + 1))
        done[0] += 1
        if done[0] % 10 == 0 or done[0] == len(chunks):
            print(f"  judged {done[0]}/{len(chunks)} batches", flush=True)
        return out

    chunks = [rows[i : i + batch] for i in range(0, len(rows), batch)]
    verdicts = await asyncio.gather(*(judge_batch(i, c) for i, c in enumerate(chunks)))
    kept = [
        (t, y)
        for chunk, labels in zip(chunks, verdicts, strict=True)
        for (t, y), v in zip(chunk, labels, strict=True)
        if v == y
    ]
    unjudged = sum(1 for labels in verdicts for v in labels if v is None)
    header = (
        f"# GENERATED training data ({kind}), then checked by a judge model "
        f"({', '.join(models)}); only examples both agree on are kept.\n"
        "# Fictional. Format: label | text. Hold-out sets (test_*.txt) are hand-written.\n"
    )
    kept.sort(key=lambda r: (r[1], r[0].lower()))
    path.write_text(header + "".join(f"{y} | {t}\n" for t, y in kept), encoding="utf-8")
    counts = {lab: sum(1 for _, x in kept if x == lab) for lab in defs}
    print(f"{path.name}: kept {len(kept)}/{len(rows)} (unjudged {unjudged}) {counts}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--model", required=True, help="model id(s), comma-separated (e.g. from Groq's /models)"
    )
    p.add_argument("--per-call", type=int, default=25)
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument(
        "--judge",
        choices=["outcome", "tasks", "tasks_hard"],
        help="re-check existing data instead of generating",
    )
    p.add_argument("--hard", action="store_true", help="generate targeted task examples")
    p.add_argument("--batch", type=int, default=10, help="examples per judge call")
    a = p.parse_args()
    models = [m.strip() for m in a.model.split(",")]
    if a.judge:
        asyncio.run(_judge(models, a.judge, a.batch))
    elif a.hard:
        asyncio.run(_generate_hard(models, a.per_call, a.rounds))
    else:
        asyncio.run(_generate(models, a.per_call, a.rounds))
