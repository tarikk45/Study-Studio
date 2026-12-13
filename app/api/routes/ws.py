from __future__ import annotations

import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from pydantic import ValidationError

from app.core.security import decode_access_token, is_origin_allowed
from app.schemas.room import WSIncomingMessage
from app.services.room_manager import NotRoomAdminError, RoomNotFoundError

router = APIRouter(tags=["websocket"])

MAX_WS_PAYLOAD_BYTES = 4096


@router.websocket("/ws/rooms/{code}")
async def room_websocket(websocket: WebSocket, code: str) -> None:
    app = websocket.app
    settings = app.state.settings
    auth_service = app.state.auth_service
    room_manager = app.state.room_manager
    limiter = app.state.rate_limiter

    # 1. Prevent Cross-Site WebSocket Hijacking (CSWSH) via Origin verification
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if origin is not None and not is_origin_allowed(origin, settings.allowed_origins, request_host=host):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Origin not allowed")
        return

    # 2. Authenticate via HttpOnly JWT session cookie
    token = websocket.cookies.get(settings.session_cookie_name)
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Authentication required")
        return

    payload = decode_access_token(token, settings.secret_key)
    if not payload or auth_service.is_token_revoked(str(payload["jti"])):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid or expired session")
        return

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid session")
        return

    user = auth_service.get_user_by_id(user_id)
    if not user:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="User not found")
        return

    # 3. Verify room membership before accepting the socket
    normalized_code = code.strip().upper()
    if not room_manager.is_member(normalized_code, user.id):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Not a member of this room")
        return

    await websocket.accept()
    await room_manager.connect(normalized_code, user.id, user.username, websocket)

    try:
        # Send initial full state to the newly connected client
        initial_state = room_manager.get_room_state(normalized_code, requester_id=user.id)
        await websocket.send_json({"type": "room_state", "room": initial_state.model_dump()})
        await room_manager.broadcast_room_presence(normalized_code)

        while True:
            raw_text = await websocket.receive_text()
            if len(raw_text.encode("utf-8")) > MAX_WS_PAYLOAD_BYTES:
                await websocket.send_json({"type": "error", "detail": "Message payload too large."})
                continue

            allowed, _ = limiter.allow(f"ws:{user.id}", limit=25, window_seconds=10)
            if not allowed:
                await websocket.send_json({"type": "error", "detail": "Rate limit exceeded. Slow down."})
                continue

            try:
                data = json.loads(raw_text)
                msg = WSIncomingMessage.model_validate(data)
            except (json.JSONDecodeError, ValidationError):
                await websocket.send_json({"type": "error", "detail": "Invalid message format."})
                continue

            # Re-verify membership in case user left in another tab
            if not room_manager.is_member(normalized_code, user.id):
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="No longer a room member")
                return

            if msg.type == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            if msg.type == "chat":
                if not msg.content:
                    await websocket.send_json({"type": "error", "detail": "Message cannot be empty."})
                    continue
                try:
                    chat_msg = room_manager.add_chat_message(
                        code=normalized_code,
                        user_id=user.id,
                        username=user.username,
                        content=msg.content,
                    )
                except ValueError as exc:
                    await websocket.send_json({"type": "error", "detail": str(exc)})
                    continue

                await room_manager.broadcast(
                    normalized_code,
                    {"type": "chat_message", "message": chat_msg.model_dump()},
                )
                continue

            # Timer controls (strictly admin-only)
            try:
                timer_state = room_manager.apply_timer_action(
                    code=normalized_code,
                    user_id=user.id,
                    action=msg.type,
                    mode=msg.mode,
                    work_minutes=msg.work_minutes,
                    short_minutes=msg.short_minutes,
                    long_minutes=msg.long_minutes,
                    long_interval=msg.long_interval,
                )
            except NotRoomAdminError as exc:
                await websocket.send_json({"type": "error", "detail": str(exc)})
                continue
            except RoomNotFoundError:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Room closed")
                return

            await room_manager.broadcast(
                normalized_code,
                {"type": "timer_update", "timer": timer_state.model_dump()},
            )

    except WebSocketDisconnect:
        pass
    finally:
        await room_manager.disconnect(normalized_code, websocket)
        await room_manager.broadcast_room_presence(normalized_code)
