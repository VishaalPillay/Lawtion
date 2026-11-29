"""Stateless understanding endpoints. Nothing here writes to the database."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from lawtion.api.deps import OptionalWorkspace
from lawtion.config import Settings, get_settings
from lawtion.corrections import CorrectionResult, apply_correction
from lawtion.domain.schemas import CorrectRequest, ExtractRequest, HearingDraft
from lawtion.extraction.pipeline import extract
from lawtion.matching import CaseRecord
from lawtion.providers.factory import get_llm

router = APIRouter(prefix="/drafts", tags=["drafts"])


@router.post("/extract")
async def extract_draft(
    req: ExtractRequest,
    workspace: OptionalWorkspace,
    settings: Annotated[Settings, Depends(get_settings)],
) -> HearingDraft:
    """Transcript -> HearingDraft (fields + flags + case match). Not persisted.

    Works without a session (typing before a demo session exists): rules only, no matching.
    With a session, the workspace's cases are matched, and the LLM runs only if a provider is
    configured AND the workspace has given AI consent.
    """
    cases = (
        [
            CaseRecord(
                id=c.id,
                title=c.title,
                petitioner=c.petitioner,
                respondent=c.respondent,
                case_number=c.case_number,
            )
            for c in workspace.cases.values()
        ]
        if workspace
        else []
    )
    return await extract(
        req,
        cases=cases,
        llm=get_llm(settings),
        ai_consent=workspace.ai_consent if workspace else False,
    )


@router.post("/correct")
async def correct_draft(req: CorrectRequest) -> CorrectionResult:
    """Apply one spoken correction ("change the date to 15 January") to a draft. Not persisted.

    If nothing was understood, `understood` is false and the draft comes back unchanged.
    """
    return apply_correction(req.draft, req.utterance, today=req.today or date.today())
