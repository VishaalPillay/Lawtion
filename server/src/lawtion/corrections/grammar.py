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
    (TaskOwner.lawyer, r"me|my\s+own|mine|lawyer|myself|i|junior|associate|us|our\s+office"),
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
    status = FieldStatus.inferred if pick.inferred else FieldStatus.ok
    draft.next_date = Extracted(
        value=pick.value,
        status=FieldStatus.ambiguous if pick.clash else status,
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


_WHO = "|".join(p for _, p in OWNER_WORDS)
_OWNER_INTENT = re.compile(
    r"\bowner\b|\b(?:re)?assign|\b(?:give|hand|move|switch)\b|"
    r"\b(?:change|make|set|put)\b[^.]*?\b(?:task|it|that|this|one)\b|"
    r"\b(?:task|that|this|it|one)\s+(?:\w+\s+)?(?:is|should\s+be|was)\s+(?:for|on|the|my)\b|"
    rf"\b(?:is|are|be)\s+(?:actually\s+|really\s+|now\s+)?(?:for|on)\s+(?:the\s+|my\s+|our\s+)?"
    rf"(?:{_WHO})\b|"
    r"'?s\s+(?:job|task|work)\b|\bmine\b|\bmy\s+(?:job|task|work)\b",
    _I,
)
# The new owner directly follows "to / for / on / as / is / be": "to the client", "is mine".
_OWNER_SLOT = re.compile(rf"\b(?:to|for|on|as|is|be)\s+(?:the\s+|my\s+|our\s+)?(?P<o>{_WHO})\b", _I)
_NOT_OWNER = re.compile(rf"\bnot\s+(?:for\s+|to\s+|on\s+)?(?:the\s+)?(?:{_WHO})\b", _I)
_POSSESSIVE = re.compile(
    r"\b(?P<w>(?:opposite\s+party|other\s+side|\w+))'?s\s+(?:job|task|work)\b|"
    r"\b(?P<m>mine|my\s+(?:job|task|work))\b",
    _I,
)
_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
}  # fmt: skip
_TASK_NUM = re.compile(
    r"\btask\s+(?:number\s+|no\.?\s*)?(?P<n>\d+|one|two|three|four|five)\b|"
    r"\b(?P<o>first|second|third|fourth|fifth|last)\s+(?:task|one)\b",
    _I,
)
_OWNER_FILLER = re.compile(
    r"\b(?:change|make|set|put|re-?assign|assign|give|hand|move|switch|the|owner|of|tasks?|"
    r"it|that|this|one|please|should|was|who|does|do|job|work|so|okay|ok|no|actually|really|"
    r"now|is|are|be|to|for|on|as|hmm|um|uh|chase|handle)\b",
    _I,
)
ASK_WHICH_TASK = "Which task? Say its number, like 'task 2 is for the client'."


def _which_task(draft: HearingDraft, utterance: str, head: str) -> int | None:
    num = _TASK_NUM.search(utterance)
    if num:
        word = (num.group("n") or num.group("o") or "").lower()
        i = len(draft.tasks) if word == "last" else int(_ORDINALS.get(word, word or 0))
        return i - 1 if 1 <= i <= len(draft.tasks) else None
    what = " ".join(_OWNER_FILLER.sub(" ", head).split())
    if len(what) >= 3:
        scored = sorted(
            (
                (
                    fuzz.partial_ratio(what.lower(), t.description.lower()),
                    fuzz.ratio(what.lower(), t.description.lower()),  # closer wording wins a tie
                    i,
                )
                for i, t in enumerate(draft.tasks)
            ),
            reverse=True,
        )
        best = scored[0]
        if best[0] >= 70 and (len(scored) == 1 or scored[1][:2] < best[:2]):
            return best[2]
    return 0 if len(draft.tasks) == 1 else None


def _set_owner(draft: HearingDraft, utterance: str) -> bool | None:
    """'change owner to client', 'the sale deed task is mine', 'task 2 is for them'.

    True if a task's owner changed, False if this isn't an owner change, None if it is one
    but which task is unclear (several tasks and nothing said to tell them apart).
    """
    if not draft.tasks or not _OWNER_INTENT.search(utterance):
        return False
    owner: TaskOwner | None = None
    head = ""
    said = _NOT_OWNER.sub(lambda m: " " * len(m.group()), utterance)  # "..., not them"
    slots = list(_OWNER_SLOT.finditer(said))
    if slots:
        owner = _owner_from(slots[-1].group("o"))
        head = said[: slots[-1].start()]
    if owner is None:
        poss = _POSSESSIVE.search(said)
        if poss:
            owner = TaskOwner.lawyer if poss.group("m") else _owner_from(poss.group("w"))
            head = said[: poss.start()]
    if owner is None:
        return False
    idx = _which_task(draft, utterance, head)
    if idx is None:
        return None
    draft.tasks[idx].owner = Extracted(
        value=owner, status=FieldStatus.ok, evidence=utterance.strip()
    )
    return True


def apply_correction(draft: HearingDraft, utterance: str, *, today: date) -> CorrectionResult:
    """Apply one spoken correction. Returns a copy; the input draft is not modified."""
    new = draft.model_copy(deep=True)
    changed: list[str] = []
    owner = False if _ADD_TASK.match(utterance) else _set_owner(new, utterance)
    if owner is None:
        return CorrectionResult(draft=draft, understood=False, message=ASK_WHICH_TASK)
    if owner or _remove_task(new, utterance):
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
