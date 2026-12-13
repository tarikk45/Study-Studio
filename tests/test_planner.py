from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import register_and_auth


def test_planner_requires_authentication(client: TestClient) -> None:
    assert client.get("/api/planner/state").status_code == 401
    assert client.put("/api/planner/state", json={"tasks": [], "plan": []}).status_code == 401


def test_planner_persists_per_user_and_isolates_accounts(make_client) -> None:
    c1 = make_client()
    c2 = make_client()

    register_and_auth(c1, "planner_one")
    register_and_auth(c2, "planner_two")

    payload = {
        "tasks": [{"id": "t1", "name": "Linear Algebra", "cat": "Math", "dur": 45}],
        "plan": [{"id": "p1", "tid": "t1", "day": 2, "start": "10:00", "end": "10:45", "done": False}],
        "cfg": {"w": 30, "s": 5, "l": 15, "i": 4},
        "done": 3,
    }
    saved = c1.put("/api/planner/state", json=payload)
    assert saved.status_code == 200
    assert saved.json()["tasks"][0]["name"] == "Linear Algebra"

    # User 1 sees saved state
    fetched1 = c1.get("/api/planner/state")
    assert fetched1.status_code == 200
    assert fetched1.json()["done"] == 3
    assert len(fetched1.json()["plan"]) == 1

    # User 2 has completely isolated empty state
    fetched2 = c2.get("/api/planner/state")
    assert fetched2.status_code == 200
    assert fetched2.json()["tasks"] == []
    assert fetched2.json()["plan"] == []


def test_planner_rejects_invalid_time_and_day_bounds(client: TestClient) -> None:
    register_and_auth(client, "planner_val")
    bad_payload = {
        "tasks": [{"id": "t1", "name": "Physics", "cat": "", "dur": 30}],
        "plan": [{"id": "p1", "tid": "t1", "day": 9, "start": "25:99", "end": "10:00", "done": False}],
    }
    res = client.put("/api/planner/state", json=bad_payload)
    assert res.status_code == 422
