from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.routers import predictions as predictions_router
from app.schemas.auth import UserClaims
from app.schemas.prediction import (
    PredictionJobCreateResponse,
    RealtimePredictResponse,
    RealtimePredictionPoint,
)


@pytest.mark.anyio
async def test_realtime_and_batch_predictions(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield object()

    async def fake_realtime_predict(
        *,
        model_version_id: int,
        series,
        predict_config,
        session=None,
        audit=None,
    ):
        assert model_version_id == 8
        assert len(series) == 2
        assert predict_config["horizon"] == 2
        assert audit and audit.user_id == 101
        return RealtimePredictResponse(
            model_version_id=8,
            prediction_points=[
                RealtimePredictionPoint(ts=datetime(2026, 3, 10, 2, 0, tzinfo=UTC), value=229.1),
                RealtimePredictionPoint(ts=datetime(2026, 3, 10, 3, 0, tzinfo=UTC), value=230.4),
            ],
            summary_metrics={"count": 2},
            warnings=[],
        )

    async def fake_create_prediction_job(payload, *, session=None, audit=None):
        assert payload.model_version_id == 8
        assert payload.dataset_version_id == 12
        assert audit and audit.user_id == 101
        return PredictionJobCreateResponse(prediction_job_id=402, task_id=902, status="queued")

    monkeypatch.setattr(predictions_router.service, "realtime_predict", fake_realtime_predict)
    monkeypatch.setattr(predictions_router.service, "create_prediction_job", fake_create_prediction_job)

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        realtime = await client.post(
            "/api/v1/predictions/realtime",
            headers={"Authorization": "Bearer test-token"},
            json={
                "model_version_id": 8,
                "series": [
                    {"ts": "2026-03-10T00:00:00Z", "values": {"load": 231.5}},
                    {"ts": "2026-03-10T01:00:00Z", "values": {"load": 228.9}},
                ],
                "predict_config": {"horizon": 2},
            },
        )
        assert realtime.status_code == 200
        realtime_payload = realtime.json()
        assert realtime_payload["code"] == 0
        assert realtime_payload["data"]["model_version_id"] == 8
        assert len(realtime_payload["data"]["prediction_points"]) == 2

        batch = await client.post(
            "/api/v1/prediction-jobs",
            headers={"Authorization": "Bearer test-token"},
            json={
                "model_version_id": 8,
                "dataset_version_id": 12,
                "predict_config": {"horizon": 24},
                "output_format": "csv",
            },
        )
        assert batch.status_code == 202
        batch_payload = batch.json()
        assert batch_payload["code"] == 0
        assert batch_payload["data"]["prediction_job_id"] == 402
        assert batch_payload["data"]["task_id"] == 902
        assert batch_payload["data"]["status"] == "queued"
    finally:
        app.dependency_overrides.clear()
