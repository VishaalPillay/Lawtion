"""Question: which fixed query it is (§9). A first set of English keyword rules, plus a slot
for the trained question-type model (§8.8). Asking for advice is always refused, and neither
the model nor the AI can turn an `advice` question into anything else.

## Dropping in the trained model (no engine change)

1. Make examples as (`route.model_input(analysis_view(transcript))`, label), labels from
   `LABELS` (every `QueryType`, `advice` and `unknown` included). Training and runtime must
   see exactly the same text.
2. `lawtion.extraction.classifier.train("question_type", examples, LABELS)`: the same
   plain-Python logistic regression as the intent, outcome and owner models.
3. Save `model.to_json(meta)` as `extraction/models/question_type.json`.

Same file format as the intent model (see `route.py`). `load_question_model()` picks it up on
first use; any other model only has to implement `predict_proba`. A file with the wrong labels
is ignored, with a warning. How the two combine (`query_type`):
- the advice rule fires → `advice`, whatever the model says;
- else the model's top type, when its probability is at least `MODEL_MIN_P`;
- else the keyword rules.
Until the file exists, the rules alone decide.

TODO: the name asked about as a span, periods ("this month"), task owners, date ranges,
Tamil and Hindi question words.
"""

import re
from dataclasses import dataclass
from datetime import date
from functools import cache
from typing import Protocol

import structlog

from lawtion.db.seed import court_day
from lawtion.domain.schemas import CaseEditField, Extracted, FieldStatus, QueryType, QuestionPlan
from lawtion.extraction import classifier
from lawtion.extraction.dates import find_dates
from lawtion.understand.normalise import AnalysisView
from lawtion.understand.route import model_input

log = structlog.get_logger()

LABELS = tuple(t.value for t in QueryType)
MODEL_NAME = "question_type"
MODEL_MIN_P = 0.6  # below this the keyword rules decide


class QuestionTypeClassifier(Protocol):
    def predict_proba(self, text: str) -> dict[str, float]:
        """Probability of each of `LABELS` for `route.model_input(view)`. Sums to 1."""
        ...


@dataclass(frozen=True)
class LinearQuestionTypeClassifier:
    model: classifier.LinearModel

    def predict_proba(self, text: str) -> dict[str, float]:
        return self.model.proba(text)


@cache
def load_question_model() -> QuestionTypeClassifier | None:
    model = classifier.load(MODEL_NAME)
    if model is None:
        return None
    if set(model.classes) != set(LABELS):
        log.warning("question_model_ignored", reason="labels differ", labels=model.classes)
        return None
    return LinearQuestionTypeClassifier(model)


_I = re.IGNORECASE
# Checked in this order; the first hit wins.
_TYPES: list[tuple[QueryType, re.Pattern[str]]] = [
    (
        QueryType.advice,
        re.compile(
            r"\b(?:should\s+(?:i|we|my\s+client)|what\s+(?:should|can|could)\s+(?:i|we)\s+"
            r"(?:argue|say|plead|file|claim)|(?:what|how)\s+(?:to|do\s+i)\s+(?:argue|plead|win)|"
            r"will\s+(?:i|we|he|she|they|my\s+client|the\s+court|the\s+judge)\b[^.?]*\b(?:win|lose|"
            r"get|grant|allow|dismiss|convict|acquit)\w*|chances?|strategy|advi[cs]e|"
            r"do\s+you\s+think|likely|predict)\b"
            # The same ideas in Hindi and Tamil, in the Latin view and as typed: advice,
            # strategy, chances, "is it worth it", "what do you think", will we win / lose.
            # Not Tamil "vaayppu" (a court gives a "last chance") or a past "we won".
            r"|\b(?:salaah|salah|sujhaa?v|rananii?ti|ranneeti|sa[nm]bhaa?vanaa?|ummii?d|umee?d"
            r"|ph?aa?(?:ya|i)daa?|fayda|kyaa?\s+lag(?:a)?taa?\s+hai|(?:jii?t|jeet|haa?r)(?:enge|egaa?"
            r"|egii?|oge|ne\s+kii?\s+(?:umm?ii?d|umee?d|sanbhaavanaa|chance))"
            r"|aa?losanai|yosanai|viyuukam|(?:jey|jay|jei)(?:ikk|ipp)(?:umaa|omaa|alaamaa|a\s+mudiyumaa)"
            r"|(?:tor|thor|tot|thot)(?:pomaa|ppomaa|turuvomaa|thuruvomaa)"
            r"|n[ie]naikk?(?:ir|r)(?:iingka|eenga|iinga|iyaa))\b",
            _I,
        ),
    ),
    (QueryType.case_status, re.compile(r"\bwhat\s+happened\b|\bstatus\b", _I)),
    (QueryType.lapsed_cases, re.compile(r"\b(?:miss(?:ed)?|lapsed|passed)\b", _I)),
    (
        QueryType.tasks_due,
        re.compile(r"\btasks?\b|\b(?:need|have)\s+to\s+do\b|\bpending\s+work", _I),
    ),
    (QueryType.money_owed, re.compile(r"\bowe[sd]?\b|\bdues?\b|\bbalance\b|\bnot\s+paid\b", _I)),
    (QueryType.earnings, re.compile(r"\b(?:earn(?:ed|ings)?|received|collected|income)\b", _I)),
    # One detail of one case: "what is the fee for the Murugan case?", "which court is it in?",
    # "who is the other side's advocate?". Answered from that case's file.
    (
        QueryType.case_status,
        re.compile(
            r"\b(?:what|which|how\s+much|tell\s+me|give\s+me)\b[^?.]{0,60}\b(?:fees?|advance"
            r"|court|hall|case\s+(?:number|no)|advocate|lawyer|counsel)\b"
            r"|\bwho\s+is\s+(?:the\s+)?(?:other\s+side'?s?\s+|opposite\s+(?:party'?s?\s+)?"
            r"|opposing\s+(?:party'?s?\s+)?|their\s+)?(?:advocate|lawyer|counsel)\b",
            _I,
        ),
    ),
    (
        QueryType.next_date,
        re.compile(r"\bnext\s+(?:date|hearing|posting)\b|\bwhen\s+is\b|\bwhen'?s\b", _I),
    ),
    (
        QueryType.day_schedule,
        re.compile(
            r"\bdo\s+i\s+have\b|\blisted\b|\bschedule\b|\bcause\s*list\b|\bhearings?\b|\bcases?\b"
            r"|\b(?:today|tomorrow)\b",
            _I,
        ),
    ),
]
_TODAY = re.compile(r"\btoday\b|\binnaikku\b|\baaj\b", _I)
_TOMORROW = re.compile(r"(?<!after\s)\btomorrow\b|\bnaalai(?:kku)?\b", _I)


_ADVICE = _TYPES[0][1]
_CASE_DETAIL = next(p for t, p in _TYPES[1:] if t is QueryType.case_status and "fees" in p.pattern)
# Money across the diary, not one case's fee: "how much fee did I earn?", "who owes me fees?"
_ACROSS = re.compile(
    r"\b(?:owe[sd]?|dues?|earn(?:ed|ings)?|received|collected|income|pending|this\s+(?:month"
    r"|week|year))\b",
    _I,
)


def rule_query_type(view: AnalysisView) -> QueryType:
    return next((t for t, p in _TYPES if p.search(view.latin)), QueryType.unknown)


def query_type(view: AnalysisView, model: QuestionTypeClassifier | bool | None = True) -> QueryType:
    """The query type. `model=True` uses the shipped model if there is one; `None` or `False`
    means rules only; or pass any `QuestionTypeClassifier`."""
    if _ADVICE.search(view.latin):
        return QueryType.advice  # never overridden
    # One detail of one case ("which court is the Joseph case in?") is answered from its file,
    # whatever the model says: it read such questions as money owed, or even as advice.
    if _CASE_DETAIL.search(view.latin) and not _ACROSS.search(view.latin):
        return QueryType.case_status
    clf = load_question_model() if model is True else (model or None)
    if clf is not None:
        proba = clf.predict_proba(model_input(view))
        label, p = max(proba.items(), key=lambda kv: kv[1])
        if p >= MODEL_MIN_P and label in LABELS:
            return QueryType(label)
    return rule_query_type(view)


def _day(view: AnalysisView, today: date) -> Extracted[date]:
    """The day asked about. "Tomorrow" means the next court day (§9)."""
    if m := _TODAY.search(view.latin):
        return Extracted(value=today, status=FieldStatus.ok, evidence=m.group())
    if m := _TOMORROW.search(view.latin):
        # At the weekend court_day(today, 0) is already Monday: on a Sunday, "tomorrow" is
        # Monday, not Tuesday.
        day = court_day(today, 0 if today.weekday() >= 5 else 1)
        literal = (day - today).days == 1
        return Extracted(
            value=day,
            status=FieldStatus.ok if literal else FieldStatus.inferred,
            evidence=m.group(),
            note=None if literal else "The next court day: courts don't sit at weekends.",
        )
    if found := find_dates(view.original, today) or find_dates(view.latin, today):
        cand = found[0]
        status = FieldStatus.inferred if cand.inferred else FieldStatus.ok
        if cand.clash:  # "Monday or Tuesday?": answered for the first, flagged
            return Extracted(
                value=cand.value, status=FieldStatus.ambiguous, evidence=cand.text, note=cand.clash
            )
        return Extracted(value=cand.value, status=status, evidence=cand.text)
    return Extracted(value=today, status=FieldStatus.inferred, note="No day said: today.")


# The detail of a case asked about, in the order the words are checked.
_ASKED_ABOUT: list[tuple[CaseEditField, re.Pattern[str]]] = [
    (CaseEditField.advance, re.compile(r"\badvance\b", _I)),
    (CaseEditField.total_fee, re.compile(r"\b(?:total|fixed|whole)\s+fees?\b", _I)),
    (CaseEditField.appearance_fee, re.compile(r"\bfees?\b", _I)),
    (CaseEditField.case_number, re.compile(r"\bcase\s+(?:number|no)\b|\bcnr\b", _I)),
    (CaseEditField.court_hall, re.compile(r"\bhall\b", _I)),
    (CaseEditField.opposite_advocate, re.compile(r"\b(?:advocate|lawyer|counsel)\b", _I)),
    (CaseEditField.court_name, re.compile(r"\bcourt\b", _I)),
]


def asked_about(view: AnalysisView) -> CaseEditField | None:
    return next((f for f, rx in _ASKED_ABOUT if rx.search(view.latin)), None)


def plan(view: AnalysisView, today: date) -> QuestionPlan:
    kind = query_type(view)
    result = QuestionPlan(query_type=kind)
    if kind is QueryType.day_schedule:
        result.day = _day(view, today)
    # Kept whatever the type: the AI may turn the question into `case_status`.
    result.asked_about = asked_about(view)
    return result
