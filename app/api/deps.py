from __future__ import annotations

from dataclasses import dataclass
from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import decode_access_token, verify_csrf_token
from app.services.auth_service import AuthService, UserRecord
from app.services.planner_service import PlannerService
from app.services.room_manager import RoomManager


@dataclass(frozen=True)
class AuthenticatedSession:
    user: UserRecord
    jti: str
    exp: int


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_auth_service(request: Request) -> AuthService:
    return request.app.state.auth_service


def get_planner_service(request: Request) -> PlannerService:
    return request.app.state.planner_service


def get_room_manager(request: Request) -> RoomManager:
    return request.app.state.room_manager


def get_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    return request.app.state.rate_limiter


def get_client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def get_optional_session(
    request: Request,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthenticatedSession | None:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    payload = decode_access_token(token, settings.secret_key)
    if not payload:
        return None
    jti = str(payload["jti"])
    if auth_service.is_token_revoked(jti):
        return None
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        return None
    user = auth_service.get_user_by_id(user_id)
    if not user:
        return None
    return AuthenticatedSession(user=user, jti=jti, exp=int(payload["exp"]))


def get_current_session(
    session: AuthenticatedSession | None = Depends(get_optional_session),
) -> AuthenticatedSession:
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return session


def require_csrf(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get("X-CSRF-Token")
    if not verify_csrf_token(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
