from __future__ import annotations

from tests.conftest import register_and_auth


def test_create_join_and_max_four_members_enforced(make_client) -> None:
    clients = [make_client() for _ in range(5)]
    for i, c in enumerate(clients, start=1):
        register_and_auth(c, f"student_{i}")

    # User 1 creates room
    create_res = clients[0].post("/api/rooms", json={"name": "Algorithm Prep"})
    assert create_res.status_code == 201
    room = create_res.json()
    code = room["code"]
    assert len(code) == 8
    assert room["max_members"] == 4
    assert len(room["members"]) == 1
    assert room["members"][0]["is_admin"] is True

    # Users 2, 3, 4 join using the room code
    for idx in (1, 2, 3):
        join_res = clients[idx].post("/api/rooms/join", json={"code": code})
        assert join_res.status_code == 200
        assert len(join_res.json()["members"]) == idx + 1

    # 5th user must be rejected because room capacity is max 4
    fifth_res = clients[4].post("/api/rooms/join", json={"code": code})
    assert fifth_res.status_code == 409
    assert "full" in fifth_res.json()["detail"].lower()

    # Existing member re-joining is idempotent
    rejoin_res = clients[1].post("/api/rooms/join", json={"code": code})
    assert rejoin_res.status_code == 200

    # Non-member cannot read room state
    peek_res = clients[4].get(f"/api/rooms/{code}")
    assert peek_res.status_code == 403


def test_admin_leave_transfers_admin_and_empty_room_deletes(make_client) -> None:
    c1 = make_client()
    c2 = make_client()
    u1 = register_and_auth(c1, "admin_one")["user"]
    u2 = register_and_auth(c2, "member_two")["user"]

    code = c1.post("/api/rooms", json={"name": "Late Night Study"}).json()["code"]
    assert c2.post("/api/rooms/join", json={"code": code}).status_code == 200

    # Admin leaves -> user 2 becomes admin
    leave1 = c1.post(f"/api/rooms/{code}/leave")
    assert leave1.status_code == 200
    assert leave1.json()["deleted"] is False
    assert leave1.json()["new_admin_id"] == u2["id"]
    assert leave1.json()["new_admin_id"] != u1["id"]

    # Last member leaves -> room is deleted
    leave2 = c2.post(f"/api/rooms/{code}/leave")
    assert leave2.status_code == 200
    assert leave2.json()["deleted"] is True

    # Joining deleted room returns 404
    assert c1.post("/api/rooms/join", json={"code": code}).status_code == 404
