from datetime import UTC, datetime

import httpx
import pytest

from app.auth import decode_access_token
from app.routers import datasets as datasets_router
from app.routers import predictions as predictions_router
from app.routers import training as training_router
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import DatasetListItem
from app.schemas.model import ModelCatalogItem, TrainingJobCreateResponse
from app.schemas.prediction import (
    PredictionJobCreateResponse,
    RealtimePredictResponse,
    RealtimePredictionPoint,
)


@pytest.mark.anyio
async def test_auth_is_required(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/models")

    assert response.status_code == 401
    payload = response.json()
    assert payload["code"] == 20001
    assert payload["message"] == "missing bearer token"
    assert payload["data"] is None
    assert "request_id" in payload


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

    assert response.status_code in {400, 401}
    payload = response.json()
    assert payload["code"] in {10001, 20001, 400}
    assert "invalid" in payload["message"].lower()


@pytest.mark.anyio
async def test_list_datasets_returns_paginated_envelope(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_list_datasets(session, *, page: int, page_size: int, keyword=None, status=None):
        assert page == 1
        assert page_size == 20
        return PaginatedResponse[DatasetListItem](
            items=[
                DatasetListItem(
                    id=1,
                    name="power-load",
                    description="Hourly load dataset",
                    status="ready",
                    owner_id=1,
                    current_version_id=10,
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
            ],
            page=1,
            page_size=20,
            total=1,
        )

    monkeypatch.setattr(datasets_router.service, "list_datasets", fake_list_datasets)

    response = await client.get("/api/v1/datasets", headers=auth_headers)

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["total"] == 1
    assert payload["items"][0]["name"] == "power-load"


@pytest.mark.anyio
async def test_model_catalog_returns_supported_models(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_list_supported_models():
        return [
            ModelCatalogItem(
                key="informer",
                name="Informer",
                description="Informer baseline",
                default_train_config={"epochs": 20},
            ),
            ModelCatalogItem(
                key="autoformer",
                name="Autoformer",
                description="Autoformer baseline",
                default_train_config={"epochs": 20},
            ),
            ModelCatalogItem(
                key="transformer",
                name="Transformer",
                description="Transformer baseline",
                default_train_config={"epochs": 20},
            ),
        ]

    monkeypatch.setattr(training_router.service, "list_supported_models", fake_list_supported_models)

    response = await client.get("/api/v1/models", headers=auth_headers)

    assert response.status_code == 200
    payload = response.json()
    assert [item["key"] for item in payload["data"]] == ["informer", "autoformer", "transformer"]


@pytest.mark.anyio
async def test_train_alias_returns_task_ids(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_create_training_job(payload, *, session=None, audit=None):
        assert payload.dataset_version_id == 12
        assert payload.model_type == "autoformer"
        return TrainingJobCreateResponse(
            training_job_id=7,
            task_id=101,
            status="queued",
        )

    monkeypatch.setattr(training_router.service, "create_training_job", fake_create_training_job)

    response = await client.post(
        "/api/v1/train",
        headers=auth_headers,
        json={
            "dataset_version_id": 12,
            "model_type": "autoformer",
            "train_config": {"epochs": 5},
            "runtime_config": {"device": "cpu"},
        },
    )

    assert response.status_code == 202
    payload = response.json()["data"]
    assert payload["training_job_id"] == 7
    assert payload["task_id"] == 101
    assert payload["status"] == "queued"


@pytest.mark.anyio
async def test_realtime_predict_returns_envelope(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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
        return RealtimePredictResponse(
            model_version_id=8,
            prediction_points=[
                RealtimePredictionPoint(ts=datetime(2026, 3, 10, 2, 0, tzinfo=UTC), value=229.1),
                RealtimePredictionPoint(ts=datetime(2026, 3, 10, 3, 0, tzinfo=UTC), value=230.4),
            ],
            summary_metrics={"count": 2},
            warnings=[],
        )

    monkeypatch.setattr(predictions_router.service, "realtime_predict", fake_realtime_predict)

    response = await client.post(
        "/api/v1/predict/realtime",
        headers=auth_headers,
        json={
            "model_version_id": 8,
            "series": [
                {"ts": "2026-03-10T00:00:00Z", "values": {"load": 231.5}},
                {"ts": "2026-03-10T01:00:00Z", "values": {"load": 228.9}},
            ],
            "predict_config": {"horizon": 2},
        },
    )

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["model_version_id"] == 8
    assert len(payload["prediction_points"]) == 2
    assert payload["summary_metrics"]["count"] == 2


@pytest.mark.anyio
async def test_create_prediction_job_returns_ids(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_create_prediction_job(payload, *, session=None, audit=None):
        assert payload.model_version_id == 8
        assert payload.dataset_version_id == 12
        return PredictionJobCreateResponse(
            prediction_job_id=9,
            task_id=202,
            status="queued",
        )

    monkeypatch.setattr(predictions_router.service, "create_prediction_job", fake_create_prediction_job)

    response = await client.post(
        "/api/v1/prediction-jobs",
        headers=auth_headers,
        json={
            "model_version_id": 8,
            "dataset_version_id": 12,
            "predict_config": {"horizon": 24},
            "output_format": "csv",
        },
    )

    assert response.status_code == 202
    payload = response.json()["data"]
    assert payload["prediction_job_id"] == 9
    assert payload["task_id"] == 202
    assert payload["status"] == "queued"


@pytest.mark.anyio
async def test_validation_errors_use_envelope(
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
    assert payload["data"] is None
    assert "errors" in payload["details"]
