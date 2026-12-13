from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass

from app.core.security import hash_password, verify_password
from app.db.database import Database


class UsernameAlreadyExistsError(Exception):
    """Raised when registering with a username that is already taken."""


class InvalidCredentialsError(Exception):
    """Raised when username or password is invalid."""


@dataclass(frozen=True)
class UserRecord:
    id: int
    username: str


class AuthService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def register(self, username: str, password: str) -> UserRecord:
        pw_hash = hash_password(password)
        now = int(time.time())
        try:
            with self.db.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                    (username, pw_hash, now),
                )
                user_id = int(cur.lastrowid)
                return UserRecord(id=user_id, username=username)
        except sqlite3.IntegrityError as exc:
            raise UsernameAlreadyExistsError("Username is already taken.") from exc

    def authenticate(self, username: str, password: str) -> UserRecord:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT id, username, password_hash FROM users WHERE username = ? COLLATE NOCASE",
                (username,),
            ).fetchone()

        stored_hash = row["password_hash"] if row else None
        if not verify_password(password, stored_hash) or not row:
            raise InvalidCredentialsError("Invalid username or password.")

        return UserRecord(id=int(row["id"]), username=str(row["username"]))

    def get_user_by_id(self, user_id: int) -> UserRecord | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT id, username FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        if not row:
            return None
        return UserRecord(id=int(row["id"]), username=str(row["username"]))

    def revoke_token(self, jti: str, expires_at: int) -> None:
        now = int(time.time())
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO revoked_tokens (jti, expires_at) VALUES (?, ?)",
                (jti, expires_at),
            )
            # Prune expired revoked tokens opportunistically
            conn.execute("DELETE FROM revoked_tokens WHERE expires_at < ?", (now,))

    def is_token_revoked(self, jti: str) -> bool:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = ?",
                (jti,),
            ).fetchone()
        return row is not None
