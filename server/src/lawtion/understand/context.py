"""Stage 0 (§8.7): what the engine knows about a workspace, cached in this process.

Matching and speech keyterms read the diary from here instead of querying it on every
request. An entry is dropped on every confirmed write in this process and after
`TTL_SECONDS`; a write on another instance is picked up by `match.match_workspace`, which
reloads once when it finds no confident case (D53).

Answers to questions do NOT come from here: `answer.py` always reads the database.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.db import queries
from lawtion.domain.schemas import CaseSummary
from lawtion.matching import CaseRecord

TTL_SECONDS = 600.0
MAX_WORKSPACES = 500  # demo workspaces come and go: never grow without bound


@dataclass(frozen=True)
class WorkspaceContext:
    cases: tuple[CaseSummary, ...] = ()

    @property
    def records(self) -> list[CaseRecord]:
        """What case matching needs."""
        return [
            CaseRecord(
                id=c.id,
                title=c.title,
                petitioner=c.petitioner,
                respondent=c.respondent,
                case_number=c.case_number,
            )
            for c in self.cases
        ]


class ContextCache:
    def __init__(
        self,
        *,
        ttl_s: float = TTL_SECONDS,
        max_workspaces: int = MAX_WORKSPACES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl, self._max, self._clock = ttl_s, max_workspaces, clock
        self._entries: dict[UUID, tuple[float, WorkspaceContext]] = {}
        # Bumped by every invalidation: a load that started before a write is not kept.
        self._writes = 0

    async def get(
        self, session: AsyncSession, workspace_id: UUID, *, fresh: bool = False
    ) -> tuple[WorkspaceContext, bool]:
        """(context, came from the cache). `fresh` skips the cache and reloads."""
        entry = self._entries.get(workspace_id)
        if not fresh and entry and self._clock() - entry[0] < self._ttl:
            return entry[1], True
        writes = self._writes
        cases = await queries.search_cases(session, workspace_id, None)
        context = WorkspaceContext(cases=tuple(cases))
        if writes == self._writes:
            self._entries.pop(workspace_id, None)
            while len(self._entries) >= self._max:
                del self._entries[next(iter(self._entries))]  # oldest load first
            self._entries[workspace_id] = (self._clock(), context)
        return context, False

    def invalidate(self, workspace_id: UUID) -> None:
        """Call after every confirmed write that changes cases, parties or dates."""
        self._writes += 1
        self._entries.pop(workspace_id, None)


cache = ContextCache()
