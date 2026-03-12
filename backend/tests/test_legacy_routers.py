from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.auth import decode_access_token, get_current_user
from app.database import get_async_session, get_db_session
from app.main import app
from app.models.audit_log import AuditLog
from app.models.model_version import ModelVersion
from app.schemas.auth import UserClaims


class SessionGetOnly:
    async def get(self, model, key):
        if model is ModelVersion:
            return None
        return None


class ExecuteNoneSession:
    async def execute(self, stmt):
        return SimpleNamespace(scalar_one_or_none=lambda: None)


def _admin_claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


@pytest.mark.anyio
async def test_auth_token_compat_endpoint_still_works(client: httpx.AsyncClient) -> None:
    class TokenSession:
        def __init__(self) -> None:
            self.added: list[object] = []
            self.commit = AsyncMock()

        def add(self, obj: object) -> None:
            self.added.append(obj)

    session = TokenSession()

    async def override_db():
        yield session

    app.dependency_overrides[get_db_session] = override_db
    try:
        response = await client.post("/api/v1/auth/token")

        assert response.status_code == 200
        payload = response.json()
        assert payload["code"] == 0
        assert payload["data"]["token_type"] == "bearer"
        claims = decode_access_token(payload["data"]["access_token"])
        assert claims.sub == "api-user"
        assert session.commit.await_count == 1
        assert any(isinstance(item, AuditLog) and item.action == "token_compat_issue" for item in session.added)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_train_alias_missing_job_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield ExecuteNoneSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/train/123", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "training job 123 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_predict_alias_missing_model_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield SessionGetOnly()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/predict/realtime",
            headers={"Authorization": "Bearer test-token"},
            json={
                "model_version_id": 9,
                "series": [{"timestamp": "2026-03-10T00:00:00Z", "values": {"load": 10.0}}],
                "predict_config": {"horizon": 1},
            },
        )

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "model version 9 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()
