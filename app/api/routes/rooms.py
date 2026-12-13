from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import (
    AuthenticatedSession,
    get_current_session,
    get_rate_limiter,
    get_room_manager,
    require_csrf,
)
from app.core.rate_limit import SlidingWindowRateLimiter
from app.schemas.room import RoomCreateRequest, RoomJoinRequest, RoomStatePublic
from app.services.room_manager import (
    NotRoomMemberError,
    RoomFullError,
    RoomManager,
    RoomNotFoundError,
)

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


@router.get("")
def list_my_rooms(
    session: AuthenticatedSession = Depends(get_current_session),
    room_manager: RoomManager = Depends(get_room_manager),
) -> dict[str, object]:
    return {"rooms": room_manager.list_user_rooms(session.user.id)}


@router.post("", response_model=RoomStatePublic, status_code=status.HTTP_201_CREATED)
def create_room(
    body: RoomCreateRequest,
    session: AuthenticatedSession = Depends(get_current_session),
    _csrf: None = Depends(require_csrf),
    room_manager: RoomManager = Depends(get_room_manager),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> RoomStatePublic:
    allowed, retry_after = limiter.allow(f"create_room:{session.user.id}", limit=10, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many rooms created. Please wait a moment.",
            headers={"Retry-After": str(retry_after)},
        )
    return room_manager.create_room(name=body.name, admin_id=session.user.id)


@router.post("/join", response_model=RoomStatePublic)
async def join_room(
    body: RoomJoinRequest,
    session: AuthenticatedSession = Depends(get_current_session),
    _csrf: None = Depends(require_csrf),
    room_manager: RoomManager = Depends(get_room_manager),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> RoomStatePublic:
    allowed, retry_after = limiter.allow(f"join_room:{session.user.id}", limit=15, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many join attempts. Please wait a moment.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        state = room_manager.join_room(code=body.code, user_id=session.user.id)
    except RoomNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoomFullError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    await room_manager.broadcast_room_presence(state.code)
    return state


@router.get("/{code}", response_model=RoomStatePublic)
def get_room(
    code: str,
    session: AuthenticatedSession = Depends(get_current_session),
    room_manager: RoomManager = Depends(get_room_manager),
) -> RoomStatePublic:
    normalized = code.strip().upper()
    try:
        return room_manager.get_room_state(normalized, requester_id=session.user.id)
    except RoomNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except NotRoomMemberError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/{code}/leave")
async def leave_room(
    code: str,
    session: AuthenticatedSession = Depends(get_current_session),
    _csrf: None = Depends(require_csrf),
    room_manager: RoomManager = Depends(get_room_manager),
) -> dict[str, object]:
    normalized = code.strip().upper()
    if not room_manager.is_member(normalized, session.user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not a member of this room.")

    try:
        result = room_manager.leave_room(code=normalized, user_id=session.user.id)
    except RoomNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if not result["deleted"]:
        await room_manager.broadcast_room_presence(normalized)
    return {"status": "left", **result}
