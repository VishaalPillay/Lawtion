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
import random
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
    """train_<kind>.jsonl (generated, judged) plus train_<kind>_*.jsonl (targeted rounds)."""
    rows = [
        json.loads(line)
        for path in sorted(ML_DIR.glob(f"train_{kind}*.jsonl"))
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


def load_blind(kind: str, folder: str = "blind") -> list[Example]:
    """fixtures/eval/blind/<kind>.jsonl: a second test set, written apart from the training data
    and never used to choose settings, the temperature or new training lines.
    fixtures/eval/dev2/<kind>.jsonl (same format): the set those are chosen on."""
    path = ROOT / folder / f"{kind}.jsonl"
    if not path.exists():
        return []
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    return [Example(r["lang"], r["label"], r["text"], _x(r["text"])) for r in rows]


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
    return lambda e: per.get(e.lang, everyone).proba(e.x)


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


_TH = Thresholds()


def score(proba: Proba, holdout: list[Example], th: Thresholds = _TH) -> Score:
    s = Score(by_lang=defaultdict(lambda: [0, 0]), confusions=Counter())
    for e in holdout:
        p = proba(e)
        ranked = sorted(p, key=lambda k: -p[k])
        top, second = ranked[0], ranked[1]
        sure = p[top] >= th.sure_p and p[top] - p[second] >= th.sure_margin
        s.n += 1
        assert s.by_lang is not None
        assert s.confusions is not None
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
    print(
        f"  {'not sure (would ask)':22}"
        + "".join(f"{pct(s.asks, s.n):>12}" for s in scores.values())
    )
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


# --- Iterating honestly: dev / test, augmentation, sweep, calibration --------------------


def split_holdout(holdout: list[Example]) -> tuple[list[Example], list[Example]]:
    """Alternate lines within each (language, label) cell: dev to iterate on, test to report.
    Decisions (settings, temperature, which extra data helps) are made on dev only."""
    seen: Counter[tuple[str, str]] = Counter()
    dev: list[Example] = []
    test: list[Example] = []
    for e in holdout:
        seen[(e.lang, e.label)] += 1
        (dev if seen[(e.lang, e.label)] % 2 else test).append(e)
    return dev, test


_FILLERS = {
    "en": ["uh", "so", "okay so", "um"],
    "ta_en": ["adhu", "apparam", "sari", "enna na"],
    "hi_en": ["matlab", "toh", "haan", "acha"],
}
_SWAPS = [
    ("aa", "a"),
    ("ee", "i"),
    ("oo", "u"),
    ("th", "t"),
    ("dh", "d"),
    ("zh", "l"),
    ("w", "v"),
    ("kk", "k"),
    ("i", "ee"),
    ("u", "oo"),
]


def noisy(text: str, lang: str, rng: random.Random) -> str:
    """One speech-to-text-like variant of a Latin-script line: lower case, no punctuation,
    a filler word, and the spelling swings of romanised Tamil and Hindi (naalaikku/nalaiku)."""
    t = re.sub(r"[.,!?;:\"'()-]+", " ", text.lower())
    words = t.split()
    for i, w in enumerate(words):
        if lang != "en" and len(w) > 3 and rng.random() < 0.35:
            a, b = rng.choice(_SWAPS)
            if a in w:
                words[i] = w.replace(a, b, 1)
    if rng.random() < 0.4:
        words.insert(0, rng.choice(_FILLERS[lang]))
    return " ".join(words)


def augment(train: list[Example], seed: int = 3) -> list[Example]:
    rng = random.Random(seed)  # noqa: S311  data augmentation, not security
    extra = []
    for e in train:
        if e.lang in _FILLERS:
            t = noisy(e.text, e.lang, rng)
            if t != e.text.lower():
                extra.append(Example(e.lang, e.label, t, _x(t)))
    return train + extra


def calibrate(model: LinearModel, dev: list[Example]) -> float:
    """Temperature scaling, aimed at the router's "sure" bar rather than log-loss: the T
    that minimises 10 x confidently-wrong + would-ask on dev (one wrong card with no question
    costs as much as asking ten times). T > 1 softens the scores. Baked in on save."""
    best_t, best = 1.0, float("inf")
    for t in [x / 10 for x in range(5, 31)]:
        m = scaled(model, t)
        s = score(lambda e, m=m: m.proba(e.x), dev)
        cost = 10 * s.sure_wrong + s.asks
        if cost < best:
            best_t, best = t, cost
    return best_t


def scaled(model: LinearModel, t: float) -> LinearModel:
    return LinearModel(
        name=model.name,
        classes=model.classes,
        weights={f: [v / t for v in w] for f, w in model.weights.items()},
        bias=[b / t for b in model.bias],
    )


def _fit_job(args: tuple[str, list[tuple[str, str]], list[str], dict[str, float]]) -> LinearModel:
    name, xy, labels, kw = args
    return classifier.train(name, xy, labels, **kw)  # type: ignore[arg-type]


CHOSEN: dict[str, float] = {"epochs": 40, "l2": 1e-4, "min_count": 2}

GRID: list[dict[str, float]] = [
    {"epochs": 20, "l2": 1e-5, "min_count": 2},
    {"epochs": 40, "l2": 1e-5, "min_count": 2},
    {"epochs": 40, "l2": 1e-4, "min_count": 2},
    {"epochs": 40, "l2": 1e-5, "min_count": 1},
]


def sweep(
    name: str, train: list[Example], labels: Sequence[str], dev: list[Example]
) -> dict[str, float]:
    from concurrent.futures import ProcessPoolExecutor

    xy = [(e.x, e.label) for e in train]
    with ProcessPoolExecutor(max_workers=3) as pool:
        models = list(pool.map(_fit_job, [(name, xy, list(labels), kw) for kw in GRID]))
    best, best_kw = -1.0, GRID[0]
    for kw, m in zip(GRID, models, strict=True):
        s = score(lambda e, m=m: m.proba(e.x), dev)
        acc = s.right / s.n
        print(f"    {kw}: dev {pct(s.right, s.n)}, confidently wrong {pct(s.sure_wrong, s.n)}")
        if acc - s.sure_wrong / s.n * 2 > best:  # a sure mistake costs twice a plain one
            best, best_kw = acc - s.sure_wrong / s.n * 2, kw
    return best_kw


def misses(proba: Proba, examples: list[Example], limit: int = 40) -> None:
    shown = 0
    for e in examples:
        p = proba(e)
        top = max(p, key=lambda k: p[k])
        if top != e.label and shown < limit:
            print(f"    [{e.lang}] {e.label} -> {top} {p[top]:.2f}: {e.text}")
            shown += 1


def hearing_regressions(model: LinearModel) -> None:
    """Every hearing fixture (fixtures/eval/*.yaml) must still route as a hearing update."""
    import yaml

    from lawtion.understand.route import LinearIntentClassifier, route

    clf = LinearIntentClassifier(model)
    bad = []
    for path in sorted(ROOT.glob("*.yaml")):
        text = yaml.safe_load(path.read_text(encoding="utf-8"))["transcript"]
        got = route(analysis_view(text), model=clf).intent.value
        if got != "hearing_update":
            bad.append(f"{path.stem} -> {got}")
    print(f"  hearing fixtures not routed as updates: {len(bad)}")
    for b in bad:
        print(f"    {b}")


def run(
    kind: str,
    compare: bool,
    save: bool,
    do_sweep: bool,
    aug: bool,
    show: bool,
    min_count: int,
    seed: int | None = None,
) -> None:
    labels = INTENT_LABELS if kind == "intent" else QUESTION_LABELS
    name = "intent" if kind == "intent" else "question_type"
    holdout = load_holdout(kind)
    dev, test = split_holdout(holdout)
    blind = load_blind(kind)
    dev2 = load_blind(kind, "dev2")
    others = {
        f: load_blind(kind, f) for f in ("blind2", "blind3", "blind4")
    }  # other writers; blind4: totals only
    held = holdout + blind + dev2 + [e for rows in others.values() for e in rows]
    raw = load_train(kind)
    train = drop_near_holdout(raw, held)
    dropped = len(raw) - len(train)
    if aug:
        train = augment(train) if seed is None else augment(train, seed)
    counts = Counter(e.lang for e in train)
    print(
        f"{kind}: {len(train)} training lines ({len(raw)} written, "
        f"{dropped} dropped as near "
        "a test line"
        f"{', plus noisy copies' if aug else ''}); dev {len(dev)}, test {len(test)}, "
        f"dev2 {len(dev2)}, blind {len(blind)}"
    )
    print("  per language: " + ", ".join(f"{g} {counts[g]}" for g in LANGS))

    kw: dict[str, float] = dict(CHOSEN)  # the sweep's pick on dev (2026-12-10)
    if min_count:
        kw["min_count"] = min_count  # fewer rare features: a smaller file
    if do_sweep:
        print("  sweep on dev:")
        kw = sweep(name, train, labels, dev2 or dev)
    if seed is not None:
        kw["seed"] = seed  # to see how much a score moves from the random order alone
        print(f"  chose {kw}")
    model = fit(name, train, labels, **kw)
    t = calibrate(model, dev2 or dev)
    model = scaled(model, t)
    print(f"  temperature {t} (from {'dev2' if dev2 else 'dev'})")

    def a_proba(e: Example) -> dict[str, float]:
        return model.proba(e.x)

    splits = [("dev", dev), ("dev2", dev2), ("test", test), ("blind", blind), *others.items()]
    splits = [(n, rows) for n, rows in splits if rows]
    for split_name, rows in splits:
        scores = {"A: one model": score(a_proba, rows)}
        if compare:
            scores["B: per lang"] = score(candidate_b(name, train, labels), rows)
            scores["C: vote"] = score(candidate_c(name, train, labels), rows)
        report(f"{kind} {split_name}", scores)
    if kind == "intent":
        hearing_regressions(model)
    if show:
        print("  dev misses:")
        misses(a_proba, dev)

    if save:
        s_test = score(a_proba, test)
        s_all = score(a_proba, holdout)
        assert s_all.by_lang is not None
        meta = {
            "trained": datetime.now(UTC).date().isoformat(),
            "train_examples": len(train),
            "settings": kw or "default",
            "temperature": t,
            "test_accuracy": round(s_test.right / s_test.n, 4),
            "holdout_accuracy": round(s_all.right / s_all.n, 4),
            "holdout_by_language": {g: round(r / n, 4) for g, (r, n) in s_all.by_lang.items() if n},
            "confidently_wrong": round(s_all.sure_wrong / s_all.n, 4),
            **(
                {"blind_accuracy": round(s_blind.right / s_blind.n, 4)}
                if (s_blind := score(a_proba, blind)).n
                else {}
            ),
            "features": len(model.weights),
        }
        path = MODELS_DIR / f"{name}.json"
        path.write_text(model.to_json(meta), encoding="utf-8")
        print(f"  saved {path.name} ({path.stat().st_size // 1024} KB)")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--kind", choices=["intent", "question", "both"], default="both")
    p.add_argument("--compare", action="store_true", help="also train candidates B and C")
    p.add_argument("--sweep", action="store_true", help="choose settings on dev")
    p.add_argument("--augment", action="store_true", help="add noisy speech-to-text copies")
    p.add_argument("--show-misses", action="store_true", help="print dev mistakes")
    p.add_argument("--min-count", type=int, default=0, help="drop rarer features")
    p.add_argument("--no-save", action="store_true")
    p.add_argument(
        "--seed", type=int, help="another random order, to see score noise (never saves)"
    )
    a = p.parse_args()
    if a.seed is not None and not a.no_save:
        print("--seed is for measuring noise: the shipped models are not overwritten.")
        a.no_save = True
    for kind in ("intent", "question") if a.kind == "both" else (a.kind,):
        run(kind, a.compare, not a.no_save, a.sweep, a.augment, a.show_misses, a.min_count, a.seed)


if __name__ == "__main__":
    main()
