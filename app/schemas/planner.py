from __future__ import annotations

import re
from pydantic import BaseModel, Field, field_validator

TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class TaskItem(BaseModel):
    id: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=1, max_length=120)
    cat: str = Field(default="", max_length=60)
    dur: int = Field(default=30, ge=5, le=480)


class PlanEntry(BaseModel):
    id: str = Field(..., min_length=1, max_length=32)
    tid: str = Field(..., min_length=1, max_length=32)
    day: int = Field(..., ge=0, le=6)
    start: str = Field(..., max_length=5)
    end: str = Field(..., max_length=5)
    done: bool = False

    @field_validator("start", "end")
    @classmethod
    def validate_time(cls, v: str) -> str:
        if not TIME_PATTERN.match(v):
            raise ValueError("Time must be in HH:MM 24-hour format.")
        return v


class PomodoroConfig(BaseModel):
    w: int = Field(default=25, ge=1, le=180)
    s: int = Field(default=5, ge=1, le=60)
    l: int = Field(default=15, ge=1, le=90)
    i: int = Field(default=4, ge=0, le=12)


class PlannerState(BaseModel):
    tasks: list[TaskItem] = Field(default_factory=list, max_length=200)
    plan: list[PlanEntry] = Field(default_factory=list, max_length=500)
    cfg: PomodoroConfig = Field(default_factory=PomodoroConfig)
    done: int = Field(default=0, ge=0, le=100000)
