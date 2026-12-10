"""Train the one mic's intent and question-type models, compare candidates, save the best.

Usage (from server/):
    uv run lawtion-ml-intent-train [--kind intent|question|both] [--compare] [--no-save]

Training data: fixtures/eval/ml/train_{intent,question}.jsonl (generated and judged,
ml_intent_datagen.py). Hold-out: fixtures/eval/intent/*.jsonl and question/*.jsonl, never
trained on; any training line close to a hold-out line is dropped first.

Every model reads `route.model_input(analysis_view(text))`, exactly what the engine feeds it,
and is the same plain-Python logistic regression as the outcome and owner models (§8.8).
`--compare` also trains the alternatives we considered and prints them side by side:
  A  one model for all five languages (what ships)
  B  one model per input language
  C  A trained twice, once on words only and once on letter pieces only, averaged
The numbers that decide, per §8.8: accuracy overall and per language, "confidently wrong"
(the model is sure and wrong, so the lawyer gets the wrong card with no question asked) and
how often the mic would have to ask.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from rapidfuzz import fuzz

from lawtion.extraction import classifier
from lawtion.extraction.classifier import MODELS_DIR, LinearModel
from lawtion.understand.extract.question import LABELS as QUESTION_LABELS
from lawtion.understand.normalise import analysis_view
from lawtion.understand.route import LABELS as INTENT_LABELS
from lawtion.understand.route import OTHER, Thresholds, model_input

ROOT = Path(__file__).resolve().parents[4] / "fixtures" / "eval"
ML_DIR = ROOT / "ml"
LANGS = ("en", "hi", "ta", "ta_en", "hi_en")


@dataclass(frozen=True)
class Example:
    lang: str
    label: str
    text: str  # as said
    x: str  # model input


def _x(text: str) -> str:
    return model_input(analysis_view(text))


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", analysis_view(text).latin.lower()).strip()


def load_train(kind: str) -> list[Example]:
    path = ML_DIR / f"train_{kind}.jsonl"
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    return [Example(r["lang"], r["label"], r["text"], _x(r["text"])) for r in rows]


def load_holdout(kind: str) -> list[Example]:
    folder = ROOT / ("intent" if kind == "intent" else "question")
    out: list[Example] = []
    for path in sorted(folder.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            r = json.loads(line)
            if kind == "intent":
                label = OTHER if r["intent"] == "unclear" else r["intent"]
            else:
                label = r["expected"]["query_type"]
            out.append(Example(r["lang"], label, r["text"], _x(r["text"])))
    return out


def drop_near_holdout(train: list[Example], holdout: list[Example]) -> list[Example]:
    """Keep the test honest: no training line may be (almost) a hold-out line."""
    held = [_norm(h.text) for h in holdout]
    kept: list[Example] = []
    for e in train:
        n = _norm(e.text)
        if any(fuzz.ratio(n, h) >= 90 for h in held):
            continue
        kept.append(e)
    return kept


# --- Candidates -------------------------------------------------------------------------

Proba = Callable[[Example], dict[str, float]]

_WORD_ONLY = re.compile(r"^(?:w|b|s|f|x):")  # words, pairs and syntax cues
_PIECE_ONLY = re.compile(r"^(?:c|x):")  # letter pieces (and syntax cues)


def _restricted(model: LinearModel, keep: re.Pattern[str]) -> LinearModel:
    return LinearModel(
        name=model.name,
        classes=model.classes,
        weights={f: w for f, w in model.weights.items() if keep.match(f)},
        bias=model.bias,
    )


def fit(name: str, train: Sequence[Example], labels: Sequence[str], **kw: float) -> LinearModel:
    return classifier.train(name, [(e.x, e.label) for e in train], labels, **kw)  # type: ignore[arg-type]


def candidate_a(name: str, train: list[Example], labels: Sequence[str]) -> Proba:
    model = fit(name, train, labels)
    return lambda e: model.proba(e.x)


def candidate_b(name: str, train: list[Example], labels: Sequence[str]) -> Proba:
    per = {
        lang: fit(name, [e for e in train if e.lang == lang], labels)
        for lang in LANGS
        if any(e.lang == lang for e in train)
    }
    everyone = fit(name, train, labels)  # a language with no lines of its own
    return lambda e: (per[e.lang] if e.lang in per else everyone).proba(e.x)


def candidate_c(name: str, train: list[Example], labels: Sequence[str]) -> Proba:
    # Trained on all features, then each half scored on its own and averaged: a cheap
    # two-model vote without a second training run.
    model = fit(name, train, labels)
    words, pieces = _restricted(model, _WORD_ONLY), _restricted(model, _PIECE_ONLY)

    def proba(e: Example) -> dict[str, float]:
        a, b = words.proba(e.x), pieces.proba(e.x)
        return {k: (a[k] + b[k]) / 2 for k in a}

    return proba


# --- Scoring ----------------------------------------------------------------------------


@dataclass
class Score:
    n: int = 0
    right: int = 0
    sure_wrong: int = 0
    asks: int = 0
    by_lang: dict[str, list[int]] | None = None
    confusions: Counter[tuple[str, str]] | None = None


def score(proba: Proba, holdout: list[Example], th: Thresholds = Thresholds()) -> Score:
    s = Score(by_lang=defaultdict(lambda: [0, 0]), confusions=Counter())
    for e in holdout:
        p = proba(e)
        ranked = sorted(p, key=lambda k: -p[k])
        top, second = ranked[0], ranked[1]
        sure = p[top] >= th.sure_p and p[top] - p[second] >= th.sure_margin
        s.n += 1
        assert s.by_lang is not None and s.confusions is not None
        s.by_lang[e.lang][1] += 1
        if top == e.label:
            s.right += 1
            s.by_lang[e.lang][0] += 1
        else:
            s.confusions[(e.label, top)] += 1
            if sure:
                s.sure_wrong += 1
        if not sure:
            s.asks += 1
    return s


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:5.1f}%" if b else "   - "


def report(kind: str, scores: dict[str, Score]) -> None:
    names = list(scores)
    print(f"\n{kind} hold-out: {next(iter(scores.values())).n} lines")
    print(f"  {'':22}" + "".join(f"{n:>12}" for n in names))
    print(f"  {'accuracy':22}" + "".join(f"{pct(s.right, s.n):>12}" for s in scores.values()))
    print(
        f"  {'confidently wrong':22}"
        + "".join(f"{pct(s.sure_wrong, s.n):>12}" for s in scores.values())
    )
    print(f"  {'not sure (would ask)':22}" + "".join(f"{pct(s.asks, s.n):>12}" for s in scores.values()))
    for lang in LANGS:
        cells = []
        for s in scores.values():
            assert s.by_lang is not None
            r, n = s.by_lang.get(lang, [0, 0])
            cells.append(f"{pct(r, n):>12}")
        print(f"    {lang:20}" + "".join(cells))
    first = scores[names[0]]
    assert first.confusions is not None
    if first.confusions:
        top = ", ".join(f"{a}→{b} {n}" for (a, b), n in first.confusions.most_common(8))
        print(f"  most confused ({names[0]}): {top}")


def run(kind: str, compare: bool, save: bool) -> None:
    labels = INTENT_LABELS if kind == "intent" else QUESTION_LABELS
    name = "intent" if kind == "intent" else "question_type"
    holdout = load_holdout(kind)
    raw = load_train(kind)
    train = drop_near_holdout(raw, holdout)
    counts = Counter((e.lang, e.label) for e in train)
    print(f"{kind}: {len(train)} training lines ({len(raw) - len(train)} dropped as near the hold-out)")
    print("  per language: " + ", ".join(f"{lang} {sum(n for (g, _), n in counts.items() if g == lang)}" for lang in LANGS))

    model = fit(name, train, labels)
    scores = {"A: one model": score(lambda e: model.proba(e.x), holdout)}
    if compare:
        scores["B: per lang"] = score(candidate_b(name, train, labels), holdout)
        scores["C: vote"] = score(candidate_c(name, train, labels), holdout)
    report(kind, scores)

    if save:
        a = scores["A: one model"]
        assert a.by_lang is not None
        meta = {
            "trained": datetime.now(UTC).date().isoformat(),
            "train_examples": len(train),
            "holdout_accuracy": round(a.right / a.n, 4),
            "holdout_by_language": {g: round(r / n, 4) for g, (r, n) in a.by_lang.items() if n},
            "confidently_wrong": round(a.sure_wrong / a.n, 4),
            "features": len(model.weights),
        }
        path = MODELS_DIR / f"{name}.json"
        path.write_text(model.to_json(meta), encoding="utf-8")
        print(f"  saved {path.name} ({path.stat().st_size // 1024} KB)")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--kind", choices=["intent", "question", "both"], default="both")
    p.add_argument("--compare", action="store_true", help="also train candidates B and C")
    p.add_argument("--no-save", action="store_true")
    a = p.parse_args()
    for kind in ("intent", "question") if a.kind == "both" else (a.kind,):
        run(kind, a.compare, not a.no_save)


if __name__ == "__main__":
    main()
