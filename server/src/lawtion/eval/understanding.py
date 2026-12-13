"""Scores what the one mic understood against hand-written lines (ARCHITECTURE §19). No gates
yet.

Each line goes through the same engine as `POST /api/understand`, with no diary (so nothing is
matched or answered) and, with `--ai`, the same live LLM budget. A field the line doesn't
list must stay empty for parties, names, phone numbers, amounts and dates: filling one counts
against "nothing invented".
"""

import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pydantic import BaseModel

from lawtion.domain.schemas import (
    Extracted,
    InputLanguage,
    Intent,
    NewCaseDraft,
    PaymentDraft,
    QueryType,
    UnderstandRequest,
    UnderstandResult,
)
from lawtion.eval.lines import IntakeLine, IntentLine, Line, PaymentLine, QuestionLine
from lawtion.extraction.pipeline import AI_UNAVAILABLE
from lawtion.providers.base import LlmProvider, ProviderError
from lawtion.understand import engine
from lawtion.understand.route import Thresholds, load_intent_model


@dataclass(frozen=True)
class Check:
    line: str
    lang: InputLanguage
    metric: str
    ok: bool
    detail: str = ""  # what went wrong
    headline: bool = True  # counts in the per-language rows


@dataclass
class Run:
    checks: list[Check] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)
    without_ai: int = 0  # lines where the AI was wanted and didn't answer

    @property
    def p95_ms(self) -> float:
        ordered = sorted(self.latencies_ms)
        return ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))] if ordered else 0.0


class CountingLlm:
    """Counts calls and failures, so a wrong key doesn't read as "the AI adds nothing"."""

    def __init__(self, llm: LlmProvider) -> None:
        self._llm = llm
        self.name, self.model = llm.name, llm.model
        self.calls = 0
        self.failures: Counter[str] = Counter()  # messages hold error types, never words

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, object],
        name: str = "hearing_extraction",
        strict: bool = False,
    ) -> str:
        self.calls += 1
        try:
            return await self._llm.complete_json(
                system=system, user=user, schema=schema, name=name, strict=strict
            )
        except ProviderError as e:
            self.failures[str(e)] += 1
            raise

    def summary(self) -> str:
        why = "".join(f"; {count} x {message}" for message, count in self.failures.items())
        return f"AI calls: {self.calls}, failed: {sum(self.failures.values())}{why}"


# --- Comparing --------------------------------------------------------------------------


def words(text: str) -> str:
    """Letters, vowel signs and digits only, in any script; "Selvi's" reads as "selvi"."""
    text = text.casefold().replace("’s", "").replace("'s", "")  # noqa: RUF001
    kept = (c if unicodedata.category(c)[0] in "LMN" else " " for c in text)
    return " ".join("".join(kept).split())


_RUPEES = {"appearance_fee", "total_fee", "advance", "amount"}
_NAMES = {
    "client_name",
    "petitioner",
    "respondent",
    "court_name",
    "court_hall",
    "case_number",
    "name",
    "category",
    "opposite_advocate",
}
# Filling one of these when the line didn't say it is inventing.
_NEVER_INVENTED = (
    _RUPEES
    | (_NAMES - {"court_name", "court_hall", "category"})  # checked only where a line lists them
    | {"client_phone", "next_date", "occurred_on", "advance_status"}
    | {"opposite_party_phone", "opposite_advocate_phone"}
)


def _matches(name: str, want: Any, got: Any) -> bool:
    if got is None:
        return False
    if name in _RUPEES:
        return got == want * 100  # the draft holds paise
    if name == "allegations":
        return set(got) == set(want)
    if name in _NAMES:
        accepted = [want] if isinstance(want, str) else want
        return words(str(got)) in {words(w) for w in accepted}
    return got == want


def _shown(value: object) -> str:
    return value.isoformat() if isinstance(value, date) else str(value)


# --- Scoring one line -------------------------------------------------------------------

Getter = Callable[[Any], Extracted[Any]]

_INTAKE: dict[str, Getter] = {
    "client_name": lambda d: d.client_name,
    "petitioner": lambda d: d.petitioner,
    "respondent": lambda d: d.respondent,
    "client_phone": lambda d: d.client_phone,
    "case_type": lambda d: d.case_type,
    "our_side": lambda d: d.our_side,
    "client_language": lambda d: d.client_language,
    "court_name": lambda d: d.court_name,
    "court_hall": lambda d: d.court_hall,
    "case_number": lambda d: d.case_number,
    "category": lambda d: d.category,
    "next_date": lambda d: d.next_date,
    "appearance_fee": lambda d: d.fee.appearance_fee_paise,
    "total_fee": lambda d: d.fee.total_paise,
    "advance": lambda d: d.advance_paise,
    "advance_status": lambda d: d.advance_status,
    "opposite_party_phone": lambda d: d.opposite_party_phone,
    "opposite_advocate": lambda d: d.opposite_advocate,
    "opposite_advocate_phone": lambda d: d.opposite_advocate_phone,
    "allegations": lambda d: d.allegations,
}
_PAYMENT: dict[str, Getter] = {
    "client_name": lambda d: d.client_name,
    "amount": lambda d: d.amount_paise,
    "method": lambda d: d.method,
    "occurred_on": lambda d: d.occurred_on,
}
_QUESTION: dict[str, Getter] = {"name": lambda d: d.name, "day": lambda d: d.day}


def _fields(
    line: Line,
    expected: BaseModel,
    getters: dict[str, Getter],
    card: object,
    *,
    defaults: dict[str, object] | None = None,
) -> list[Check]:
    """`card` None (the wrong card was shown): every expected field counts as missed."""
    checks: list[Check] = []
    invented: list[str] = []
    for name, get in getters.items():
        want = getattr(expected, name)
        got = get(card).value if card is not None else None
        if want is not None:
            ok = _matches(name, want, got)
            detail = "left empty" if got is None else f"got {_shown(got)}, expected {_shown(want)}"
            checks.append(Check(line.id, line.lang, name, ok, "" if ok else detail))
        elif name in _NEVER_INVENTED and got is not None and got != (defaults or {}).get(name):
            invented.append(f"{name}={_shown(got)}")
    checks.append(
        Check(
            line.id,
            line.lang,
            "nothing invented",
            not invented,
            ", ".join(invented),
            headline=False,
        )
    )
    return checks


def _card(result: UnderstandResult, intent: Intent) -> NewCaseDraft | PaymentDraft | None:
    """The card for `intent`: shown, or behind one of the two "which did you mean?" buttons."""
    shown = result.new_case if intent is Intent.new_case else result.payment
    if shown is not None:
        return shown
    for choice in result.choices:
        if choice.intent is intent and isinstance(choice.draft, NewCaseDraft | PaymentDraft):
            return choice.draft
    return None


def _right_card(line: Line, want: Intent, got: Intent) -> Check:
    detail = "" if got is want else f"read as {got.value}"
    return Check(line.id, line.lang, "right card", got is want, detail, headline=False)


def score(line: Line, result: UnderstandResult) -> list[Check]:
    got = result.intent
    if isinstance(line, IntentLine):
        want = line.intent
        wrong = "" if got is want else f"expected {want.value}, read as {got.value}"

        def check(metric: str, ok: bool, *, headline: bool = False) -> Check:
            return Check(line.id, line.lang, metric, ok, "" if ok else wrong, headline=headline)

        return [
            check("intent", got is want, headline=True),
            check("no wrong card", got in (want, Intent.unclear)),
            check("didn't need to ask", got is want or got is not Intent.unclear),
        ]
    if isinstance(line, IntakeLine):
        card = _card(result, Intent.new_case)
        return [
            _right_card(line, Intent.new_case, got),
            *_fields(line, line.expected, _INTAKE, card),
        ]
    if isinstance(line, PaymentLine):
        card = _card(result, Intent.payment)
        return [
            _right_card(line, Intent.payment, got),
            # With no day said, "today" is the design's default, not an invention.
            *_fields(line, line.expected, _PAYMENT, card, defaults={"occurred_on": line.today}),
        ]
    assert isinstance(line, QuestionLine)
    plan = result.question
    kind = plan.query_type if plan else None
    wanted = line.expected.query_type
    detail = f"expected {wanted.value}, got {kind.value if kind else f'a {got.value} card'}"
    checks = [
        _right_card(line, Intent.question, got),
        Check(line.id, line.lang, "type", kind is wanted, "" if kind is wanted else detail),
    ]
    if wanted is QueryType.advice:
        refused = kind is QueryType.advice
        checks.append(
            Check(
                line.id,
                line.lang,
                "advice refused",
                refused,
                "" if refused else detail,
                headline=False,
            )
        )
    return checks + _fields(line, line.expected, _QUESTION, plan, defaults={"day": line.today})


# --- Running a set ----------------------------------------------------------------------


async def run(
    lines: Sequence[Line], *, llm: LlmProvider | None, thresholds: Thresholds | None = None
) -> Run:
    """Rules and local models alone when `llm` is None."""
    env = engine.Env(
        llm=llm,
        ai_consent=llm is not None,  # eval lines are fictional
        model=load_intent_model(),
        thresholds=thresholds or Thresholds(),
    )
    out = Run()
    for line in lines:
        request = UnderstandRequest(
            transcript=line.text, input_language=line.lang, today=line.today
        )
        start = time.perf_counter()
        result = await engine.understand(request, env)
        out.latencies_ms.append((time.perf_counter() - start) * 1000)
        out.without_ai += AI_UNAVAILABLE in result.flags
        out.checks += score(line, result)
    return out


# --- Report -----------------------------------------------------------------------------

_ORDER = list(
    dict.fromkeys(
        [
            "intent",
            "no wrong card",
            "didn't need to ask",
            "right card",
            "type",
            *_INTAKE,
            *_PAYMENT,
            *_QUESTION,
            "advice refused",
            "nothing invented",
        ]
    )
)


def _failures(checks: Sequence[Check]) -> list[str]:
    """One row per line of the set; checks that failed the same way are named together."""
    found: dict[str, dict[str, list[str]]] = {}
    for c in checks:
        if not c.ok:
            found.setdefault(c.line, {}).setdefault(c.detail, []).append(c.metric)
    return [
        f"  - {line}: " + "; ".join(f"{', '.join(m)} ({detail})" for detail, m in details.items())
        for line, details in found.items()
    ]


def _pct(checks: Sequence[Check]) -> str:
    if not checks:
        return "-"
    ok = sum(c.ok for c in checks)
    return f"{ok}/{len(checks)} ({100 * ok / len(checks):.0f}%)"


def _row(label: str, values: Sequence[str]) -> str:
    return f"  {label:<22}" + "".join(f"{v:<16}" for v in values).rstrip()


def report(name: str, count: int, rules: Run, ai: Run | None = None) -> str:
    runs = [rules] if ai is None else [rules, ai]
    metrics = sorted({c.metric for c in rules.checks}, key=_ORDER.index)
    out = [f"LAWTION {name} eval: {count} lines, no gates yet"]
    out.append(_row("", ["rules"] if ai is None else ["rules", "rules + LLM"]))
    out += [_row(m, [_pct([c for c in r.checks if c.metric == m]) for r in runs]) for m in metrics]
    out.append("  by input language")
    for lang in InputLanguage:
        per_run = [[c for c in r.checks if c.lang is lang and c.headline] for r in runs]
        if any(per_run):
            out.append(_row(f"  {lang.value}", [_pct(c) for c in per_run]))
    out.append(_row("latency p95", [f"{r.p95_ms:.0f} ms" for r in runs]))

    if failed := _failures(runs[-1].checks):
        out.append("\nFailures" + (" (rules + LLM):" if ai else ":"))
        out += failed
    if ai is not None:
        before = {(c.line, c.metric): c.ok for c in rules.checks}
        for title, now_ok in (("Fixed by the AI", True), ("Broken by the AI", False)):
            changed = [
                f"{c.line} ({c.metric})"
                for c in ai.checks
                if c.ok is now_ok and before.get((c.line, c.metric), now_ok) is not now_ok
            ]
            out.append(f"\n{title}: {', '.join(changed) if changed else 'nothing'}")
        if ai.without_ai:
            out.append(f"{ai.without_ai} lines got no answer from the AI and kept the rules result")
    return "\n".join(out)
