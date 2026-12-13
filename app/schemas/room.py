from __future__ import annotations

import re
from typing import Literal
from pydantic import BaseModel, Field, field_validator

ROOM_CODE_PATTERN = re.compile(r"^[A-Z2-9]{6,12}$")


class RoomCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=50)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Room name must be at least 2 characters.")
        return cleaned


class RoomJoinRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=12)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        cleaned = v.strip().upper().replace("-", "").replace(" ", "")
        if not ROOM_CODE_PATTERN.match(cleaned):
            raise ValueError("Invalid room code format.")
        return cleaned


class RoomMemberPublic(BaseModel):
    id: int
    username: str
    is_admin: bool
    online: bool


class TimerStatePublic(BaseModel):
    mode: Literal["work", "short", "long"] = "work"
    running: bool = False
    remaining_seconds: int = 1500
    total_seconds: int = 1500
    end_at: float | None = None
    sessions_completed: int = 0
    work_minutes: int = 25
    short_minutes: int = 5
    long_minutes: int = 15
    long_interval: int = 4
    server_now: float


class ChatMessagePublic(BaseModel):
    id: int
    user_id: int
    username: str
    content: str
    created_at: int


class RoomStatePublic(BaseModel):
    code: str
    name: str
    admin_id: int
    max_members: int
    members: list[RoomMemberPublic]
    timer: TimerStatePublic
    messages: list[ChatMessagePublic]


class WSIncomingMessage(BaseModel):
    type: Literal[
        "chat",
        "timer_start",
        "timer_pause",
        "timer_reset",
        "timer_skip",
        "timer_mode",
        "timer_config",
        "ping",
    ]
    content: str | None = Field(default=None, max_length=500)
    mode: Literal["work", "short", "long"] | None = None
    work_minutes: int | None = Field(default=None, ge=1, le=180)
    short_minutes: int | None = Field(default=None, ge=1, le=60)
    long_minutes: int | None = Field(default=None, ge=1, le=90)
    long_interval: int | None = Field(default=None, ge=0, le=12)
