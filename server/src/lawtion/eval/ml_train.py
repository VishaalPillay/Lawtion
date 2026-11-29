"""Train the outcome and task-owner classifiers, then compare rules vs model vs combined.

Usage: uv run lawtion-ml-train [--no-save]
Trains on fixtures/eval/ml/train_*.txt (LLM-generated, then judge-checked), tests on
test_*.txt (hand-written, never trained on), and writes extraction/models/*.json.

"Silent errors" is the number that matters most: a wrong value shown as if it were sure.
A flagged (ambiguous) value is not an error: the lawyer is asked.
"""

import argparse
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from lawtion.domain.schemas import FieldStatus, Language
from lawtion.extraction.classifier import MODELS_DIR, LinearModel, read_labelled, train
from lawtion.extraction.combine import NONE, decide_outcome, decide_owner
from lawtion.extraction.rules import _clause_owners, extract_rules

ML_DIR = Path(__file__).resolve().parents[4] / "fixtures" / "eval" / "ml"
OUTCOMES = ["adjourned", "heard", "order_reserved", "disposed"]
OWNERS = ["lawyer", "client", "opposite_party", NONE]
TODAY = date(2026, 12, 1)


@dataclass
class Tally:
    """ok = shown as sure; amber = shown highlighted for the lawyer to check (inferred or
    ambiguous); missing = left blank (red). Only a wrong *ok* value is a silent error."""

    right_ok: int = 0
    right_amber: int = 0
    wrong_amber: int = 0
    silent_wrong: int = 0
    missing: int = 0
    confusion: Counter[tuple[str, str]] = field(default_factory=Counter)

    def add(self, want: str, got: str | None, status: FieldStatus = FieldStatus.ok) -> None:
        amber = status in {FieldStatus.inferred, FieldStatus.ambiguous}
        if got is None or status is FieldStatus.missing:
            self.missing += 1
        elif got == want:
            if amber:
                self.right_amber += 1
            else:
                self.right_ok += 1
        elif amber:
            self.wrong_amber += 1
        else:
            self.silent_wrong += 1
            self.confusion[(want, got)] += 1

    @property
    def correct(self) -> int:
        return self.right_ok + self.right_amber

    def line(self, n: int) -> str:
        pct = 100 * self.correct / n if n else 0
        return (
            f"right {self.correct:>3}/{n} ({pct:4.1f}%) [sure {self.right_ok:>3}, amber "
            f"{self.right_amber:>3}]  wrong-but-amber {self.wrong_amber:>3}  blank "
            f"{self.missing:>3}  SILENT WRONG {self.silent_wrong:>3}"
        )


def _rules_owner(clause: str) -> str | None:
    got = _clause_owners(clause, None)
    return got[0][0].value if got else None


def _report(title: str, n: int, tallies: dict[str, Tally]) -> None:
    print(f"\n{title} (hand-written hold-out, n={n})")
    for name, t in tallies.items():
        print(f"  {name:<9} {t.line(n)}")
    worst = tallies["combined"].confusion.most_common(5)
    if worst:
        print(
            "  combined silent errors (want -> got): "
            + ", ".join(f"{w}->{g} x{c}" for (w, g), c in worst)
        )


def _eval_outcome(model: LinearModel, test: list[tuple[str, str]]) -> dict[str, Tally]:
    t = {"rules": Tally(), "model": Tally(), "combined": Tally()}
    for text, want in test:
        r = extract_rules(text, today=TODAY, language=Language.en).outcome
        r_val = r.value.value if r.value else None
        t["rules"].add(want, r_val, r.status)
        label, p = model.predict(text)
        t["model"].add(want, label)
        dec = decide_outcome(r_val, label, p)
        status = FieldStatus.ambiguous if r.status is FieldStatus.ambiguous else dec.status
        t["combined"].add(want, dec.value, status)
    return t


def _eval_owner(model: LinearModel, test: list[tuple[str, str]]) -> dict[str, Tally]:
    t = {"rules": Tally(), "model": Tally(), "combined": Tally()}
    for text, want in test:
        r = _rules_owner(text)
        t["rules"].add(want, r or NONE)
        label, p = model.predict(text)
        t["model"].add(want, label)
        dec = decide_owner(r, label, p)
        if dec.value is None:  # both say "not a task": a definite answer, not a blank
            t["combined"].add(want, NONE)
        else:
            t["combined"].add(want, dec.value, dec.status)
    return t


_JUNK = re.compile(r"<[^>]+>|^\s*(?:lawyer|client|opposite[_ ]party|none|label)\s*:\s*", re.I)


def clean_text(rows: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Strip HTML tags and leaked "label:" prefixes from generated text."""
    out = [(" ".join(_JUNK.sub(" ", t).split()), y) for t, y in rows]
    return [(t, y) for t, y in out if len(t) >= 6]


def prune_noisy(
    rows: list[tuple[str, str]], classes: list[str], *, folds: int = 5, at: float = 0.8
) -> tuple[list[tuple[str, str]], int]:
    """Drop likely mislabelled examples: each fold is predicted by a model trained on the
    other folds; an example is dropped when that model confidently gives another label."""
    keep: list[tuple[str, str]] = []
    for k in range(folds):
        held = rows[k::folds]
        rest = [r for i, r in enumerate(rows) if i % folds != k]
        m = train("fold", rest, classes, epochs=20)
        for text, label in held:
            pred, p = m.predict(text)
            if pred == label or p < at:
                keep.append((text, label))
    return keep, len(rows) - len(keep)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-save", action="store_true", help="evaluate only")
    ap.add_argument("--no-prune", action="store_true", help="skip the noisy-label filter")
    args = ap.parse_args()

    train_o = clean_text(read_labelled(ML_DIR / "train_outcome.txt"))
    train_t = read_labelled(ML_DIR / "train_tasks.txt")
    hard = ML_DIR / "train_tasks_hard.txt"  # targeted examples for the owner model's confusions
    if hard.is_file():
        train_t += read_labelled(hard)
    train_t = clean_text(train_t)
    test_o = read_labelled(ML_DIR / "test_outcome.txt")
    test_t = read_labelled(ML_DIR / "test_tasks.txt")
    if not args.no_prune:
        train_o, dropped_o = prune_noisy(train_o, OUTCOMES)
        train_t, dropped_t = prune_noisy(train_t, OWNERS)
        print(f"noisy-label filter dropped {dropped_o} outcome, {dropped_t} task examples")
    print(f"training: {len(train_o)} outcome, {len(train_t)} task examples")

    outcome = train("outcome", train_o, OUTCOMES)
    owner = train("task_owner", train_t, OWNERS)

    to = _eval_outcome(outcome, test_o)
    tt = _eval_owner(owner, test_t)
    _report("OUTCOME", len(test_o), to)
    _report("TASK OWNER", len(test_t), tt)

    if args.no_save:
        return
    MODELS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    for model, n_train, tally, n_test in (
        (outcome, len(train_o), to["model"], len(test_o)),
        (owner, len(train_t), tt["model"], len(test_t)),
    ):
        meta: dict[str, object] = {
            "trained": stamp,
            "train_examples": n_train,
            "holdout_accuracy": round(tally.correct / n_test, 3),
            "features": len(model.weights),
        }
        path = MODELS_DIR / f"{model.name}.json"
        path.write_text(model.to_json(meta), encoding="utf-8")
        print(f"saved {path.name}: {len(model.weights)} features, {path.stat().st_size // 1024} KB")
