from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import (
    AuthenticatedSession,
    get_current_session,
    get_planner_service,
    require_csrf,
)
from app.schemas.planner import PlannerState
from app.services.planner_service import PlannerService

router = APIRouter(prefix="/api/planner", tags=["planner"])


@router.get("/state", response_model=PlannerState)
def get_planner_state(
    session: AuthenticatedSession = Depends(get_current_session),
    planner_service: PlannerService = Depends(get_planner_service),
) -> PlannerState:
    return planner_service.get_state(session.user.id)


@router.put("/state", response_model=PlannerState)
def save_planner_state(
    body: PlannerState,
    session: AuthenticatedSession = Depends(get_current_session),
    _csrf: None = Depends(require_csrf),
    planner_service: PlannerService = Depends(get_planner_service),
) -> PlannerState:
    return planner_service.save_state(session.user.id, body)
