from __future__ import annotations

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.models.dataset_version import DatasetVersion
from app.schemas.auth import UserClaims


@pytest.mark.anyio
async def test_create_training_job_rejects_missing_dataset_with_real_service(client: httpx.AsyncClient) -> None:
    class _SessionGetOnly:
        async def get(self, model, key):
            if model is DatasetVersion:
                return None
            return None

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield _SessionGetOnly()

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
        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "dataset version 12 does not exist" in payload["message"]
        assert payload["data"] is None
        assert payload["request_id"]
    finally:
        app.dependency_overrides.clear()
