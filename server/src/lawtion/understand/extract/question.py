"""Question: which fixed query it is (§9). A first set of English keyword rules; the trained
question-type model comes later (§8.8). Asking for advice is always refused, and the AI is
never allowed to turn an `advice` question into anything else.

TODO: the name asked about as a span, periods ("this month"), task owners, date ranges,
Tamil and Hindi question words.
"""

import re
from datetime import date

from lawtion.db.seed import court_day
from lawtion.domain.schemas import Extracted, FieldStatus, QueryType, QuestionPlan
from lawtion.extraction.dates import find_dates
from lawtion.understand.normalise import AnalysisView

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
            r"do\s+you\s+think|likely|predict)\b",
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


def query_type(view: AnalysisView) -> QueryType:
    return next((t for t, p in _TYPES if p.search(view.latin)), QueryType.unknown)


def _day(view: AnalysisView, today: date) -> Extracted[date]:
    """The day asked about. "Tomorrow" means the next court day (§9)."""
    if m := _TODAY.search(view.latin):
        return Extracted(value=today, status=FieldStatus.ok, evidence=m.group())
    if m := _TOMORROW.search(view.latin):
        day = court_day(today, 1)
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
        return Extracted(value=cand.value, status=status, evidence=cand.text)
    return Extracted(value=today, status=FieldStatus.inferred, note="No day said: today.")


def plan(view: AnalysisView, today: date) -> QuestionPlan:
    kind = query_type(view)
    result = QuestionPlan(query_type=kind)
    if kind is QueryType.day_schedule:
        result.day = _day(view, today)
    return result
