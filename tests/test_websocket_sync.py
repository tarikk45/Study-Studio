from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import register_and_auth


def _ws_headers_for(client: TestClient) -> dict[str, str]:
    cookie = client.cookies.get("study_studio_session")
    assert cookie
    return {
        "origin": "http://testserver",
        "cookie": f"study_studio_session={cookie}",
    }


def test_admin_pomodoro_sync_and_non_admin_blocked(make_client) -> None:
    admin_client = make_client()
    member_client = make_client()
    ws_client = make_client()

    register_and_auth(admin_client, "room_admin")
    register_and_auth(member_client, "room_guest")

    code = admin_client.post("/api/rooms", json={"name": "Pomodoro Sync Room"}).json()["code"]
    assert member_client.post("/api/rooms/join", json={"code": code}).status_code == 200

    admin_headers = _ws_headers_for(admin_client)
    member_headers = _ws_headers_for(member_client)

    with ws_client.websocket_connect(f"/ws/rooms/{code}", headers=admin_headers) as ws_admin:
        init_admin = ws_admin.receive_json()
        assert init_admin["type"] == "room_state"
        assert ws_admin.receive_json()["type"] == "members_update"

        with ws_client.websocket_connect(f"/ws/rooms/{code}", headers=member_headers) as ws_member:
            init_member = ws_member.receive_json()
            assert init_member["type"] == "room_state"
            assert ws_member.receive_json()["type"] == "members_update"
            assert ws_admin.receive_json()["type"] == "members_update"

            # Non-admin tries to start timer -> MUST be blocked
            ws_member.send_json({"type": "timer_start"})
            err = ws_member.receive_json()
            assert err["type"] == "error"
            assert "admin" in err["detail"].lower()

            # Admin starts timer -> BOTH receive synchronized timer_update
            ws_admin.send_json({"type": "timer_start"})
            upd_admin = ws_admin.receive_json()
            upd_member = ws_member.receive_json()
            assert upd_admin["type"] == "timer_update"
            assert upd_member["type"] == "timer_update"
            assert upd_admin["timer"]["running"] is True
            assert upd_member["timer"]["running"] is True
            assert upd_admin["timer"]["end_at"] == upd_member["timer"]["end_at"]

            # Admin pauses timer -> BOTH receive paused state
            ws_admin.send_json({"type": "timer_pause"})
            pause_admin = ws_admin.receive_json()
            pause_member = ws_member.receive_json()
            assert pause_admin["timer"]["running"] is False
            assert pause_member["timer"]["running"] is False

            # Admin changes durations -> BOTH receive updated config
            ws_admin.send_json({"type": "timer_config", "work_minutes": 40, "short_minutes": 10})
            cfg_admin = ws_admin.receive_json()
            cfg_member = ws_member.receive_json()
            assert cfg_admin["timer"]["work_minutes"] == 40
            assert cfg_member["timer"]["remaining_seconds"] == 40 * 60


def test_realtime_chat_broadcast_and_persistence(make_client) -> None:
    c1 = make_client()
    c2 = make_client()
    ws_client = make_client()

    register_and_auth(c1, "chatter_one")
    register_and_auth(c2, "chatter_two")

    code = c1.post("/api/rooms", json={"name": "Chat Room"}).json()["code"]
    assert c2.post("/api/rooms/join", json={"code": code}).status_code == 200

    h1 = _ws_headers_for(c1)
    h2 = _ws_headers_for(c2)

    with ws_client.websocket_connect(f"/ws/rooms/{code}", headers=h1) as ws1:
        ws1.receive_json()  # room_state
        ws1.receive_json()  # members_update
        with ws_client.websocket_connect(f"/ws/rooms/{code}", headers=h2) as ws2:
            ws2.receive_json()  # room_state
            ws2.receive_json()  # members_update
            ws1.receive_json()  # members_update

            ws2.send_json({"type": "chat", "content": "Ready to focus!"})
            msg1 = ws1.receive_json()
            msg2 = ws2.receive_json()
            assert msg1["type"] == "chat_message"
            assert msg2["type"] == "chat_message"
            assert msg1["message"]["username"] == "chatter_two"
            assert msg1["message"]["content"] == "Ready to focus!"

    # Message is persisted in room history
    room_state = c1.get(f"/api/rooms/{code}").json()
    assert len(room_state["messages"]) == 1
    assert room_state["messages"][0]["content"] == "Ready to focus!"
