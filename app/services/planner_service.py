from __future__ import annotations

import json
import time

from app.db.database import Database
from app.schemas.planner import PlannerState


class PlannerService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get_state(self, user_id: int) -> PlannerState:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT state_json FROM user_states WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if not row:
            return PlannerState()
        try:
            data = json.loads(row["state_json"])
            return PlannerState.model_validate(data)
        except Exception:
            return PlannerState()

    def save_state(self, user_id: int, state: PlannerState) -> PlannerState:
        now = int(time.time())
        payload = state.model_dump_json()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO user_states (user_id, state_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (user_id, payload, now),
            )
        return state
