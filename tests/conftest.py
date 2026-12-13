from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="testing",
        database_path=tmp_path / "test_study_studio.db",
        secret_key="test-secret-key-with-more-than-32-random-characters-0123456789",
        cookie_secure=False,
        allowed_origins=["http://testserver", "http://localhost:8000"],
        access_token_expire_minutes=60,
        rate_limit_enabled=False,
    )


@pytest.fixture()
def app(test_settings: Settings) -> FastAPI:
    return create_app(test_settings)


@pytest.fixture()
def client(app: FastAPI) -> TestClient:
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def make_client(app: FastAPI) -> Callable[[], TestClient]:
    created: list[TestClient] = []

    def _factory() -> TestClient:
        c = TestClient(app)
        c.__enter__()
        created.append(c)
        return c

    yield _factory

    for c in created:
        c.__exit__(None, None, None)


def register_and_auth(client: TestClient, username: str, password: str = "StudyPass123") -> dict:
    res = client.post("/api/auth/register", json={"username": username, "password": password})
    assert res.status_code == 201, res.text
    data = res.json()
    client.headers.update({"X-CSRF-Token": data["csrf_token"]})
    return data
