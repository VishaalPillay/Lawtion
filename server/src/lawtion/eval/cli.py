"""Accuracy reports over fixtures/eval/.

Usage: uv run lawtion-eval [--set hearing|intent|intake|payment|question] [--fixtures PATH]
                           [--ai | --ai-always] [--min PCT]

`--set hearing` (the default, what CI runs) scores the pipeline behind
POST /api/drafts/extract on fixtures/eval/*.yaml (PDF section 13 metrics). The other sets
score the one mic's engine on fixtures/eval/<set>/*.jsonl and have no gates yet. Every report
is also split by input language.

Without a flag: rules and trained classifiers only, no keys. `--ai` runs a second time with
the configured LLM, used the way the app uses it, and shows both. `--ai-always` (hearing only)
calls it on every update, to benchmark providers side by side. `--min` (hearing only) fails
the run below that accuracy.
"""

import argparse
import asyncio
import logging
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import structlog
import yaml

from lawtion.config import get_settings
from lawtion.domain.schemas import ExtractRequest, HearingDraft, InputLanguage, Language
from lawtion.eval import understanding
from lawtion.eval.lines import SetName, load
from lawtion.extraction.pipeline import LlmPolicy, extract
from lawtion.providers.base import LlmProvider
from lawtion.providers.factory import get_live_llm, get_llm
from lawtion.understand.route import Thresholds

DEFAULT_FIXTURES = Path(__file__).resolve().parents[4] / "fixtures" / "eval"
HEARING = "hearing"
NO_LLM = "--ai: no LLM configured (needs provider key + LAWTION_LLM_MODEL)"


@dataclass
class Score:
    correct: int = 0
    total: int = 0

    def add(self, ok: bool) -> None:
        self.total += 1
        self.correct += int(ok)

    @property
    def pct(self) -> float:
        return 100 * self.correct / self.total if self.total else 0.0

    def __str__(self) -> str:
        return f"{self.correct}/{self.total} ({self.pct:.0f}%)"


@dataclass
class Report:
    next_date: Score = field(default_factory=Score)
    outcome: Score = field(default_factory=Score)
    task_owner: Score = field(default_factory=Score)  # recall: expected tasks found
    task_precision: Score = field(default_factory=Score)  # extracted tasks that were expected
    date_status: Score = field(default_factory=Score)  # ok / inferred / missing right
    purpose: Score = field(default_factory=Score)
    by_language: dict[InputLanguage, Score] = field(default_factory=dict)  # headline, pooled
    failures: list[str] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)

    @property
    def headline(self) -> list[Score]:
        return [self.next_date, self.outcome, self.task_owner]

    @property
    def p95_ms(self) -> float:
        lat = sorted(self.latencies_ms)
        return lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else 0.0


def _norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).replace(" the ", " ").strip()


_PARTY = re.compile(r"\b(?:respondents?|defendants?|opposite party|other side|accused)\b")
_FILLER = {"the", "a", "an", "of", "for", "by", "to", "on", "and", "affidavit"}


def _same_purpose(want: str, got: str) -> bool:
    """Same meaning, not same wording: every content word expected must be in what we got.
    "Counter by respondent" == "Counter affidavit by opposite party"."""

    def words(s: str) -> set[str]:
        return set(_PARTY.sub("opposite_party", s).split()) - _FILLER

    return words(want) <= words(got) or words(got) <= words(want)


def _score(draft: HearingDraft, expected: dict[str, Any], name: str, report: Report) -> None:
    if "next_date" in expected:
        want = expected["next_date"]
        got = draft.next_date.value
        ok = (got.isoformat() if got else None) == (str(want) if want else None)
        report.next_date.add(ok)
        if not ok:
            report.failures.append(f"{name}: next_date expected {want}, got {got}")
    if "next_date_status" in expected:
        ok = draft.next_date.status.value == expected["next_date_status"]
        report.date_status.add(ok)
        if not ok:
            report.failures.append(
                f"{name}: next_date status expected {expected['next_date_status']}, "
                f"got {draft.next_date.status.value}"
            )
    if "outcome" in expected:
        got_outcome = draft.outcome.value.value if draft.outcome.value else None
        ok = got_outcome == expected["outcome"]
        report.outcome.add(ok)
        if not ok:
            report.failures.append(
                f"{name}: outcome expected {expected['outcome']}, got {got_outcome}"
            )
    if "next_purpose" in expected:
        want_p, got_p = _norm(expected["next_purpose"]), _norm(draft.next_purpose.value)
        ok = bool(want_p) == bool(got_p) and _same_purpose(want_p, got_p)
        report.purpose.add(ok)
        if not ok:
            report.failures.append(
                f"{name}: purpose expected {expected['next_purpose']!r}, "
                f"got {draft.next_purpose.value!r}"
            )

    want_owners = [t["owner"] for t in expected.get("tasks", [])]
    got_owners = sorted(t.owner.value.value for t in draft.tasks if t.owner.value)
    remaining = list(got_owners)
    for owner in want_owners:
        ok = owner in remaining
        if ok:
            remaining.remove(owner)
        else:
            report.failures.append(f"{name}: missed a {owner} task")
        report.task_owner.add(ok)
    if "tasks" in expected:
        pool = list(want_owners)
        for owner in got_owners:
            ok = owner in pool
            if ok:
                pool.remove(owner)
            else:
                report.failures.append(f"{name}: extra {owner} task")
            report.task_precision.add(ok)


def _load(fixtures: Path) -> list[tuple[Path, dict[str, Any]]]:
    files = sorted(fixtures.glob("*.yaml"))
    if not files:
        raise SystemExit(f"No fixtures found in {fixtures}")
    return [(p, yaml.safe_load(p.read_text(encoding="utf-8"))) for p in files]


async def _run(fixtures: Path, llm: LlmProvider | None, always: bool = False) -> Report:
    report = Report()
    policy: LlmPolicy = "always" if always else "when_unsure"
    for path, case in _load(fixtures):
        req = ExtractRequest(
            transcript=case["transcript"],
            input_language=Language(case.get("input_language", "en")),
            today=date.fromisoformat(str(case["today"])),
        )
        t0 = time.perf_counter()
        draft = await extract(req, llm=llm, ai_consent=llm is not None, llm_policy=policy)
        report.latencies_ms.append((time.perf_counter() - t0) * 1000)
        before = [(s.correct, s.total) for s in report.headline]
        _score(draft, case["expected"], path.stem, report)
        # `lang` is the mic's five-way language, where it differs (Tanglish, Hinglish).
        language = InputLanguage(case.get("lang", req.input_language.value))
        pooled = report.by_language.setdefault(language, Score())
        for (correct, total), now in zip(before, report.headline, strict=True):
            pooled.correct += now.correct - correct
            pooled.total += now.total - total
    return report


def _print_hearing(reports: list[Report], mode: str) -> None:
    def row(label: str, values: list[str]) -> str:
        if len(values) == 1:
            return f"  {label:<14}  {values[0]}"
        return f"  {label:<14}  " + "".join(f"{v:<16}" for v in values).rstrip()

    print(f"LAWTION extraction eval ({mode})")
    if len(reports) > 1:
        print(row("", ["rules", "rules + LLM"]))
    print(row("next date", [str(r.next_date) for r in reports]))
    print(row("outcome", [str(r.outcome) for r in reports]))
    print(row("task owner", [str(r.task_owner) for r in reports]))
    print("  --")
    print(row("task precision", [str(r.task_precision) for r in reports]))
    print(row("date status", [str(r.date_status) for r in reports]))
    print(row("purpose", [str(r.purpose) for r in reports]))
    print(row("latency p95", [f"{r.p95_ms:.0f} ms" for r in reports]))
    print("  by input language (next date, outcome, task owner)")
    for language in InputLanguage:
        if language in reports[-1].by_language:
            print(row(f"  {language.value}", [str(r.by_language[language]) for r in reports]))
    if reports[-1].failures:
        print("\nFailures:")
        for line in reports[-1].failures:
            print(f"  - {line}")


async def _hearing(args: argparse.Namespace) -> list[Report]:
    use_ai = args.ai or args.ai_always
    llm = get_llm(get_settings()) if use_ai else None
    if use_ai and llm is None:
        raise SystemExit(NO_LLM)
    fixtures = args.fixtures or DEFAULT_FIXTURES
    reports = [await _run(fixtures, None)]
    counting = understanding.CountingLlm(llm) if llm else None
    if counting:
        reports.append(await _run(fixtures, counting, args.ai_always))
    mode = "rules + classifiers" + (" + LLM" if use_ai else "")
    mode += " (LLM always)" if args.ai_always else (" (LLM when unsure)" if args.ai else "")
    _print_hearing(reports, mode)
    if counting:
        print(f"\n{counting.summary()}")
    return reports


async def _engine_set(args: argparse.Namespace, name: SetName) -> None:
    settings = get_settings()
    lines = load(args.fixtures or DEFAULT_FIXTURES / name.value, name)
    thresholds = Thresholds(
        sure_p=settings.router_sure_p,
        sure_margin=settings.router_sure_margin,
        accept_p=settings.router_accept_p,
    )
    llm = get_live_llm(settings) if args.ai else None
    if args.ai and llm is None:
        raise SystemExit(NO_LLM)
    rules = await understanding.run(lines, llm=None, thresholds=thresholds)
    counting = understanding.CountingLlm(llm) if llm else None
    ai = await understanding.run(lines, llm=counting, thresholds=thresholds) if counting else None
    print(understanding.report(name.value, len(lines), rules, ai))
    if counting:
        print(f"\n{counting.summary()}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--set", choices=[HEARING, *SetName], default=HEARING, dest="which")
    parser.add_argument("--fixtures", type=Path, default=None, help="folder of the set's files")
    parser.add_argument("--ai", action="store_true", help="compare with the LLM")
    parser.add_argument("--ai-always", action="store_true", help="hearing: LLM on every update")
    parser.add_argument("--min", type=float, default=None, help="hearing: fail below this %%")
    args = parser.parse_args(argv)
    if args.which != HEARING and (args.min is not None or args.ai_always):
        parser.error("--min and --ai-always are for the hearing set; the others have no gates yet")

    # The report prints Tamil and Hindi, which a Windows console can't take by default.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # pyright: ignore[reportAttributeAccessIssue]
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.ERROR))

    if args.which != HEARING:
        asyncio.run(_engine_set(args, SetName(args.which)))
        return
    reports = asyncio.run(_hearing(args))
    if args.min is not None and any(s.pct < args.min for s in reports[-1].headline):
        print(f"\nBelow --min {args.min:.0f}%")
        sys.exit(1)
