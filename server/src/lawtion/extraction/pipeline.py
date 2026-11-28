"""Orchestrates the extraction steps. Stateless: never writes to the DB."""

from datetime import date

from lawtion.domain.schemas import ExtractRequest, HearingDraft
from lawtion.extraction.rules import extract_rules


async def extract(req: ExtractRequest) -> HearingDraft:
    today = req.today or date.today()
    draft = extract_rules(req.transcript, today=today, language=req.input_language)
    # TODO(workstream B): LLM extraction when configured, then merge + grounding check.
    # TODO(workstream B): case matching (matching/) when req.case_id is not given.
    return draft
