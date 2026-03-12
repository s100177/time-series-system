from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from app.auth import decode_access_token, get_current_user
from app.database import get_async_session
from app.main import app
from app.routers import health as health_router
from app.schemas.auth import UserClaims


def _admin_claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


@pytest.mark.anyio
async def test_auth_is_required(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/models")

    assert response.status_code == 401
    payload = response.json()
    assert payload["code"] == 20001
    assert payload["message"] == "missing bearer token"


@pytest.mark.anyio
async def test_create_token_returns_valid_jwt(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/token")

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["token_type"] == "bearer"
    claims = decode_access_token(payload["data"]["access_token"])
    assert claims.sub == "api-user"


@pytest.mark.anyio
async def test_invalid_jwt_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.get(
        "/api/v1/models",
        headers={"Authorization": "Bearer invalid.token.value"},
    )

    assert response.status_code == 401
    payload = response.json()
    assert payload["code"] == 20001
    assert "invalid" in payload["message"].lower()


@pytest.mark.anyio
async def test_train_alias_validation_errors_use_envelope(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/api/v1/train",
        headers=auth_headers,
        json={
            "dataset_version_id": 0,
            "model_type": "informer",
            "train_config": {"epochs": 1},
            "runtime_config": {},
        },
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == 10001
    assert payload["message"] == "parameter validation failed"
    assert "errors" in payload["details"]


@pytest.mark.anyio
async def test_predict_alias_validation_errors_use_envelope(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/api/v1/predict/realtime",
        headers=auth_headers,
        json={
            "model_version_id": 8,
            "series": [],
            "predict_config": {"horizon": 1},
        },
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == 10001
    assert payload["message"] == "parameter validation failed"
    assert "errors" in payload["details"]


@pytest.mark.anyio
async def test_metrics_summary_contract_fields(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MetricsSession:
        def __init__(self) -> None:
            self.values = [40, 10, 8, 3, 2, 1, 12, 3, 7, 5, 4]

        async def execute(self, stmt):
            return SimpleNamespace(scalar_one=lambda: self.values.pop(0))

    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield MetricsSession()

    monkeypatch.setattr(
        health_router.celery_app,
        "control",
        SimpleNamespace(inspect=lambda timeout=1.0: SimpleNamespace(ping=lambda: {"w1": "pong", "w2": "pong"})),
    )

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/metrics/summary", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["task_total_today"] == 10
        assert payload["task_success_rate"] == 0.8
        assert payload["task_failed_rate"] == 0.25
        assert payload["active_workers"] == 2
        assert payload["window"] == "1h"
    finally:
        app.dependency_overrides.clear()
