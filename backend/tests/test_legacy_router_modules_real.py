from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.routers import health as health_router
from app.schemas.auth import UserClaims


def _claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


@pytest.mark.anyio
async def test_models_route_returns_real_catalog(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await client.get("/api/v1/models", headers=auth_headers)

    assert response.status_code == 200
    payload = response.json()["data"]
    assert len(payload) >= 1
    assert any(item["model_type"] == "informer" for item in payload)


@pytest.mark.anyio
async def test_metrics_summary_uses_real_route_contract(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class MetricsSession:
        def __init__(self) -> None:
            self.values = [30, 6, 3, 4, 2, 1, 8, 2, 5, 2, 1]

        async def execute(self, stmt):
            return SimpleNamespace(scalar_one=lambda: self.values.pop(0))

    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield MetricsSession()

    monkeypatch.setattr(
        health_router.celery_app,
        "control",
        SimpleNamespace(inspect=lambda timeout=1.0: SimpleNamespace(ping=lambda: {"w1": "pong"})),
    )

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/metrics/summary", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["task_total_today"] == 6
        assert payload["task_success_rate"] == 0.5
        assert payload["task_failed_rate"] == 0.25
        assert payload["active_workers"] == 1
        assert payload["window"] == "1h"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_prediction_job_results_missing_job_returns_404(client: httpx.AsyncClient) -> None:
    class SessionGetOnly:
        async def get(self, model, key):
            return None

    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield SessionGetOnly()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/prediction-jobs/999/results", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "prediction job 999 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()
