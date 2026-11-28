"""Extraction accuracy report over fixtures/eval/*.yaml (PDF section 13 metrics).

Usage: uv run lawtion-eval [--fixtures PATH]
Runs the same pipeline as POST /api/drafts/extract, so it measures whatever
providers are configured (rules only when no keys are set).
"""

import argparse
import asyncio
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from lawtion.domain.schemas import ExtractRequest, HearingDraft, Language
from lawtion.extraction.pipeline import extract

DEFAULT_FIXTURES = Path(__file__).resolve().parents[4] / "fixtures" / "eval"


@dataclass
class Score:
    correct: int = 0
    total: int = 0

    def add(self, ok: bool) -> None:
        self.total += 1
        self.correct += int(ok)

    def __str__(self) -> str:
        pct = 100 * self.correct / self.total if self.total else 0.0
        return f"{self.correct}/{self.total} ({pct:.0f}%)"


@dataclass
class Report:
    next_date: Score = field(default_factory=Score)
    outcome: Score = field(default_factory=Score)
    task_owner: Score = field(default_factory=Score)
    failures: list[str] = field(default_factory=list)


def _score(draft: HearingDraft, expected: dict[str, Any], name: str, report: Report) -> None:
    if "next_date" in expected:
        want = expected["next_date"]
        got = draft.next_date.value
        ok = (got.isoformat() if got else None) == (str(want) if want else None)
        report.next_date.add(ok)
        if not ok:
            report.failures.append(f"{name}: next_date expected {want}, got {got}")
    if "outcome" in expected:
        got_outcome = draft.outcome.value.value if draft.outcome.value else None
        ok = got_outcome == expected["outcome"]
        report.outcome.add(ok)
        if not ok:
            report.failures.append(
                f"{name}: outcome expected {expected['outcome']}, got {got_outcome}"
            )
    got_owners = sorted(t.owner.value.value for t in draft.tasks if t.owner.value)
    for want_task in expected.get("tasks", []):
        owner = want_task["owner"]
        ok = owner in got_owners
        if ok:
            got_owners.remove(owner)
        report.task_owner.add(ok)


def _load(fixtures: Path) -> list[tuple[Path, dict[str, Any]]]:
    files = sorted(fixtures.glob("*.yaml"))
    if not files:
        raise SystemExit(f"No fixtures found in {fixtures}")
    return [(p, yaml.safe_load(p.read_text(encoding="utf-8"))) for p in files]


async def _run(fixtures: Path) -> Report:
    report = Report()
    for path, case in _load(fixtures):
        req = ExtractRequest(
            transcript=case["transcript"],
            input_language=Language(case.get("input_language", "en")),
            today=date.fromisoformat(str(case["today"])),
        )
        draft = await extract(req)
        _score(draft, case["expected"], path.stem, report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    args = parser.parse_args()
    report = asyncio.run(_run(args.fixtures))
    print("LAWTION extraction eval")
    print(f"  next date   {report.next_date}")
    print(f"  outcome     {report.outcome}")
    print(f"  task owner  {report.task_owner}")
    if report.failures:
        print("\nFailures:")
        for line in report.failures:
            print(f"  - {line}")
