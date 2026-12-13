from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import BASE_DIR, Settings
from app.main import create_app
from tests.conftest import register_and_auth


def test_security_headers_present(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert "default-src 'self'" in res.headers["content-security-policy"]
    assert "script-src 'self'" in res.headers["content-security-policy"]
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["cache-control"] == "no-store"


def test_csrf_protection_blocks_missing_or_wrong_token(client: TestClient) -> None:
    register_and_auth(client, "csrf_user")

    # Remove CSRF header -> mutating request must fail with 403
    client.headers.pop("X-CSRF-Token", None)
    res_missing = client.post("/api/rooms", json={"name": "Blocked Room"})
    assert res_missing.status_code == 403

    # Wrong CSRF header -> must fail with 403
    client.headers["X-CSRF-Token"] = "forged-token-value"
    res_wrong = client.post("/api/rooms", json={"name": "Blocked Room"})
    assert res_wrong.status_code == 403


def test_websocket_blocks_unauthenticated_non_member_and_bad_origin(make_client) -> None:
    admin = make_client()
    outsider = make_client()
    anon = make_client()

    register_and_auth(admin, "ws_admin")
    register_and_auth(outsider, "ws_outsider")
    code = admin.post("/api/rooms", json={"name": "Private Study"}).json()["code"]

    # 1. Unauthenticated WebSocket rejected
    with pytest.raises(WebSocketDisconnect):
        with anon.websocket_connect(f"/ws/rooms/{code}", headers={"origin": "http://testserver"}):
            pass

    # 2. Authenticated non-member rejected
    with pytest.raises(WebSocketDisconnect):
        with outsider.websocket_connect(f"/ws/rooms/{code}", headers={"origin": "http://testserver"}):
            pass

    # 3. Cross-site WebSocket hijacking (malicious Origin) rejected even for valid admin
    with pytest.raises(WebSocketDisconnect):
        with admin.websocket_connect(f"/ws/rooms/{code}", headers={"origin": "https://evil.example.com"}):
            pass


def test_sql_injection_payloads_safely_handled(client: TestClient) -> None:
    register_and_auth(client, "safe_user")
    # Classic SQLi in login username
    res = client.post("/api/auth/login", json={"username": "' OR '1'='1", "password": "any"})
    assert res.status_code == 401

    # SQLi in room join code rejected by schema validation
    res_room = client.post("/api/rooms/join", json={"code": "' OR 1=1;--"})
    assert res_room.status_code == 422


def test_rate_limiting_enforced_on_login(tmp_path: Path) -> None:
    cfg = Settings(
        app_env="testing",
        database_path=tmp_path / "rate_limit.db",
        secret_key="rate-limit-test-secret-key-with-plenty-of-length-1234567890",
        rate_limit_enabled=True,
    )
    limited_app = create_app(cfg)
    with TestClient(limited_app) as c:
        statuses = []
        for _ in range(12):
            r = c.post("/api/auth/login", json={"username": "nobody", "password": "Password123"})
            statuses.append(r.status_code)
        assert 429 in statuses


def test_frontend_static_js_never_uses_innerhtml() -> None:
    js_dir = BASE_DIR / "static" / "client"
    js_files = list(js_dir.glob("*.js"))
    assert js_files, "Expected frontend JS files in static/client/"
    for path in js_files:
        content = path.read_text(encoding="utf-8")
        assert "innerHTML" not in content, f"Unsafe innerHTML usage found in {path.name}"
        assert "outerHTML" not in content, f"Unsafe outerHTML usage found in {path.name}"
        assert "eval(" not in content, f"Unsafe eval() usage found in {path.name}"


def test_frontend_assets_served_successfully(client: TestClient) -> None:
    assert client.get("/").status_code == 200
    css = client.get("/static/styling/style.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]

    js = client.get("/static/client/app.js")
    assert js.status_code == 200
    assert "javascript" in js.headers["content-type"]
