"""Extraction accuracy report over fixtures/eval/*.yaml (PDF section 13 metrics).

Usage: uv run lawtion-eval [--fixtures PATH] [--ai | --ai-always] [--min PCT]
Runs the same pipeline as POST /api/drafts/extract: rules + trained classifiers by default
(what CI runs, no keys). `--ai` adds the configured LLM the way the app uses it (only when
rules + classifiers are unsure); `--ai-always` calls it on every update, to benchmark
providers side by side. `--min` fails the run below that accuracy.
"""

import argparse
import asyncio
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from lawtion.config import get_settings
from lawtion.domain.schemas import ExtractRequest, HearingDraft, Language
from lawtion.extraction.pipeline import LlmPolicy, extract
from lawtion.providers.factory import get_llm

DEFAULT_FIXTURES = Path(__file__).resolve().parents[4] / "fixtures" / "eval"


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
    failures: list[str] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)

    @property
    def headline(self) -> list[Score]:
        return [self.next_date, self.outcome, self.task_owner]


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


async def _run(fixtures: Path, use_ai: bool, always: bool = False) -> Report:
    report = Report()
    llm = get_llm(get_settings()) if use_ai else None
    if use_ai and llm is None:
        raise SystemExit("--ai: no LLM configured (needs provider key + LAWTION_LLM_MODEL)")
    policy: LlmPolicy = "always" if always else "when_unsure"
    for path, case in _load(fixtures):
        req = ExtractRequest(
            transcript=case["transcript"],
            input_language=Language(case.get("input_language", "en")),
            today=date.fromisoformat(str(case["today"])),
        )
        t0 = time.perf_counter()
        draft = await extract(req, llm=llm, ai_consent=use_ai, llm_policy=policy)
        report.latencies_ms.append((time.perf_counter() - t0) * 1000)
        _score(draft, case["expected"], path.stem, report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    parser.add_argument("--ai", action="store_true", help="LLM when unsure (as the app does)")
    parser.add_argument("--ai-always", action="store_true", help="LLM on every update")
    parser.add_argument("--min", type=float, default=None, help="fail below this %% (headline)")
    args = parser.parse_args()
    use_ai = args.ai or args.ai_always
    report = asyncio.run(_run(args.fixtures, use_ai, args.ai_always))
    lat = sorted(report.latencies_ms)
    p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else 0.0
    mode = "rules + classifiers" + (" + LLM" if use_ai else "")
    mode += " (LLM always)" if args.ai_always else (" (LLM when unsure)" if args.ai else "")
    print(f"LAWTION extraction eval ({mode})")
    print(f"  next date   {report.next_date}")
    print(f"  outcome     {report.outcome}")
    print(f"  task owner  {report.task_owner}")
    print("  --")
    print(f"  task precision  {report.task_precision}")
    print(f"  date status     {report.date_status}")
    print(f"  purpose         {report.purpose}")
    print(f"  latency p95     {p95:.0f} ms")
    if report.failures:
        print("\nFailures:")
        for line in report.failures:
            print(f"  - {line}")
    if args.min is not None and any(s.pct < args.min for s in report.headline):
        print(f"\nBelow --min {args.min:.0f}%")
        sys.exit(1)
