"""Rule grammar for spoken corrections to a draft.

Each correction is the lawyer's own words, so changed values carry the utterance as their
evidence and status `ok` (or `inferred` when a year still had to be assumed).
"""

import re
from datetime import date

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from lawtion.domain.schemas import (
    DraftTask,
    Extracted,
    FieldStatus,
    HearingDraft,
    Outcome,
    TaskOwner,
)
from lawtion.extraction.dates import find_dates
from lawtion.extraction.rules import extract_tasks

_I = re.IGNORECASE

OUTCOME_WORDS: list[tuple[Outcome, str]] = [
    (Outcome.disposed, r"disposed|dismissed|closed|settled|decreed|withdrawn"),
    (Outcome.order_reserved, r"reserved|orders?\s+reserved|for\s+orders|for\s+judgment"),
    (Outcome.heard, r"heard|part[\s-]?heard"),
    (Outcome.adjourned, r"adjourned|posted|stood\s+over"),
]
OWNER_WORDS: list[tuple[TaskOwner, str]] = [
    (TaskOwner.opposite_party, r"opposite\s+party|other\s+side|respondent|defendant|them"),
    (TaskOwner.client, r"client|petitioner|him|her"),
    (TaskOwner.lawyer, r"me|my\s+own|mine|lawyer|myself|i"),
]

_DATE_INTENT = re.compile(
    r"\b(?:date|posted|adjourned|next\s+hearing|make\s+it|change\s+it|not\s+the|it'?s|it\s+is)\b",
    _I,
)
_NO_DATE = re.compile(r"\b(?:no|remove|clear|delete)\s+(?:the\s+)?(?:next\s+)?date\b", _I)
_OUTCOME = re.compile(
    r"\b(?:outcome|result|status|it\s+was|it\s+is|mark\s+(?:it\s+)?(?:as\s+)?|change\s+(?:it\s+)?to)\b",
    _I,
)
_PURPOSE = re.compile(
    r"\bpurpose\s+(?:is|to|should\s+be|as)\s+(?P<p>[^.]+)|\b(?:posted|adjourned)\s+for\s+(?P<q>[^.]+)",
    _I,
)
_ADD_TASK = re.compile(r"^\s*(?:also\s+)?add\s+(?:a\s+)?task\b(?P<rest>.*)$", _I)
_REMOVE_TASK = re.compile(
    r"\b(?:remove|delete|drop|cancel)\s+(?:the\s+)?(?P<what>.+?)\s*task\b|"
    r"\b(?:remove|delete|drop)\s+task\s+(?:number\s+)?(?P<num>\d+)",
    _I,
)


class CorrectionResult(BaseModel):
    draft: HearingDraft
    changed: list[str] = Field(default_factory=list, description="Field names that changed.")
    understood: bool = True
    message: str | None = Field(default=None, description="Shown to the lawyer if not understood.")


def _owner_from(text: str) -> TaskOwner | None:
    for owner, pat in OWNER_WORDS:
        if re.search(rf"\b(?:{pat})\b", text, _I):
            return owner
    return None


def _set_date(draft: HearingDraft, utterance: str, today: date) -> bool:
    if _NO_DATE.search(utterance):
        draft.next_date = Extracted(status=FieldStatus.missing)
        return True
    cands = [c for c in find_dates(utterance, today) if c.value > today]
    if not cands or not _DATE_INTENT.search(utterance):
        return False
    pick = cands[-1]  # "not the 14th, the 15th" -> the last date said is the new one
    draft.next_date = Extracted(
        value=pick.value,
        status=FieldStatus.inferred if pick.inferred else FieldStatus.ok,
        evidence=utterance.strip(),
        note=" ".join(pick.notes) or "Changed by the lawyer.",
    )
    return True


def _set_outcome(draft: HearingDraft, utterance: str) -> bool:
    if not _OUTCOME.search(utterance) and len(utterance.split()) > 3:
        return False
    for outcome, pat in OUTCOME_WORDS:
        if re.search(rf"\b(?:{pat})\b", utterance, _I):
            if draft.outcome.value is outcome and draft.outcome.status is FieldStatus.ok:
                return False
            draft.outcome = Extracted(
                value=outcome, status=FieldStatus.ok, evidence=utterance.strip()
            )
            return True
    return False


def _set_purpose(draft: HearingDraft, utterance: str) -> bool:
    m = _PURPOSE.search(utterance)
    if not m:
        return False
    p = (m.group("p") or m.group("q") or "").strip(" .")
    if not p:
        return False
    draft.next_purpose = Extracted(
        value=p[:1].upper() + p[1:], status=FieldStatus.ok, evidence=utterance.strip()
    )
    return True


def _add_tasks(draft: HearingDraft, utterance: str) -> bool:
    m = _ADD_TASK.match(utterance)
    if m:
        rest = m.group("rest").strip(" :,-.")
        owner_m = re.match(
            r"^(?:for|to)\s+(?:the\s+)?(?P<o>[\w\s]+?)\s*[:,-]\s*(?P<d>.+)$", rest, _I
        )
        owner = _owner_from(owner_m.group("o")) if owner_m else None
        desc = owner_m.group("d") if owner_m else rest
        if not desc:
            return False
        draft.tasks.append(
            DraftTask(
                owner=Extracted(
                    value=owner or TaskOwner.lawyer,
                    status=FieldStatus.ok if owner else FieldStatus.inferred,
                    evidence=utterance.strip(),
                    note=None if owner else "No owner said: assumed you.",
                ),
                description=desc[:1].upper() + desc[1:],
                evidence=utterance.strip(),
            )
        )
        return True
    new = extract_tasks(utterance, [])
    if not new:
        return False
    draft.tasks.extend(new)
    return True


def _remove_task(draft: HearingDraft, utterance: str) -> bool:
    m = _REMOVE_TASK.search(utterance)
    if not m or not draft.tasks:
        return False
    if m.group("num"):
        i = int(m.group("num")) - 1
        if 0 <= i < len(draft.tasks):
            draft.tasks.pop(i)
            return True
        return False
    what = m.group("what") or ""
    owner = _owner_from(what)
    scored = sorted(
        (
            (fuzz.token_set_ratio(what, t.description), i)
            for i, t in enumerate(draft.tasks)
            if owner is None or t.owner.value is owner
        ),
        reverse=True,
    )
    if not scored:
        return False
    best_score, idx = scored[0]
    if owner is None and best_score < 60:
        return False
    if owner is not None and len(scored) > 1 and best_score < 60:
        return False  # "remove the client task" but the client has two: ask instead
    draft.tasks.pop(idx)
    return True


def apply_correction(draft: HearingDraft, utterance: str, *, today: date) -> CorrectionResult:
    """Apply one spoken correction. Returns a copy; the input draft is not modified."""
    new = draft.model_copy(deep=True)
    changed: list[str] = []
    if _remove_task(new, utterance):
        changed.append("tasks")
    elif _ADD_TASK.match(utterance):
        if _add_tasks(new, utterance):
            changed.append("tasks")
    else:
        if _set_date(new, utterance, today):
            changed.append("next_date")
        if _set_purpose(new, utterance):
            changed.append("next_purpose")
        if "next_date" not in changed and _set_outcome(new, utterance):
            changed.append("outcome")
        if not changed and _add_tasks(new, utterance):
            changed.append("tasks")
    if not changed:
        return CorrectionResult(
            draft=draft,
            understood=False,
            message="Didn't catch which field to change. Tap the field to edit it.",
        )
    return CorrectionResult(draft=new, changed=changed)
