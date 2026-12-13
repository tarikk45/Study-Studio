from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.deps import (
    AuthenticatedSession,
    get_auth_service,
    get_client_ip,
    get_current_session,
    get_optional_session,
    get_rate_limiter,
    get_settings,
    require_csrf,
)
from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import create_access_token, generate_csrf_token
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserPublic
from app.services.auth_service import (
    AuthService,
    InvalidCredentialsError,
    UsernameAlreadyExistsError,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_auth_cookies(response: Response, *, token: str, csrf_token: str, settings: Settings) -> None:
    max_age = settings.access_token_expire_minutes * 60
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> AuthResponse:
    ip = get_client_ip(request)
    allowed, retry_after = limiter.allow(f"register:{ip}", limit=5, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        user = auth_service.register(body.username, body.password)
    except UsernameAlreadyExistsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    token, _, _ = create_access_token(
        user_id=user.id,
        username=user.username,
        secret_key=settings.secret_key,
        expires_minutes=settings.access_token_expire_minutes,
    )
    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, token=token, csrf_token=csrf_token, settings=settings)
    return AuthResponse(user=UserPublic(id=user.id, username=user.username), csrf_token=csrf_token)


@router.post("/login", response_model=AuthResponse)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> AuthResponse:
    ip = get_client_ip(request)
    allowed, retry_after = limiter.allow(f"login:{ip}", limit=10, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        user = auth_service.authenticate(body.username, body.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    token, _, _ = create_access_token(
        user_id=user.id,
        username=user.username,
        secret_key=settings.secret_key,
        expires_minutes=settings.access_token_expire_minutes,
    )
    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, token=token, csrf_token=csrf_token, settings=settings)
    return AuthResponse(user=UserPublic(id=user.id, username=user.username), csrf_token=csrf_token)


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    response: Response,
    session: AuthenticatedSession = Depends(get_current_session),
    _csrf: None = Depends(require_csrf),
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> dict[str, str]:
    auth_service.revoke_token(session.jti, session.exp)
    _clear_auth_cookies(response, settings)
    return {"status": "signed_out"}


@router.get("/me")
def me(
    request: Request,
    response: Response,
    session: AuthenticatedSession | None = Depends(get_optional_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    if not session:
        return {"user": None}
    csrf_token = request.cookies.get(settings.csrf_cookie_name) or generate_csrf_token()
    if not request.cookies.get(settings.csrf_cookie_name):
        response.set_cookie(
            key=settings.csrf_cookie_name,
            value=csrf_token,
            httponly=False,
            secure=settings.cookie_secure,
            samesite="lax",
            max_age=settings.access_token_expire_minutes * 60,
            path="/",
        )
    return {
        "user": {"id": session.user.id, "username": session.user.username},
        "csrf_token": csrf_token,
    }
