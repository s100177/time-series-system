from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.routers import dataset_versions as dataset_versions_router
from app.routers import metrics as metrics_router
from app.routers import models as models_router
from app.routers import prediction_jobs as prediction_jobs_router
from app.schemas.auth import UserClaims
from app.schemas.dataset import DatasetQualityReportResponse, DatasetVersionRead, PreprocessTaskResponse
from app.schemas.model import ModelCatalogItem, ModelCreate, ModelRead


def _request() -> SimpleNamespace:
    return SimpleNamespace(
        state=SimpleNamespace(request_id="req-router"),
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"user-agent": "pytest"},
    )


@pytest.mark.anyio
async def test_legacy_models_router_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list_models():
        return [
            ModelRead(
                id=1,
                model_name="forecast",
                model_type="informer",
                version_no="1.0.0",
                status="registered",
                train_config={"epochs": 1},
                created_at=datetime.now(UTC),
            )
        ]

    async def fake_catalog():
        return [
            ModelCatalogItem(
                key="informer",
                name="Informer",
                description="baseline",
                default_train_config={"epochs": 20},
            )
        ]

    async def fake_create_model(payload):
        return ModelRead(
            id=2,
            model_name=payload.model_name,
            model_type=payload.model_type,
            version_no=payload.version_no,
            status="registered",
            train_config=payload.train_config,
            created_at=datetime.now(UTC),
        )

    monkeypatch.setattr(models_router.service, "list_models", fake_list_models)
    monkeypatch.setattr(models_router.service, "list_supported_models", fake_catalog)
    monkeypatch.setattr(models_router.service, "create_model", fake_create_model)

    claims = UserClaims(sub="api-user")
    listed = await models_router.list_models(_request(), claims)
    catalog = await models_router.list_model_catalog(_request(), claims)
    created = await models_router.create_model(
        _request(),
        ModelCreate(model_name="m2", model_type="informer", version_no="1.0", train_config={}),
        claims,
    )

    assert listed.data[0].id == 1
    assert catalog.data[0].key == "informer"
    assert created.data.id == 2


@pytest.mark.anyio
async def test_legacy_prediction_jobs_and_metrics_routers() -> None:
    claims = UserClaims(sub="api-user")
    metrics = await metrics_router.metrics_summary(_request(), claims)
    jobs = await prediction_jobs_router.list_prediction_jobs(_request(), claims, page=2, page_size=5)
    detail = await prediction_jobs_router.get_prediction_job(9, _request(), claims)
    results = await prediction_jobs_router.get_prediction_job_results(9, _request(), claims)

    assert metrics.data["queued_tasks"] == 0
    assert jobs.data["page"] == 2
    assert detail.data["prediction_job_id"] == "9"
    assert results.data["summary"] == "not_implemented"


@pytest.mark.anyio
async def test_dataset_versions_router_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get_dataset_version(session, version_id):
        return DatasetVersionRead(
            id=version_id,
            dataset_id=1,
            version_no=1,
            source_type="upload",
            raw_file_uri="/tmp/raw.csv",
            processed_file_uri="/tmp/processed.csv",
            time_column="ts",
            target_columns=["value"],
            feature_columns=[],
            frequency="1h",
            row_count=3,
            status="ready",
            schema_snapshot={},
            preprocess_snapshot={},
            created_by=1,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

    async def fake_trigger_preprocess(session, *, version_id, config, audit=None):
        return PreprocessTaskResponse(task_id=11, status="queued")

    async def fake_quality_report(session, *, version_id):
        return DatasetQualityReportResponse(
            dataset_version_id=version_id,
            report={"rows": 3},
            generated_at=datetime.now(UTC),
        )

    monkeypatch.setattr(dataset_versions_router.service, "get_dataset_version", fake_get_dataset_version)
    monkeypatch.setattr(dataset_versions_router.service, "trigger_preprocess", fake_trigger_preprocess)
    monkeypatch.setattr(dataset_versions_router.service, "get_quality_report", fake_quality_report)

    claims = UserClaims(sub="api-user", uid=1)
    session = object()
    read = await dataset_versions_router.get_dataset_version(7, _request(), claims, session)
    preprocess = await dataset_versions_router.trigger_dataset_preprocess(
        7,
        SimpleNamespace(model_dump=lambda: {}, missing_value_strategy="mean", scaling_strategy="standard"),
        _request(),
        claims,
        session,
    )
    report = await dataset_versions_router.get_quality_report(7, _request(), claims, session)

    assert read.data.id == 7
    assert preprocess.data.task_id == 11
    assert report.data.dataset_version_id == 7
