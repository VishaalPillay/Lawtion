"""Stateless understanding endpoints. Nothing here writes to the database."""

from fastapi import APIRouter

from lawtion.domain.schemas import ExtractRequest, HearingDraft
from lawtion.extraction.pipeline import extract

router = APIRouter(prefix="/drafts", tags=["drafts"])


@router.post("/extract")
async def extract_draft(req: ExtractRequest) -> HearingDraft:
    """Transcript -> HearingDraft (fields + flags + case match). Not persisted."""
    return await extract(req)
