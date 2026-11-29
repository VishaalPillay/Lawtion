"""Grounding check: an LLM value that can't be traced to the transcript is not trusted.

The rule extractor is grounded by construction (its evidence is copied from the text).
LLM output gets checked here before it is merged. Anything that fails is kept but marked
`ambiguous` with a note, so the lawyer sees it and decides. Nothing is silently dropped
or silently trusted.
"""

from datetime import date

from rapidfuzz import fuzz

from lawtion.domain.schemas import Extracted, FieldStatus, HearingDraft
from lawtion.extraction.dates import find_dates

EVIDENCE_MIN = 90  # rapidfuzz partial_ratio; STT punctuation and casing differ slightly
UNGROUNDED = "Not found in what was said: check it."


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def evidence_in(evidence: str | None, transcript: str) -> bool:
    if not evidence:
        return False
    e, t = _norm(evidence), _norm(transcript)
    return e in t or fuzz.partial_ratio(e, t) >= EVIDENCE_MIN


def date_supported(value: date, evidence: str | None, transcript: str, today: date) -> bool:
    """The date must be one our own grammar can read out of the evidence (or transcript)."""
    for text in (evidence or "", transcript):
        if any(c.value == value for c in find_dates(text, today)):
            return True
    return False


def _mark[T](field: Extracted[T]) -> Extracted[T]:
    note = f"{field.note} {UNGROUNDED}" if field.note else UNGROUNDED
    return field.model_copy(update={"status": FieldStatus.ambiguous, "note": note})


def ground(draft: HearingDraft, *, today: date) -> HearingDraft:
    """Return a copy where every ungrounded value is flagged ambiguous."""
    d = draft.model_copy(deep=True)
    t = d.transcript
    for name in ("outcome", "next_purpose"):
        f = getattr(d, name)
        if f.value is not None and not evidence_in(f.evidence, t):
            setattr(d, name, _mark(f))
    nd = d.next_date
    if nd.value is not None and not (
        evidence_in(nd.evidence, t) and date_supported(nd.value, nd.evidence, t, today)
    ):
        d.next_date = _mark(nd)
        d.flags.append(f"AI suggested {nd.value:%d %b %Y} but it isn't in the transcript.")
    d.directions = [x if evidence_in(x.evidence, t) else _mark(x) for x in d.directions]
    for task in d.tasks:
        if not evidence_in(task.evidence or task.owner.evidence, t):
            task.owner = _mark(task.owner)
    return d
