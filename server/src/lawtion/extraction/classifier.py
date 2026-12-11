"""Small trained text classifiers: multinomial logistic regression in plain Python.

Two models ship as JSON in `extraction/models/`:
- `outcome.json`: a spoken update -> adjourned | heard | order_reserved | disposed
- `task_owner.json`: one clause -> lawyer | client | opposite_party | none

Trained offline by `uv run lawtion-ml-train` (eval/ml_train.py) on fictional examples;
no numpy / scikit-learn / torch at runtime, so the Docker image doesn't grow and a
prediction takes well under a millisecond. Missing model file -> `load()` returns None and
the app runs on rules alone.
"""

import itertools
import json
import math
import random
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from lawtion.extraction.lexicon import MODEL_MONTHS, MODEL_WEEKDAYS

MODELS_DIR = Path(__file__).parent / "models"

_MONTH_RE = re.compile(
    rf"\b(?:{'|'.join(sorted(map(re.escape, MODEL_MONTHS), key=len, reverse=True))})\b"
)
_WDAY_RE = re.compile(rf"\b(?:{'|'.join(MODEL_WEEKDAYS)})\b")
_TOKEN = re.compile(r"[^\W\d_]+|\d+", re.UNICODE)
# Placeholders the tokenizer keeps whole: dates say nothing about the outcome or owner.
MONTH, WDAY, NUM = "xmonthx", "xwdayx", "xnumx"
_PLACEHOLDERS = {MONTH, WDAY, NUM}


def _normalise(text: str) -> str:
    t = text.lower()
    t = _MONTH_RE.sub(f" {MONTH} ", t)
    t = _WDAY_RE.sub(f" {WDAY} ", t)
    return re.sub(r"\d+", f" {NUM} ", t)


_MODAL = re.compile(
    r"\b(?:has to|have to|had to|needs? to|must|should|shall|will|'ll|is to|are to|got to|"
    r"supposed to|required to|directed to|going to|sollanum|vendum|venum|karna hai|lana hai|"
    r"dena hai|padega|வேண்டும்)\b"
)
_NEG = re.compile(r"\b(?:not|never|no need|need not|needn't|don't|doesn't|didn't|nothing)\b")


def _syntax(t: str) -> set[str]:
    """Who-must-do-it cues: the words before the first modal (the subject), whether there
    is a modal at all, and negation. Lets the owner model learn grammar, not just topics."""
    feats: set[str] = set()
    m = _MODAL.search(t)
    if m:
        feats.add("x:modal")
        subject = _TOKEN.findall(t[: m.start()])[-3:]
        feats.update(f"s:{w}" for w in subject)
        if not subject:
            feats.add("s:<none>")  # "Need to file the memo" -> the speaker
    else:
        feats.add("x:no_modal")
        first = _TOKEN.findall(t)[:1]
        feats.update(f"f:{w}" for w in first)  # imperative verb or a statement's subject
    if _NEG.search(t):
        feats.add("x:neg")
    return feats


def features(text: str) -> dict[str, float]:
    """Words, word pairs, 3-4 letter fragments (robust to Tanglish spellings) and simple
    syntax cues. Binary, L2-normalised. Training and runtime use exactly this function."""
    norm = _normalise(text)
    words = _TOKEN.findall(norm)
    feats: set[str] = {f"w:{w}" for w in words}
    feats.update(_syntax(norm))
    feats.update(f"b:{a}_{b}" for a, b in itertools.pairwise(words))
    for w in words:
        if len(w) < 4 or w in _PLACEHOLDERS:
            continue
        padded = f"^{w}$"
        for n in (3, 4):
            feats.update(f"c:{padded[i : i + n]}" for i in range(len(padded) - n + 1))
    if not feats:
        return {}
    scale = 1 / math.sqrt(len(feats))
    return {f: scale for f in feats}


@dataclass
class LinearModel:
    name: str
    classes: list[str]
    weights: dict[str, list[float]]
    bias: list[float]

    def scores(self, text: str) -> list[float]:
        z = list(self.bias)
        for f, v in features(text).items():
            w = self.weights.get(f)
            if w:
                for k in range(len(z)):
                    z[k] += w[k] * v
        return z

    def proba(self, text: str) -> dict[str, float]:
        z = self.scores(text)
        m = max(z)
        e = [math.exp(x - m) for x in z]
        s = sum(e)
        return {c: e[k] / s for k, c in enumerate(self.classes)}

    def predict(self, text: str) -> tuple[str, float]:
        p = self.proba(text)
        label = max(p, key=lambda c: p[c])
        return label, p[label]

    def to_json(self, meta: dict[str, object] | None = None) -> str:
        return json.dumps(
            {
                "name": self.name,
                "classes": self.classes,
                "bias": [round(b, 5) for b in self.bias],
                "weights": {f: [round(x, 4) for x in w] for f, w in sorted(self.weights.items())},
                "meta": meta or {},
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )


def train(
    name: str,
    examples: Sequence[tuple[str, str]],
    classes: Sequence[str],
    *,
    epochs: int = 40,
    lr: float = 0.5,
    l2: float = 1e-5,
    min_count: int = 2,
    seed: int = 7,
) -> LinearModel:
    """Multinomial logistic regression with AdaGrad. Deterministic for a given seed."""
    cls = list(classes)
    idx = {c: i for i, c in enumerate(cls)}
    data = [(features(t), idx[y]) for t, y in examples if y in idx]
    counts = Counter(f for x, _ in data for f in x)
    keep = {f for f, n in counts.items() if n >= min_count}
    data = [({f: v for f, v in x.items() if f in keep}, y) for x, y in data]

    k = len(cls)
    w: dict[str, list[float]] = {f: [0.0] * k for f in keep}
    g2: dict[str, list[float]] = {f: [1e-8] * k for f in keep}
    b = [0.0] * k
    gb2 = [1e-8] * k
    rng = random.Random(seed)  # noqa: S311  shuffling training data, not security
    order = list(range(len(data)))
    for _ in range(epochs):
        rng.shuffle(order)
        for i in order:
            x, y = data[i]
            z = list(b)
            for f, v in x.items():
                wf = w[f]
                for c in range(k):
                    z[c] += wf[c] * v
            m = max(z)
            e = [math.exp(s - m) for s in z]
            tot = sum(e)
            grad = [e[c] / tot - (1.0 if c == y else 0.0) for c in range(k)]
            for c in range(k):
                gb2[c] += grad[c] ** 2
                b[c] -= lr * grad[c] / math.sqrt(gb2[c])
            for f, v in x.items():
                wf, gf = w[f], g2[f]
                for c in range(k):
                    g = grad[c] * v + l2 * wf[c]
                    gf[c] += g * g
                    wf[c] -= lr * g / math.sqrt(gf[c])
    pruned = {f: ws for f, ws in w.items() if max(abs(v) for v in ws) >= 1e-3}
    return LinearModel(name=name, classes=cls, weights=pruned, bias=b)


@lru_cache
def load(name: str) -> LinearModel | None:
    path = MODELS_DIR / f"{name}.json"
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    return LinearModel(
        name=raw["name"], classes=raw["classes"], weights=raw["weights"], bias=raw["bias"]
    )


def read_labelled(path: Path) -> list[tuple[str, str]]:
    """`label | text` lines; `#` comments and blank lines skipped. Returns (text, label)."""
    out: list[tuple[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#") or " | " not in line:
            continue
        label, text = line.split(" | ", 1)
        out.append((text.strip(), label.strip()))
    return out
