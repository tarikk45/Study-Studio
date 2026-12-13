from __future__ import annotations

import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

import bcrypt
import jwt

# Unambiguous uppercase alphanumeric alphabet (no 0/O, 1/I/L)
ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
JWT_ALGORITHM = "HS256"

# Precomputed dummy bcrypt hash used to mitigate username enumeration timing attacks
_DUMMY_BCRYPT_HASH = bcrypt.hashpw(b"dummy-timing-password-never-matches", bcrypt.gensalt(rounds=12))


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt with 12 rounds."""
    raw = password.encode("utf-8")
    # bcrypt truncates silently at 72 bytes; enforce explicit limit in schema too
    if len(raw) > 72:
        raise ValueError("Password exceeds maximum bcrypt length (72 bytes).")
    hashed = bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    """Verify password in constant-ish time, executing bcrypt even if user does not exist."""
    raw = password.encode("utf-8")
    if len(raw) > 72:
        return False
    target = password_hash.encode("utf-8") if password_hash else _DUMMY_BCRYPT_HASH
    try:
        matched = bcrypt.checkpw(raw, target)
    except ValueError:
        return False
    return bool(password_hash and matched)


def generate_room_code(length: int = 8) -> str:
    """Generate a cryptographically secure room join code."""
    return "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(length))


def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF token."""
    return secrets.token_urlsafe(32)


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    """Constant-time double-submit CSRF token verification."""
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token, header_token)


def create_access_token(
    *,
    user_id: int,
    username: str,
    secret_key: str,
    expires_minutes: int = 720,
) -> tuple[str, str, int]:
    """Create a signed HS256 JWT with unique jti. Returns (token, jti, exp_timestamp)."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expires_minutes)
    jti = secrets.token_hex(16)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "username": username,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "type": "access",
    }
    token = jwt.encode(payload, secret_key, algorithm=JWT_ALGORITHM)
    return token, jti, int(exp.timestamp())


def decode_access_token(token: str, secret_key: str) -> dict[str, Any] | None:
    """Verify and decode a JWT. Returns None if invalid, expired, or malformed."""
    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "username", "jti", "exp", "iat"]},
        )
        if payload.get("type") != "access":
            return None
        return payload
    except jwt.PyJWTError:
        return None


def is_origin_allowed(origin: str | None, allowed_origins: list[str], request_host: str | None = None) -> bool:
    """Validate Origin header against allowed origins or same-host origin (prevents CSWSH)."""
    if not origin:
        return False
    normalized = origin.strip().rstrip("/")
    if normalized in allowed_origins:
        return True
    if request_host:
        parsed = urlparse(normalized)
        if parsed.scheme in {"http", "https"} and parsed.netloc == request_host:
            return True
    return False
