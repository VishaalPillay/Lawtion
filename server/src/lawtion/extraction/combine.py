"""Rules + trained classifiers, field by field. Decides whether the LLM is worth asking.

Per field:
- rules and model agree                       -> keep the rules value (it has exact evidence)
- they disagree and the model is confident    -> keep the rules value, mark it `ambiguous`
- rules found nothing, model fairly confident -> take the model's value as `inferred`,
                                                 with the sentence it came from as evidence
- otherwise                                   -> leave it to the lawyer (and the LLM, if any)
Dates are never touched here: a classifier can't produce a grounded date.

`apply_ml()` also returns `unsure`: True when something is still missing or ambiguous.
The pipeline calls the LLM only then, so most updates never leave the server.
"""

import re
from dataclasses import dataclass

from lawtion.domain.schemas import (
    DraftTask,
    Extracted,
    FieldStatus,
    HearingDraft,
    Outcome,
    TaskOwner,
)
from lawtion.extraction.classifier import _MODAL as MODAL  # pyright: ignore[reportPrivateUsage]
from lawtion.extraction.classifier import _NEG as NEG  # pyright: ignore[reportPrivateUsage]
from lawtion.extraction.classifier import LinearModel, load
from lawtion.extraction.rules import split_clauses, split_sentences

OUTCOME_FILL_AT = 0.60  # rules found no outcome: accept the model's from here
OVERRULE_AT = 0.85  # model disagrees with the rules this confidently -> ask the lawyer
NEW_TASK_AT = 0.85  # rules saw no task in a clause, model does -> add it as inferred

NONE = "none"

# A task the rules didn't see is only added when the clause could be a duty at all. The model
# is confidently wrong on these (eval fixtures 005, 012, 022), so they are ruled out up front:
CASE_TITLE = re.compile(r"\b(?:versus|vs?\.?)\s", re.IGNORECASE)  # "Priya versus Dinesh, ..."
TODAY = re.compile(r"\btoday\b", re.IGNORECASE)


def could_be_task(clause: str) -> bool:
    """False for a case title, a negated statement ("I did not note the date") and news of
    the day with no duty word ("Advocates boycott today")."""
    text = clause.lower()
    if CASE_TITLE.search(text) or NEG.search(text):
        return False
    return not (TODAY.search(text) and not MODAL.search(text))


@dataclass(frozen=True)
class Decision:
    value: str | None  # final label (or None)
    status: FieldStatus
    note: str | None = None


def decide_outcome(rules: str | None, ml: str, p: float) -> Decision:
    if rules is not None:
        if ml == rules or p < OVERRULE_AT:
            return Decision(rules, FieldStatus.ok)
        return Decision(
            rules,
            FieldStatus.ambiguous,
            f"Rules read {rules.replace('_', ' ')}; the trained model reads "
            f"{ml.replace('_', ' ')} ({p:.0%}).",
        )
    if p >= OUTCOME_FILL_AT:
        return Decision(ml, FieldStatus.inferred, f"From the trained model ({p:.0%} sure).")
    return Decision(None, FieldStatus.missing)


def decide_owner(rules: str | None, ml: str, p: float) -> Decision:
    """`rules` is None when the rules saw no task in the clause."""
    if rules is not None:
        if ml == rules or p < OVERRULE_AT:
            return Decision(rules, FieldStatus.ok)
        other = "not a task" if ml == NONE else ml.replace("_", " ")
        return Decision(
            rules,
            FieldStatus.ambiguous,
            f"The trained model reads this as {other} ({p:.0%}): check who has to do it.",
        )
    if ml != NONE and p >= NEW_TASK_AT:
        return Decision(ml, FieldStatus.inferred, f"Found by the trained model ({p:.0%} sure).")
    return Decision(None, FieldStatus.missing)


def _models() -> tuple[LinearModel | None, LinearModel | None]:
    return load("outcome"), load("task_owner")


def apply_ml(draft: HearingDraft) -> tuple[HearingDraft, bool]:
    """Return (draft with model checks applied, unsure). No-op without model files."""
    outcome_model, owner_model = _models()
    d = draft.model_copy(deep=True)
    text = " ".join(d.transcript.split())
    sentences = split_sentences(text)
    flags = list(d.flags)

    if outcome_model and sentences:
        label, p = outcome_model.predict(text)
        dec = decide_outcome(d.outcome.value.value if d.outcome.value else None, label, p)
        if dec.status is FieldStatus.inferred and dec.value:
            # Evidence: the sentence the model is most sure about for this label.
            best = max(sentences, key=lambda s: outcome_model.proba(s.text)[label])
            d.outcome = Extracted[Outcome](
                value=Outcome(dec.value), status=dec.status, evidence=best.text, note=dec.note
            )
            flags = [f for f in flags if not f.startswith("Outcome not recognised")]
            flags.append("Outcome read by the trained model: check it.")
        elif dec.status is FieldStatus.ambiguous and d.outcome.status is FieldStatus.ok:
            d.outcome = d.outcome.model_copy(update={"status": dec.status, "note": dec.note})
            flags.append("Rules and the trained model disagree on the outcome: pick one.")

    if owner_model:
        by_evidence = {t.evidence: t for t in d.tasks if t.evidence}
        for sentence in sentences:
            for clause in split_clauses(sentence):
                label, p = owner_model.predict(clause.text)
                task = by_evidence.get(clause.text)
                if task is not None:
                    if task.owner.status is not FieldStatus.ok or task.owner.value is None:
                        continue  # implied or already flagged: leave it
                    dec = decide_owner(task.owner.value.value, label, p)
                    if dec.status is FieldStatus.ambiguous:
                        task.owner = task.owner.model_copy(
                            update={"status": dec.status, "note": dec.note}
                        )
                    continue
                status_spans = [e for e in (d.outcome.evidence, d.next_date.evidence) if e]
                if any(e in clause.text for e in status_spans) or any(
                    clause.text in (t.evidence or "") for t in d.tasks
                ):
                    continue  # the "adjourned to 14th" sentence is news, not a task
                if not could_be_task(clause.text):
                    continue
                dec = decide_owner(None, label, p)
                if dec.status is FieldStatus.inferred and dec.value:
                    desc = clause.text.rstrip(" .")
                    d.tasks.append(
                        DraftTask(
                            owner=Extracted[TaskOwner](
                                value=TaskOwner(dec.value),
                                status=dec.status,
                                evidence=clause.text,
                                note=dec.note,
                            ),
                            description=desc[:1].upper() + desc[1:],
                            evidence=clause.text,
                        )
                    )

    d.flags = list(dict.fromkeys(flags))
    unsure = (
        d.outcome.status is not FieldStatus.ok
        or (
            d.next_date.status in {FieldStatus.missing, FieldStatus.ambiguous}
            and d.outcome.value not in {Outcome.disposed, Outcome.order_reserved}
        )
        or any(t.owner.status is not FieldStatus.ok for t in d.tasks)
    )
    return d, unsure
