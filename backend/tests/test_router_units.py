from __future__ import annotations

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.models.task_run import TaskRun
from app.schemas.auth import UserClaims


class SessionGetOnly:
    def __init__(self, objects: dict[tuple[type, int], object] | None = None) -> None:
        self._objects = objects or {}

    async def get(self, model, key):
        return self._objects.get((model, key))


def _admin_claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


@pytest.mark.anyio
async def test_dataset_version_not_found_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield SessionGetOnly()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/dataset-versions/999", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "dataset version 999 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_create_training_job_missing_dataset_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield SessionGetOnly()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/training-jobs",
            headers={"Authorization": "Bearer test-token"},
            json={
                "dataset_version_id": 12,
                "model_type": "informer",
                "train_config": {"epochs": 20},
                "runtime_config": {"device": "cpu"},
            },
        )

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "dataset version 12 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_realtime_prediction_missing_model_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield SessionGetOnly()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/predictions/realtime",
            headers={"Authorization": "Bearer test-token"},
            json={
                "model_version_id": 8,
                "series": [{"timestamp": "2026-03-10T00:00:00Z", "values": {"load": 1.0}}],
                "predict_config": {"horizon": 1},
            },
        )

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "model version 8 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_cancel_task_rejects_terminal_status(client: httpx.AsyncClient) -> None:
    terminal_task = TaskRun(
        id=501,
        task_type="training",
        business_type="training_job",
        business_id=301,
        status="succeeded",
        progress=1.0,
    )

    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield SessionGetOnly({(TaskRun, 501): terminal_task})

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post("/api/v1/tasks/501/cancel", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert "cannot be cancelled" in payload["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_retry_task_rejects_non_retryable_status(client: httpx.AsyncClient) -> None:
    running_task = TaskRun(
        id=701,
        task_type="training",
        business_type="training_job",
        business_id=401,
        status="running",
        progress=0.5,
    )

    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield SessionGetOnly({(TaskRun, 701): running_task})

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post("/api/v1/tasks/701/retry", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert "cannot be retried" in payload["message"]
    finally:
        app.dependency_overrides.clear()
