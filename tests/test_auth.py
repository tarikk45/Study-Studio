from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import register_and_auth


def test_register_login_me_and_logout_revokes_token(client: TestClient) -> None:
    reg = client.post("/api/auth/register", json={"username": "alice_01", "password": "Password123"})
    assert reg.status_code == 201
    body = reg.json()
    assert body["user"]["username"] == "alice_01"
    assert "csrf_token" in body

    # Verify HttpOnly session cookie was issued
    set_cookie_headers = reg.headers.get_list("set-cookie")
    session_cookie = [h for h in set_cookie_headers if h.startswith("study_studio_session=")]
    assert session_cookie
    assert "httponly" in session_cookie[0].lower()
    assert "samesite=lax" in session_cookie[0].lower()

    # Save raw cookie to test replay after logout
    saved_session_value = client.cookies.get("study_studio_session")
    assert saved_session_value

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "alice_01"

    # Logout requires CSRF token
    client.headers["X-CSRF-Token"] = body["csrf_token"]
    out = client.post("/api/auth/logout")
    assert out.status_code == 200

    # Replaying the revoked JWT cookie must fail
    client.cookies.set("study_studio_session", saved_session_value)
    me_after = client.get("/api/auth/me")
    assert me_after.json()["user"] is None

    # Re-login works with valid credentials
    login = client.post("/api/auth/login", json={"username": "alice_01", "password": "Password123"})
    assert login.status_code == 200
    assert login.json()["user"]["username"] == "alice_01"


def test_duplicate_username_case_insensitive_rejected(client: TestClient) -> None:
    register_and_auth(client, "TarikUser")
    dup = client.post("/api/auth/register", json={"username": "tarikuser", "password": "Password123"})
    assert dup.status_code == 409


def test_weak_passwords_and_bad_usernames_rejected(client: TestClient) -> None:
    assert client.post("/api/auth/register", json={"username": "ab", "password": "Password123"}).status_code == 422
    assert client.post("/api/auth/register", json={"username": "bad user!", "password": "Password123"}).status_code == 422
    assert client.post("/api/auth/register", json={"username": "valid_user", "password": "short1"}).status_code == 422
    assert client.post("/api/auth/register", json={"username": "valid_user", "password": "onlyletters"}).status_code == 422
    assert client.post("/api/auth/register", json={"username": "valid_user", "password": "123456789"}).status_code == 422


def test_invalid_login_returns_generic_401(client: TestClient) -> None:
    register_and_auth(client, "bob_user")
    bad_pw = client.post("/api/auth/login", json={"username": "bob_user", "password": "WrongPassword9"})
    bad_user = client.post("/api/auth/login", json={"username": "nonexistent_user", "password": "WrongPassword9"})
    assert bad_pw.status_code == 401
    assert bad_user.status_code == 401
    # Generic error prevents username enumeration
    assert bad_pw.json()["detail"] == bad_user.json()["detail"]
