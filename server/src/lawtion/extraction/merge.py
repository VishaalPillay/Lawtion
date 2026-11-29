"""Field-by-field merge of the rules draft and a (grounded) LLM draft.

- both agree            -> keep, status from rules (it has exact evidence)
- only one has a value  -> take it, with a note saying where it came from
- they disagree         -> rules value, status `ambiguous`, note naming both values
Tasks and directions are unioned; near-duplicates (same owner, similar text) collapse.
"""

from datetime import date
from enum import Enum

from rapidfuzz import fuzz

from lawtion.domain.schemas import (
    DraftTask,
    Extracted,
    ExtractionSource,
    FieldStatus,
    HearingDraft,
)

SAME_TEXT = 80  # token_set_ratio at which two task/direction texts are "the same"


def _fmt(v: object) -> str:
    if isinstance(v, date):
        return v.strftime("%a %d %b %Y")
    if isinstance(v, Enum):
        return str(v.value)
    return str(v)


def _same(a: object, b: object) -> bool:
    if isinstance(a, str) and isinstance(b, str):
        return fuzz.token_set_ratio(a.lower(), b.lower()) >= SAME_TEXT
    return a == b


def merge_field[T](
    rules: Extracted[T], llm: Extracted[T], name: str, flags: list[str]
) -> Extracted[T]:
    if llm.value is None:
        return rules
    if rules.value is None:
        note = "Found by AI only; the rules missed it."
        return llm.model_copy(update={"note": f"{llm.note} {note}" if llm.note else note})
    if _same(rules.value, llm.value):
        if llm.status is FieldStatus.ambiguous and rules.status is FieldStatus.ok:
            return rules
        return rules
    flags.append(f"Rules and AI disagree on {name.replace('_', ' ')}: pick one.")
    return rules.model_copy(
        update={
            "status": FieldStatus.ambiguous,
            "note": f"Rules heard {_fmt(rules.value)}; AI read {_fmt(llm.value)}.",
        }
    )


def _union_tasks(a: list[DraftTask], b: list[DraftTask]) -> list[DraftTask]:
    out = list(a)
    for t in b:
        if not any(
            t.owner.value == x.owner.value and _same(t.description, x.description) for x in out
        ):
            note = "Found by AI only."
            out.append(
                t.model_copy(
                    update={
                        "owner": t.owner.model_copy(
                            update={"note": f"{t.owner.note} {note}" if t.owner.note else note}
                        )
                    }
                )
            )
    return out


def _union_directions(a: list[Extracted[str]], b: list[Extracted[str]]) -> list[Extracted[str]]:
    out = list(a)
    for d in b:
        if not any(_same(d.value, x.value) for x in out):
            out.append(d)
    return out


def merge(rules: HearingDraft, llm: HearingDraft) -> HearingDraft:
    flags = list(rules.flags)
    merged = rules.model_copy(
        update={
            "outcome": merge_field(rules.outcome, llm.outcome, "outcome", flags),
            "next_date": merge_field(rules.next_date, llm.next_date, "next_date", flags),
            "next_purpose": merge_field(
                rules.next_purpose, llm.next_purpose, "next_purpose", flags
            ),
            "directions": _union_directions(rules.directions, llm.directions),
            "tasks": _union_tasks(rules.tasks, llm.tasks),
            "extraction_source": ExtractionSource.merged,
        }
    )
    # Rules flags about values the AI then supplied are stale.
    if merged.next_date.value is not None:
        flags = [f for f in flags if not f.startswith("Next date not found")]
    if merged.outcome.value is not None:
        flags = [f for f in flags if not f.startswith("Outcome not recognised")]
    merged.flags = list(dict.fromkeys([*flags, *llm.flags]))
    return merged
