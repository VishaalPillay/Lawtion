"""Stage 4 (§8.7): which of the lawyer's cases was meant. Wraps `matching/cases.py` over the
cached context.

TODO (§8.6): the shared name normaliser and phonetic keys, on the Latin view; a small prior
for today's listed cases.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.domain.schemas import CaseMatch, CaseMatchStatus
from lawtion.matching import match_case
from lawtion.understand.context import ContextCache, cache


async def match_workspace(
    text: str,
    *,
    session: AsyncSession | None,
    workspace_id: UUID | None,
    preselected: UUID | None = None,
    contexts: ContextCache = cache,
) -> CaseMatch:
    """A confident match, candidates to pick from, or none. When the cached context gives no
    confident case, it is reloaded once and matched again (D53): the case may have been
    saved on another instance."""
    if preselected is not None or session is None or workspace_id is None:
        return match_case(text, [], preselected)
    context, cached = await contexts.get(session, workspace_id)
    found = match_case(text, context.records)
    if found.status is not CaseMatchStatus.matched and cached:
        context, _ = await contexts.get(session, workspace_id, fresh=True)
        found = match_case(text, context.records)
    return found
