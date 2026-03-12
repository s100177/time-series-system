from __future__ import annotations

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.models.model_version import ModelVersion
from app.schemas.auth import UserClaims


@pytest.mark.anyio
async def test_realtime_prediction_rejects_missing_model_with_real_service(client: httpx.AsyncClient) -> None:
    class _SessionGetOnly:
        async def get(self, model, key):
            if model is ModelVersion:
                return None
            return None

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield _SessionGetOnly()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        realtime = await client.post(
            "/api/v1/predictions/realtime",
            headers={"Authorization": "Bearer test-token"},
            json={
                "model_version_id": 8,
                "series": [
                    {"timestamp": "2026-03-10T00:00:00Z", "values": {"load": 231.5}},
                    {"timestamp": "2026-03-10T01:00:00Z", "values": {"load": 228.9}},
                ],
                "predict_config": {"horizon": 2},
            },
        )
        assert realtime.status_code == 404
        realtime_payload = realtime.json()
        assert realtime_payload["code"] == 10004
        assert "model version 8 does not exist" in realtime_payload["message"]
        assert realtime_payload["data"] is None
        assert realtime_payload["request_id"]
    finally:
        app.dependency_overrides.clear()
