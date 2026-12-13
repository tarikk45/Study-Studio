from __future__ import annotations

from threading import Lock
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import WebSocket

from app.core.security import generate_room_code
from app.db.database import Database
from app.schemas.room import (
    ChatMessagePublic,
    RoomMemberPublic,
    RoomStatePublic,
    TimerStatePublic,
)


class RoomNotFoundError(Exception):
    pass


class RoomFullError(Exception):
    pass


class NotRoomMemberError(Exception):
    pass


class NotRoomAdminError(Exception):
    pass


@dataclass
class RoomTimer:
    mode: Literal["work", "short", "long"] = "work"
    running: bool = False
    remaining_seconds: int = 25 * 60
    total_seconds: int = 25 * 60
    end_at: float | None = None
    sessions_completed: int = 0
    work_minutes: int = 25
    short_minutes: int = 5
    long_minutes: int = 15
    long_interval: int = 4

    def duration_for(self, mode: Literal["work", "short", "long"]) -> int:
        if mode == "work":
            return self.work_minutes * 60
        if mode == "short":
            return self.short_minutes * 60
        return self.long_minutes * 60

    def sync_now(self, now: float | None = None) -> bool:
        """Advance timer state if running and time has elapsed. Returns True if phase completed."""
        current = now if now is not None else time.time()
        if not self.running or self.end_at is None:
            return False

        left = int(round(self.end_at - current))
        if left > 0:
            self.remaining_seconds = left
            return False

        # Timer reached zero -> advance to next mode and pause until admin starts next phase
        self.running = False
        self.end_at = None
        if self.mode == "work":
            self.sessions_completed += 1
            if self.long_interval > 0 and self.sessions_completed % self.long_interval == 0:
                self.set_mode("long")
            else:
                self.set_mode("short")
        else:
            self.set_mode("work")
        return True

    def start(self, now: float | None = None) -> None:
        current = now if now is not None else time.time()
        self.sync_now(current)
        if self.running:
            return
        if self.remaining_seconds <= 0:
            self.remaining_seconds = self.duration_for(self.mode)
            self.total_seconds = self.remaining_seconds
        self.running = True
        self.end_at = current + self.remaining_seconds

    def pause(self, now: float | None = None) -> None:
        current = now if now is not None else time.time()
        if not self.running:
            return
        if self.end_at is not None:
            self.remaining_seconds = max(0, int(round(self.end_at - current)))
        self.running = False
        self.end_at = None

    def reset(self) -> None:
        self.running = False
        self.end_at = None
        self.total_seconds = self.duration_for(self.mode)
        self.remaining_seconds = self.total_seconds

    def set_mode(self, mode: Literal["work", "short", "long"]) -> None:
        self.mode = mode
        self.reset()

    def skip(self) -> None:
        self.running = False
        self.end_at = None
        if self.mode == "work":
            self.sessions_completed += 1
            if self.long_interval > 0 and self.sessions_completed % self.long_interval == 0:
                self.set_mode("long")
            else:
                self.set_mode("short")
        else:
            self.set_mode("work")

    def configure(
        self,
        *,
        work_minutes: int | None = None,
        short_minutes: int | None = None,
        long_minutes: int | None = None,
        long_interval: int | None = None,
    ) -> None:
        if work_minutes is not None:
            self.work_minutes = work_minutes
        if short_minutes is not None:
            self.short_minutes = short_minutes
        if long_minutes is not None:
            self.long_minutes = long_minutes
        if long_interval is not None:
            self.long_interval = long_interval
        if not self.running:
            self.reset()

    def to_public(self, now: float | None = None) -> TimerStatePublic:
        current = now if now is not None else time.time()
        self.sync_now(current)
        return TimerStatePublic(
            mode=self.mode,
            running=self.running,
            remaining_seconds=self.remaining_seconds,
            total_seconds=self.total_seconds,
            end_at=self.end_at,
            sessions_completed=self.sessions_completed,
            work_minutes=self.work_minutes,
            short_minutes=self.short_minutes,
            long_minutes=self.long_minutes,
            long_interval=self.long_interval,
            server_now=current,
        )


@dataclass
class LiveConnection:
    user_id: int
    username: str
    websocket: WebSocket


@dataclass
class RoomRuntime:
    timer: RoomTimer = field(default_factory=RoomTimer)
    connections: list[LiveConnection] = field(default_factory=list)


class RoomManager:
    """Manages persistent study rooms, max-4 membership, live WebSockets, Pomodoro sync, and chat."""

    def __init__(
        self,
        db: Database,
        *,
        max_members: int = 4,
        code_length: int = 8,
        max_chat_history: int = 100,
    ) -> None:
        self.db = db
        self.max_members = max_members
        self.code_length = code_length
        self.max_chat_history = max_chat_history
        self._runtimes: dict[str, RoomRuntime] = {}
        self._lock = Lock()

    def _get_runtime(self, code: str) -> RoomRuntime:
        if code not in self._runtimes:
            self._runtimes[code] = RoomRuntime()
        return self._runtimes[code]

    def _online_user_ids(self, code: str) -> set[int]:
        rt = self._runtimes.get(code)
        if not rt:
            return set()
        return {c.user_id for c in rt.connections}

    def create_room(self, *, name: str, admin_id: int) -> RoomStatePublic:
        now = int(time.time())
        with self.db.transaction() as conn:
            code = ""
            for _ in range(10):
                candidate = generate_room_code(self.code_length)
                exists = conn.execute("SELECT 1 FROM rooms WHERE code = ?", (candidate,)).fetchone()
                if not exists:
                    code = candidate
                    break
            if not code:
                raise RuntimeError("Could not generate a unique room code.")

            conn.execute(
                "INSERT INTO rooms (code, name, admin_id, max_members, created_at) VALUES (?, ?, ?, ?, ?)",
                (code, name, admin_id, self.max_members, now),
            )
            conn.execute(
                "INSERT INTO room_members (room_code, user_id, joined_at) VALUES (?, ?, ?)",
                (code, admin_id, now),
            )

        self._get_runtime(code)
        return self.get_room_state(code, requester_id=admin_id)

    def join_room(self, *, code: str, user_id: int) -> RoomStatePublic:
        now = int(time.time())
        with self.db.transaction() as conn:
            room = conn.execute(
                "SELECT code, max_members FROM rooms WHERE code = ?",
                (code,),
            ).fetchone()
            if not room:
                raise RoomNotFoundError("Room not found.")

            already = conn.execute(
                "SELECT 1 FROM room_members WHERE room_code = ? AND user_id = ?",
                (code, user_id),
            ).fetchone()
            if not already:
                count_row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM room_members WHERE room_code = ?",
                    (code,),
                ).fetchone()
                current_count = int(count_row["cnt"])
                if current_count >= int(room["max_members"]):
                    raise RoomFullError(f"Room is full (maximum {room['max_members']} members).")

                conn.execute(
                    "INSERT INTO room_members (room_code, user_id, joined_at) VALUES (?, ?, ?)",
                    (code, user_id, now),
                )

        self._get_runtime(code)
        return self.get_room_state(code, requester_id=user_id)

    def leave_room(self, *, code: str, user_id: int) -> dict[str, Any]:
        """Remove a user from a room. Transfers admin if admin leaves, or deletes empty room."""
        deleted = False
        new_admin_id: int | None = None

        with self.db.transaction() as conn:
            room = conn.execute(
                "SELECT code, admin_id FROM rooms WHERE code = ?",
                (code,),
            ).fetchone()
            if not room:
                raise RoomNotFoundError("Room not found.")

            conn.execute(
                "DELETE FROM room_members WHERE room_code = ? AND user_id = ?",
                (code, user_id),
            )
            remaining = conn.execute(
                "SELECT user_id FROM room_members WHERE room_code = ? ORDER BY joined_at ASC",
                (code,),
            ).fetchall()

            if not remaining:
                conn.execute("DELETE FROM rooms WHERE code = ?", (code,))
                deleted = True
            elif int(room["admin_id"]) == user_id:
                new_admin_id = int(remaining[0]["user_id"])
                conn.execute(
                    "UPDATE rooms SET admin_id = ? WHERE code = ?",
                    (new_admin_id, code),
                )

        if deleted:
            self._runtimes.pop(code, None)

        return {"deleted": deleted, "new_admin_id": new_admin_id}

    def list_user_rooms(self, user_id: int) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT r.code, r.name, r.admin_id, r.max_members,
                       (SELECT COUNT(*) FROM room_members rm2 WHERE rm2.room_code = r.code) AS member_count
                FROM rooms r
                INNER JOIN room_members rm ON rm.room_code = r.code
                WHERE rm.user_id = ?
                ORDER BY rm.joined_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [
            {
                "code": str(r["code"]),
                "name": str(r["name"]),
                "admin_id": int(r["admin_id"]),
                "is_admin": int(r["admin_id"]) == user_id,
                "member_count": int(r["member_count"]),
                "max_members": int(r["max_members"]),
            }
            for r in rows
        ]

    def is_member(self, code: str, user_id: int) -> bool:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM room_members WHERE room_code = ? AND user_id = ?",
                (code, user_id),
            ).fetchone()
        return row is not None

    def get_admin_id(self, code: str) -> int | None:
        with self.db.connection() as conn:
            row = conn.execute("SELECT admin_id FROM rooms WHERE code = ?", (code,)).fetchone()
        return int(row["admin_id"]) if row else None

    def get_room_state(self, code: str, *, requester_id: int) -> RoomStatePublic:
        with self.db.connection() as conn:
            room = conn.execute(
                "SELECT code, name, admin_id, max_members FROM rooms WHERE code = ?",
                (code,),
            ).fetchone()
            if not room:
                raise RoomNotFoundError("Room not found.")

            is_mem = conn.execute(
                "SELECT 1 FROM room_members WHERE room_code = ? AND user_id = ?",
                (code, requester_id),
            ).fetchone()
            if not is_mem:
                raise NotRoomMemberError("You are not a member of this room.")

            member_rows = conn.execute(
                """
                SELECT u.id, u.username
                FROM room_members rm
                INNER JOIN users u ON u.id = rm.user_id
                WHERE rm.room_code = ?
                ORDER BY rm.joined_at ASC
                """,
                (code,),
            ).fetchall()

            msg_rows = conn.execute(
                """
                SELECT id, user_id, username, content, created_at
                FROM (
                    SELECT id, user_id, username, content, created_at
                    FROM room_messages
                    WHERE room_code = ?
                    ORDER BY id DESC
                    LIMIT ?
                )
                ORDER BY id ASC
                """,
                (code, self.max_chat_history),
            ).fetchall()

        online_ids = self._online_user_ids(code)
        admin_id = int(room["admin_id"])
        members = [
            RoomMemberPublic(
                id=int(m["id"]),
                username=str(m["username"]),
                is_admin=int(m["id"]) == admin_id,
                online=int(m["id"]) in online_ids,
            )
            for m in member_rows
        ]
        messages = [
            ChatMessagePublic(
                id=int(msg["id"]),
                user_id=int(msg["user_id"]),
                username=str(msg["username"]),
                content=str(msg["content"]),
                created_at=int(msg["created_at"]),
            )
            for msg in msg_rows
        ]
        rt = self._get_runtime(code)
        return RoomStatePublic(
            code=str(room["code"]),
            name=str(room["name"]),
            admin_id=admin_id,
            max_members=int(room["max_members"]),
            members=members,
            timer=rt.timer.to_public(),
            messages=messages,
        )

    def add_chat_message(self, *, code: str, user_id: int, username: str, content: str) -> ChatMessagePublic:
        # Strip non-printable control characters except newline/tab, then normalize
        cleaned = "".join(ch for ch in content if ch >= " " or ch in ("\n", "\t")).strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        if len(cleaned) > 500:
            cleaned = cleaned[:500]

        now = int(time.time())
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO room_messages (room_code, user_id, username, content, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (code, user_id, username, cleaned, now),
            )
            msg_id = int(cur.lastrowid)

        return ChatMessagePublic(
            id=msg_id,
            user_id=user_id,
            username=username,
            content=cleaned,
            created_at=now,
        )

    async def connect(self, code: str, user_id: int, username: str, websocket: WebSocket) -> None:
        with self._lock:
            rt = self._get_runtime(code)
            rt.connections.append(LiveConnection(user_id=user_id, username=username, websocket=websocket))

    async def disconnect(self, code: str, websocket: WebSocket) -> None:
        with self._lock:
            rt = self._runtimes.get(code)
            if not rt:
                return
            rt.connections = [c for c in rt.connections if c.websocket is not websocket]

    async def broadcast(self, code: str, payload: dict[str, Any]) -> None:
        with self._lock:
            rt = self._runtimes.get(code)
            if not rt:
                return
            targets = list(rt.connections)
        dead: list[LiveConnection] = []
        for conn in targets:
            try:
                await conn.websocket.send_json(payload)
            except Exception:
                dead.append(conn)
        if dead:
            with self._lock:
                rt = self._runtimes.get(code)
                if rt:
                    rt.connections = [c for c in rt.connections if c not in dead]

    async def broadcast_room_presence(self, code: str) -> None:
        with self.db.connection() as conn:
            room = conn.execute("SELECT admin_id FROM rooms WHERE code = ?", (code,)).fetchone()
            if not room:
                return
            member_rows = conn.execute(
                """
                SELECT u.id, u.username
                FROM room_members rm
                INNER JOIN users u ON u.id = rm.user_id
                WHERE rm.room_code = ?
                ORDER BY rm.joined_at ASC
                """,
                (code,),
            ).fetchall()

        admin_id = int(room["admin_id"])
        online_ids = self._online_user_ids(code)
        members = [
            {
                "id": int(m["id"]),
                "username": str(m["username"]),
                "is_admin": int(m["id"]) == admin_id,
                "online": int(m["id"]) in online_ids,
            }
            for m in member_rows
        ]
        await self.broadcast(code, {"type": "members_update", "admin_id": admin_id, "members": members})

    def apply_timer_action(
        self,
        *,
        code: str,
        user_id: int,
        action: str,
        mode: Literal["work", "short", "long"] | None = None,
        work_minutes: int | None = None,
        short_minutes: int | None = None,
        long_minutes: int | None = None,
        long_interval: int | None = None,
    ) -> TimerStatePublic:
        admin_id = self.get_admin_id(code)
        if admin_id is None:
            raise RoomNotFoundError("Room not found.")
        if admin_id != user_id:
            raise NotRoomAdminError("Only the room admin can control the Pomodoro timer.")

        rt = self._get_runtime(code)
        if action == "timer_start":
            rt.timer.start()
        elif action == "timer_pause":
            rt.timer.pause()
        elif action == "timer_reset":
            rt.timer.reset()
        elif action == "timer_skip":
            rt.timer.skip()
        elif action == "timer_mode" and mode is not None:
            rt.timer.set_mode(mode)
        elif action == "timer_config":
            rt.timer.configure(
                work_minutes=work_minutes,
                short_minutes=short_minutes,
                long_minutes=long_minutes,
                long_interval=long_interval,
            )
        return rt.timer.to_public()
