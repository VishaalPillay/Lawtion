"""LLM fallback for spoken corrections the rule grammar didn't understand.

The model only proposes a patch; it is checked like everything else:
- a new date must be readable by our own date grammar from the lawyer's utterance
  (or be exactly one of the dates it mentions), so a date is never invented
- outcome / owner must be one of our enums; text fields must come from the utterance
"""

import json
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ValidationError

from lawtion.corrections.grammar import CorrectionResult, apply_correction
from lawtion.domain.schemas import (
    DraftTask,
    Extracted,
    FieldStatus,
    HearingDraft,
    Outcome,
    TaskOwner,
)
from lawtion.extraction.dates import find_dates
from lawtion.extraction.grounding import evidence_in
from lawtion.providers.base import LlmProvider, ProviderError

SYSTEM = """A lawyer is correcting a draft court-diary entry by voice. Turn the correction into
ONE change. Fields: next_date (ISO yyyy-mm-dd), outcome (adjourned|heard|order_reserved|
disposed), next_purpose (short text), add_task (owner lawyer|client|opposite_party + short
English description), set_owner (1-based task_index + the new owner), remove_task (1-based
index; only when the lawyer asks to remove, drop or delete a task). Use only what the lawyer
said; if the correction is unclear, return field "none". Never give legal advice."""


class AiPatch(BaseModel):
    field: Literal[
        "next_date", "outcome", "next_purpose", "add_task", "set_owner", "remove_task", "none"
    ]
    next_date: date | None = None
    outcome: Literal["adjourned", "heard", "order_reserved", "disposed"] | None = None
    text: str | None = None
    owner: Literal["lawyer", "client", "opposite_party"] | None = None
    task_index: int | None = None


_ASKS_REMOVE = re.compile(
    r"\b(?:remove|delete|drop|cancel|strike|scratch|take\s+(?:out|off)|not\s+needed|no\s+need|"
    r"can\s+go|forget|get\s+rid|not\s+(?:filing|doing|needed))\b",
    re.IGNORECASE,
)
SCHEMA: dict[str, object] = AiPatch.model_json_schema()


def _describe(draft: HearingDraft) -> str:
    tasks = "\n".join(
        f"  {i}. [{t.owner.value.value if t.owner.value else '?'}] {t.description}"
        for i, t in enumerate(draft.tasks, start=1)
    )
    return (
        f"outcome: {draft.outcome.value.value if draft.outcome.value else 'missing'}\n"
        f"next_date: {draft.next_date.value or 'missing'}\n"
        f"next_purpose: {draft.next_purpose.value or 'missing'}\n"
        f"tasks:\n{tasks or '  (none)'}"
    )


def _apply(draft: HearingDraft, patch: AiPatch, utterance: str, today: date) -> list[str]:
    said = utterance.strip()
    if patch.field == "next_date" and patch.next_date:
        spoken = [c for c in find_dates(utterance, today) if c.names(patch.next_date)]
        if not spoken:
            return []  # the model's date isn't one the lawyer said: refuse it
        clash = spoken[0].clash  # "Monday or Tuesday": the lawyer picks, not the model
        status = FieldStatus.inferred if spoken[0].inferred else FieldStatus.ok
        draft.next_date = Extracted(
            value=patch.next_date,
            status=FieldStatus.ambiguous if clash else status,
            evidence=said,
            note=f"Changed by voice (AI-understood). {clash}"
            if clash
            else ("Changed by voice (AI-understood)."),
        )
        return ["next_date"]
    if patch.field == "outcome" and patch.outcome:
        draft.outcome = Extracted(
            value=Outcome(patch.outcome), status=FieldStatus.ok, evidence=said
        )
        return ["outcome"]
    if patch.field == "next_purpose" and patch.text and evidence_in(patch.text, utterance):
        draft.next_purpose = Extracted(value=patch.text, status=FieldStatus.ok, evidence=said)
        return ["next_purpose"]
    if patch.field == "add_task" and patch.text and patch.owner:
        draft.tasks.append(
            DraftTask(
                owner=Extracted(
                    value=TaskOwner(patch.owner),
                    status=FieldStatus.inferred,
                    evidence=said,
                    note="Added by voice (AI-understood): check it.",
                ),
                description=patch.text,
                evidence=said,
            )
        )
        return ["tasks"]
    if patch.field == "set_owner" and patch.task_index and patch.owner:
        i = patch.task_index - 1
        if 0 <= i < len(draft.tasks):
            draft.tasks[i].owner = Extracted(
                value=TaskOwner(patch.owner),
                status=FieldStatus.inferred,
                evidence=said,
                note="Owner changed by voice (AI-understood): check it.",
            )
            return ["tasks"]
    if patch.field == "remove_task" and patch.task_index and _ASKS_REMOVE.search(utterance):
        i = patch.task_index - 1
        if 0 <= i < len(draft.tasks):
            draft.tasks.pop(i)
            return ["tasks"]
    return []


async def correct(
    draft: HearingDraft,
    utterance: str,
    *,
    today: date,
    llm: LlmProvider | None = None,
    ai_consent: bool = False,
) -> CorrectionResult:
    """Rule grammar first; the LLM only if the rules didn't understand (and with consent)."""
    result = apply_correction(draft, utterance, today=today)
    if result.understood or llm is None or not ai_consent:
        return result
    user = (
        f"Today is {today.isoformat()}.\nCurrent draft:\n{_describe(draft)}\n\n"
        f"Correction: {utterance}"
    )
    try:
        patch = AiPatch.model_validate(
            json.loads(
                await llm.complete_json(
                    system=SYSTEM, user=user, schema=SCHEMA, name="voice_correction"
                )
            )
        )
    except (ProviderError, ValidationError, ValueError):
        return result
    new = draft.model_copy(deep=True)
    changed = _apply(new, patch, utterance, today)
    if not changed:
        return result
    return CorrectionResult(draft=new, changed=changed)
