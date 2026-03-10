from __future__ import annotations

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.routers import training as training_router
from app.schemas.auth import UserClaims
from app.schemas.model import TrainingJobCreateResponse


@pytest.mark.anyio
async def test_create_training_job(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield object()

    async def fake_create_training_job(payload, *, session=None, audit=None):
        assert payload.dataset_version_id == 12
        assert payload.model_type == "informer"
        assert payload.train_config["epochs"] == 20
        assert audit and audit.user_id == 101
        return TrainingJobCreateResponse(training_job_id=301, task_id=901, status="queued")

    monkeypatch.setattr(training_router.service, "create_training_job", fake_create_training_job)

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/training-jobs",
            headers={"Authorization": "Bearer test-token"},
            json={
                "dataset_version_id": 12,
                "model_type": "informer",
                "train_config": {
                    "seq_len": 96,
                    "label_len": 48,
                    "pred_len": 24,
                    "batch_size": 32,
                    "epochs": 20,
                    "learning_rate": 0.0001,
                },
                "runtime_config": {"device": "cpu", "num_workers": 2},
            },
        )
        assert response.status_code == 202
        payload = response.json()
        assert payload["code"] == 0
        assert payload["message"] == "success"
        assert payload["data"]["training_job_id"] == 301
        assert payload["data"]["task_id"] == 901
        assert payload["data"]["status"] == "queued"
        assert payload["request_id"]
    finally:
        app.dependency_overrides.clear()
