from __future__ import annotations

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.schemas.auth import UserClaims


class ScalarNoneResult:
    def scalar_one_or_none(self):
        return None


class ExecuteNoneSession:
    async def execute(self, stmt):
        return ScalarNoneResult()


def _admin_claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


@pytest.mark.anyio
async def test_upload_dataset_rejects_invalid_target_columns(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield ExecuteNoneSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/datasets/upload",
            headers={"Authorization": "Bearer test-token"},
            files={"file": ("demo.csv", b"ts,load\n2026-03-10T00:00:00Z,231.5\n", "text/csv")},
            data={
                "name": "load-dataset",
                "description": "demo",
                "time_column": "ts",
                "target_columns": "[invalid-json",
                "frequency": "1h",
            },
        )

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert payload["data"] is None
        assert "hint" in payload["details"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_get_dataset_missing_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield ExecuteNoneSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/datasets/5", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "dataset 5 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_preview_dataset_missing_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield ExecuteNoneSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/datasets/5/preview?rows=2", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "dataset 5 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()
