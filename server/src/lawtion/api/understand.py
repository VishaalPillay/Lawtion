"""The one mic (ARCHITECTURE §8.1): a transcript -> which of four things was meant, with
the card or answer for it. Stateless: nothing here writes to the database.

Contract only for now: the engine behind it (`lawtion/understand/`) comes next, so every
request is answered `unclear` with a flag saying so. Nothing is read from the words.
"""

from fastapi import APIRouter

from lawtion.api.deps import OptionalWorkspace
from lawtion.domain.schemas import Intent, UnderstandRequest, UnderstandResult

router = APIRouter(tags=["understand"])

NOT_BUILT = "Understanding isn't built yet: nothing was read from what you said."


@router.post("/understand")
async def understand(req: UnderstandRequest, workspace: OptionalWorkspace) -> UnderstandResult:
    """Transcript -> UnderstandResult. Works without a session, like /api/drafts/extract."""
    return UnderstandResult(intent=Intent.unclear, confidence=0.0, flags=[NOT_BUILT])
