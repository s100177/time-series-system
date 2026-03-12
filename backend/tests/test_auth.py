from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from app.auth import create_access_token, hash_password
from app.database import get_db_session
from app.main import app
from app.models.users import User


class _ScalarResult:
    def __init__(self, value: object) -> None:
        self._value = value

    def scalar_one_or_none(self) -> object:
        return self._value


class _AuthSession:
    def __init__(self, user: User | None) -> None:
        self.user = user
        self.added: list[object] = []

    async def execute(self, stmt) -> _ScalarResult:
        return _ScalarResult(self.user)

    async def get(self, model, key: int) -> User | None:
        if self.user is not None and self.user.id == key:
            return self.user
        return None

    def add(self, obj: object) -> None:
        self.added.append(obj)

    async def commit(self) -> None:
        return None


@pytest.mark.anyio
async def test_login_success_and_token_verification(client: httpx.AsyncClient) -> None:
    user = User(
        id=1,
        email="tester@example.com",
        hashed_password=hash_password("secret"),
        role="admin",
        is_active=True,
        created_at=datetime.now(UTC),
    )
    session = _AuthSession(user)

    async def override_db():
        yield session

    app.dependency_overrides[get_db_session] = override_db
    try:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "tester@example.com", "password": "secret"},
        )
        assert login.status_code == 200
        payload = login.json()
        assert payload["code"] == 0
        assert payload["message"] == "success"
        assert payload["data"]["token_type"] == "bearer"
        assert payload["request_id"]

        me = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {payload['data']['access_token']}"},
        )
        assert me.status_code == 200
        me_payload = me.json()
        assert me_payload["data"]["email"] == "tester@example.com"
        assert me_payload["data"]["role"] == "admin"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_login_rejects_invalid_password(client: httpx.AsyncClient) -> None:
    user = User(
        id=2,
        email="tester@example.com",
        hashed_password=hash_password("secret"),
        role="user",
        is_active=True,
        created_at=datetime.now(UTC),
    )
    session = _AuthSession(user)

    async def override_db():
        yield session

    app.dependency_overrides[get_db_session] = override_db
    try:
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "tester@example.com", "password": "wrong-password"},
        )
        assert response.status_code == 401
        payload = response.json()
        assert payload["code"] == 20001
        assert payload["message"] == "invalid email or password"
        assert payload["data"] is None
        assert payload["request_id"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_me_rejects_invalid_token(client: httpx.AsyncClient) -> None:
    token = create_access_token({"sub": "tester@example.com", "uid": 1})
    head, body, sig = token.split(".")
    tampered = f"{head}.{body}.{('a' if sig[-1] != 'a' else 'b') + sig[1:]}"

    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered}"})

    assert response.status_code == 401
    payload = response.json()
    assert payload["code"] == 20001
    assert "invalid token" in payload["message"]
    assert payload["data"] is None
