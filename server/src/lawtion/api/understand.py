"""The one mic (ARCHITECTURE §8.1): a transcript -> which of four things was meant, with
the card or answer for it. Stateless: nothing here writes to the database.

The same engine (`lawtion/understand/`) runs behind `/ws/stt` (`api/stt.py`).
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lawtion.api.deps import OptionalWorkspace, Session
from lawtion.config import Settings, get_settings
from lawtion.db.models import Workspace
from lawtion.domain.schemas import UnderstandRequest, UnderstandResult
from lawtion.providers.factory import get_agent_llm, get_live_llm
from lawtion.understand import engine
from lawtion.understand.route import Thresholds, load_intent_model

router = APIRouter(tags=["understand"])


def engine_env(
    session: AsyncSession, workspace: Workspace | None, settings: Settings
) -> engine.Env:
    """What the engine may use for this caller. Consent travels with the workspace."""
    return engine.Env(
        session=session if workspace else None,
        workspace_id=workspace.id if workspace else None,
        ai_consent=workspace.ai_consent if workspace else False,
        llm=get_live_llm(settings),
        model=load_intent_model(),
        agent_timeout_s=settings.agent_timeout_s,
        agent_llm=get_agent_llm(settings),
        thresholds=Thresholds(
            sure_p=settings.router_sure_p,
            sure_margin=settings.router_sure_margin,
            accept_p=settings.router_accept_p,
        ),
    )


@router.post("/understand")
async def understand(
    req: UnderstandRequest,
    workspace: OptionalWorkspace,
    session: Session,
    settings: Annotated[Settings, Depends(get_settings)],
) -> UnderstandResult:
    """Transcript -> UnderstandResult. Works without a session, like /api/drafts/extract:
    rules only, no case matching and no diary to answer from."""
    return await engine.understand(req, engine_env(session, workspace, settings))
