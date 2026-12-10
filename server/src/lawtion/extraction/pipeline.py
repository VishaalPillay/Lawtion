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


AI_UNAVAILABLE = "AI check unavailable right now: showing the rules result."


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
    draft, unsure = extract_without_ai(req, today=today)

    if llm is not None and ai_consent and (unsure or llm_policy == "always"):
        draft = await refine_with_ai(draft, req, today=today, llm=llm)

    if cases or req.case_id:
        draft.case_match = match_case(req.transcript, cases, preselected=req.case_id)
    return draft


def extract_without_ai(req: ExtractRequest, *, today: date) -> tuple[HearingDraft, bool]:
    """Rules, then the trained classifiers. True when something is still unsure."""
    return apply_ml(extract_rules(req.transcript, today=today, language=req.input_language))


async def refine_with_ai(
    draft: HearingDraft, req: ExtractRequest, *, today: date, llm: LlmProvider
) -> HearingDraft:
    """The LLM's reading merged into `draft` (a new object; `draft` is not changed). The
    caller has already checked the workspace's consent."""
    try:
        ai = await extract_llm(req.transcript, today=today, language=req.input_language, llm=llm)
    except ProviderError as e:
        log.warning("llm_extraction_failed", provider=llm.name, error=str(e))  # no PII
        failed = draft.model_copy(deep=True)
        failed.flags.append(AI_UNAVAILABLE)
        return failed
    return combine_ai(draft, ai, today=today)


def combine_ai(draft: HearingDraft, ai: HearingDraft, *, today: date) -> HearingDraft:
    """Ground what the AI said in the transcript, then merge it field by field."""
    rules_date = draft.next_date.value
    merged = merge(draft, ground(ai, today=today))
    _no_ai_date_when_disposed(merged, rules_date)
    return merged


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
