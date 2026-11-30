"""Orchestrates the extraction steps. Stateless: never writes to the DB.

rules (always) -> trained classifiers (always, no key) -> LLM only if still unsure (and
only with a provider AND the workspace's AI consent) -> grounding -> merge -> case
matching. Any provider failure falls back to the rules + classifier result.
"""

from collections.abc import Sequence
from datetime import date
from typing import Literal

import structlog

from lawtion.domain.schemas import Extracted, ExtractRequest, HearingDraft, Outcome
from lawtion.extraction.combine import apply_ml
from lawtion.extraction.grounding import ground
from lawtion.extraction.llm import extract_llm
from lawtion.extraction.merge import merge
from lawtion.extraction.rules import extract_rules
from lawtion.matching import CaseRecord, match_case
from lawtion.providers.base import LlmProvider, ProviderError

log = structlog.get_logger()

LlmPolicy = Literal["when_unsure", "always"]


async def extract(
    req: ExtractRequest,
    *,
    cases: Sequence[CaseRecord] = (),
    llm: LlmProvider | None = None,
    ai_consent: bool = False,
    llm_policy: LlmPolicy = "when_unsure",
) -> HearingDraft:
    """`cases`: the workspace's cases, for matching (API layer loads them).
    `llm`: from `providers.factory.get_llm(settings)`; used only when `ai_consent` is true
    (DPDP: nothing reaches an AI provider without consent), and by default only when rules
    + classifiers left something missing or ambiguous. `"always"` is for benchmarking.
    """
    today = req.today or date.today()
    draft = extract_rules(req.transcript, today=today, language=req.input_language)
    draft, unsure = apply_ml(draft)

    if llm is not None and ai_consent and (unsure or llm_policy == "always"):
        try:
            ai = await extract_llm(
                req.transcript, today=today, language=req.input_language, llm=llm
            )
            rules_date = draft.next_date.value
            draft = merge(draft, ground(ai, today=today))
            _no_ai_date_when_disposed(draft, rules_date)
        except ProviderError as e:
            log.warning("llm_extraction_failed", provider=llm.name, error=str(e))  # no PII
            draft.flags.append("AI check unavailable right now: showing the rules result.")

    if cases or req.case_id:
        draft.case_match = match_case(req.transcript, cases, preselected=req.case_id)
    return draft


def _no_ai_date_when_disposed(draft: HearingDraft, rules_date: date | None) -> None:
    """A disposed case has no next hearing. A date only the AI found ("report to the police
    every Monday") is a condition, not a hearing: drop it rather than offer it."""
    if draft.outcome.value is not Outcome.disposed or rules_date is not None:
        return
    if draft.next_date.value is not None:
        said = draft.next_date.evidence
        draft.next_date = Extracted()
        draft.flags.append(
            f"Disposed, so no next hearing: the AI's date{f' ({said})' if said else ''} "
            "was left out. Add it if the court did fix one."
        )
