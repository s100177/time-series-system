from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.routers import datasets as datasets_router
from app.routers import dataset_versions as dataset_versions_router
from app.routers import health as health_router
from app.routers import predictions as predictions_router
from app.routers import tasks as tasks_router
from app.routers import training as training_router
from app.schemas.auth import UserClaims
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import (
    DatasetListItem,
    DatasetPreviewResponse,
    DatasetRead,
    DatasetUploadResponse,
    DatasetVersionRead,
    PreprocessTaskResponse,
)
from app.schemas.model import (
    ModelVersionDetail,
    ModelVersionListItem,
    TrainingJobCreateResponse,
    TrainingJobDetail,
    TrainingJobListItem,
)
from app.schemas.prediction import (
    PredictionJobCreateResponse,
    PredictionJobDetail,
    PredictionJobListItem,
    PredictionJobResultSummary,
    PredictionResultSamplePoint,
    RealtimePredictResponse,
    RealtimePredictionPoint,
)
from app.schemas.task import TaskActionResponse, TaskDetail, TaskListItem, TaskLogItem


def _request() -> SimpleNamespace:
    return SimpleNamespace(
        state=SimpleNamespace(request_id="req-unit"),
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"user-agent": "pytest"},
    )


@pytest.mark.anyio
async def test_datasets_router_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)

    async def fake_list_datasets(session, *, page, page_size, keyword=None, status=None):
        return PaginatedResponse[DatasetListItem](
            items=[
                DatasetListItem(
                    id=1,
                    name="demo",
                    description="demo",
                    status="ready",
                    owner_id=1,
                    current_version_id=2,
                    created_at=now,
                    updated_at=now,
                )
            ],
            page=page,
            page_size=page_size,
            total=1,
        )

    async def fake_get_dataset(session, dataset_id):
        return DatasetRead(
            id=dataset_id,
            name="demo",
            description="demo",
            status="ready",
            owner_id=1,
            current_version_id=2,
            created_at=now,
            updated_at=now,
            versions=[],
        )

    async def fake_preview(session, dataset_id, *, rows=100):
        return DatasetPreviewResponse(
            dataset_id=dataset_id,
            dataset_version_id=2,
            columns=["ts", "value"],
            rows=[{"ts": "2026-01-01", "value": 1.0}],
            preview_count=1,
            row_count=1,
        )

    monkeypatch.setattr(datasets_router.service, "list_datasets", fake_list_datasets)
    monkeypatch.setattr(datasets_router.service, "get_dataset", fake_get_dataset)
    monkeypatch.setattr(datasets_router.service, "get_preview", fake_preview)

    claims = UserClaims(sub="api-user")
    session = object()
    listed = await datasets_router.list_datasets(_request(), claims, session, page=2, page_size=5, keyword="d")
    detail = await datasets_router.get_dataset(1, _request(), claims, session)
    preview = await datasets_router.get_dataset_preview(1, _request(), claims, session, rows=1)

    assert listed.data.page == 2
    assert detail.data.id == 1
    assert preview.data.preview_count == 1


@pytest.mark.anyio
async def test_datasets_router_upload_and_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)

    class FakeUploadFile:
        filename = "demo.csv"
        content_type = "text/csv"

    async def fake_create_dataset_with_file(session, *, file, metadata, audit=None):
        assert metadata.target_columns == ["value", "load"]
        return SimpleNamespace(id=2, dataset_id=1, status="uploaded")

    async def fake_trigger_preprocess(session, *, version_id, config, audit=None):
        return PreprocessTaskResponse(task_id=9, status="queued")

    monkeypatch.setattr(datasets_router.service, "create_dataset_with_file", fake_create_dataset_with_file)
    monkeypatch.setattr(datasets_router.service, "trigger_preprocess", fake_trigger_preprocess)

    claims = UserClaims(sub="api-user", uid=1)
    session = object()
    response = await datasets_router.upload_dataset(
        _request(),
        file=FakeUploadFile(),
        name="demo",
        description="demo",
        time_column="ts",
        target_columns='["value", "load"]',
        frequency="1h",
        claims=claims,
        session=session,
    )

    assert datasets_router._extract_ip(SimpleNamespace(client=None, headers={})) is None
    assert datasets_router._parse_target_columns("   ") == []
    assert datasets_router._parse_target_columns("value, load") == ["value", "load"]
    assert response.data == DatasetUploadResponse(dataset_id=1, dataset_version_id=2, status="uploaded")


@pytest.mark.anyio
async def test_training_and_predictions_and_tasks_routers(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)
    claims = UserClaims(sub="api-user", uid=1)
    session = object()

    async def fake_create_training_job(payload, session=None, audit=None):
        return TrainingJobCreateResponse(training_job_id=1, task_id=2, status="queued")

    async def fake_list_training_jobs(**kwargs):
        return PaginatedResponse[TrainingJobListItem](
            items=[
                TrainingJobListItem(
                    id=1,
                    dataset_version_id=1,
                    task_run_id=2,
                    model_type="informer",
                    status="queued",
                    train_config={},
                    runtime_config=None,
                    best_model_version_id=None,
                    created_at=now,
                    started_at=None,
                    finished_at=None,
                )
            ],
            page=1,
            page_size=20,
            total=1,
        )

    async def fake_get_training_job(job_id, session=None):
        return TrainingJobDetail(
            id=job_id,
            dataset_version_id=1,
            task_run_id=2,
            model_type="informer",
            status="queued",
            train_config={},
            runtime_config=None,
            best_model_version_id=None,
            created_at=now,
            started_at=None,
            finished_at=None,
            progress=0.0,
            queue_name="training",
            retry_count=0,
            error_code=None,
            error_message=None,
            train_metrics=None,
            loss_curve_path=None,
        )

    async def fake_list_model_versions(**kwargs):
        return PaginatedResponse[ModelVersionListItem](
            items=[
                ModelVersionListItem(
                    id=3,
                    training_job_id=1,
                    model_name="m",
                    model_type="informer",
                    version_no="1",
                    status="ready",
                    model_file_uri="/tmp/model",
                    config_snapshot_uri="/tmp/cfg",
                    framework="pytorch",
                    framework_version="2.x",
                    created_at=now,
                    updated_at=now,
                )
            ],
            page=1,
            page_size=20,
            total=1,
        )

    async def fake_get_model_version(version_id, session=None):
        return ModelVersionDetail(
            id=version_id,
            training_job_id=1,
            model_name="m",
            model_type="informer",
            version_no="1",
            status="ready",
            model_file_uri="/tmp/model",
            config_snapshot_uri="/tmp/cfg",
            framework="pytorch",
            framework_version="2.x",
            train_metrics_snapshot={"mae": 0.1},
            created_at=now,
            updated_at=now,
        )

    async def fake_realtime_predict(**kwargs):
        return RealtimePredictResponse(
            model_version_id=8,
            prediction_points=[RealtimePredictionPoint(ts=now, value=1.2)],
            summary_metrics={"count": 1},
            warnings=[],
        )

    async def fake_create_prediction_job(payload, session=None, audit=None):
        return PredictionJobCreateResponse(prediction_job_id=5, task_id=6, status="queued")

    async def fake_list_prediction_jobs(**kwargs):
        return PaginatedResponse[PredictionJobListItem](
            items=[
                PredictionJobListItem(
                    id=5,
                    model_version_id=8,
                    dataset_version_id=1,
                    task_run_id=6,
                    status="queued",
                    input_file_uri=None,
                    result_file_uri=None,
                    created_at=now,
                    started_at=None,
                    finished_at=None,
                )
            ],
            page=1,
            page_size=20,
            total=1,
        )

    async def fake_get_prediction_job(job_id, session=None):
        return PredictionJobDetail(
            id=job_id,
            model_version_id=8,
            dataset_version_id=1,
            task_run_id=6,
            status="queued",
            input_file_uri=None,
            result_file_uri=None,
            created_at=now,
            started_at=None,
            finished_at=None,
            predict_config={},
            result_summary={},
            progress=0.0,
            queue_name="prediction",
            retry_count=0,
            error_code=None,
            error_message=None,
        )

    async def fake_get_prediction_job_results(job_id, session=None):
        return PredictionJobResultSummary(
            prediction_job_id=job_id,
            status="succeeded",
            result_file_uri="/tmp/out.csv",
            summary_metrics={"mae": 0.1},
            total_points=1,
            sample_points=[PredictionResultSamplePoint(ts=now, series_key="chunk_0", value=1.2)],
        )

    async def fake_list_tasks(**kwargs):
        return PaginatedResponse[TaskListItem](
            items=[
                TaskListItem(
                    task_id=1,
                    task_type="training",
                    business_type="training_job",
                    business_id=1,
                    status="queued",
                    progress=0.0,
                    queue_name="training",
                    retry_count=0,
                    created_at=now,
                    started_at=None,
                    finished_at=None,
                )
            ],
            page=1,
            page_size=20,
            total=1,
        )

    async def fake_get_task(task_id, session=None):
        return TaskDetail(
            task_id=task_id,
            task_type="training",
            business_type="training_job",
            business_id=1,
            status="queued",
            progress=0.0,
            queue_name="training",
            retry_count=0,
            created_at=now,
            started_at=None,
            finished_at=None,
            celery_task_id="c1",
            worker_name=None,
            error_code=None,
            error_message=None,
            input_snapshot={},
            result_snapshot={},
        )

    async def fake_get_task_logs(*args, **kwargs):
        return PaginatedResponse[TaskLogItem](
            items=[TaskLogItem(id=1, task_run_id=1, level="info", message="ok", details=None, created_at=now)],
            page=1,
            page_size=20,
            total=1,
        )

    async def fake_cancel_task(task_id, session=None, audit=None):
        return TaskActionResponse(task_id=task_id, status="cancel_requested", message=None)

    async def fake_retry_task(task_id, session=None, audit=None):
        return TaskActionResponse(task_id=task_id, status="queued", message="retried")

    monkeypatch.setattr(training_router.service, "create_training_job", fake_create_training_job)
    monkeypatch.setattr(training_router.service, "list_training_jobs", fake_list_training_jobs)
    monkeypatch.setattr(training_router.service, "get_training_job", fake_get_training_job)
    monkeypatch.setattr(training_router.service, "list_model_versions", fake_list_model_versions)
    monkeypatch.setattr(training_router.service, "get_model_version", fake_get_model_version)
    monkeypatch.setattr(predictions_router.service, "realtime_predict", fake_realtime_predict)
    monkeypatch.setattr(predictions_router.service, "create_prediction_job", fake_create_prediction_job)
    monkeypatch.setattr(predictions_router.service, "list_prediction_jobs", fake_list_prediction_jobs)
    monkeypatch.setattr(predictions_router.service, "get_prediction_job", fake_get_prediction_job)
    monkeypatch.setattr(predictions_router.service, "get_prediction_job_results", fake_get_prediction_job_results)
    monkeypatch.setattr(tasks_router.service, "list_tasks", fake_list_tasks)
    monkeypatch.setattr(tasks_router.service, "get_task", fake_get_task)
    monkeypatch.setattr(tasks_router.service, "get_task_logs", fake_get_task_logs)
    monkeypatch.setattr(tasks_router.service, "cancel_task", fake_cancel_task)
    monkeypatch.setattr(tasks_router.service, "retry_task", fake_retry_task)

    train_create = await training_router.create_training_job(
        _request(),
        SimpleNamespace(dataset_version_id=1, model_type="informer", train_config={}, runtime_config={}),
        claims,
        session,
    )
    train_list = await training_router.list_training_jobs(_request(), claims, session)
    train_detail = await training_router.get_training_job(1, _request(), claims, session)
    versions = await training_router.list_model_versions(_request(), claims, session)
    version = await training_router.get_model_version(3, _request(), claims, session)

    pred_rt = await predictions_router.realtime_predict(
        _request(),
        SimpleNamespace(model_version_id=8, series=[], predict_config={}),
        claims,
        session,
    )
    pred_create = await predictions_router.create_prediction_job(
        _request(),
        SimpleNamespace(model_version_id=8, dataset_version_id=1, input_file_uri=None, predict_config={}, output_format="csv"),
        claims,
        session,
    )
    pred_list = await predictions_router.list_prediction_jobs(_request(), claims, session)
    pred_detail = await predictions_router.get_prediction_job(5, _request(), claims, session)
    pred_results = await predictions_router.get_prediction_job_results(5, _request(), claims, session)

    task_list = await tasks_router.list_tasks(_request(), claims, session)
    task_detail = await tasks_router.get_task(1, _request(), claims, session)
    task_logs = await tasks_router.get_task_logs(1, _request(), claims, session)
    task_cancel = await tasks_router.cancel_task(1, _request(), claims, session)
    task_retry = await tasks_router.retry_task(1, _request(), claims, session)

    assert train_create.data.training_job_id == 1
    assert train_list.data.total == 1
    assert train_detail.data.task_run_id == 2
    assert versions.data.items[0].id == 3
    assert version.data.id == 3
    assert pred_rt.data.model_version_id == 8
    assert pred_create.data.prediction_job_id == 5
    assert pred_list.data.total == 1
    assert pred_detail.data.id == 5
    assert pred_results.data.total_points == 1
    assert task_list.data.total == 1
    assert task_detail.data.task_id == 1
    assert task_logs.data.total == 1
    assert task_cancel.data.status == "cancel_requested"
    assert task_retry.data.status == "queued"
    assert training_router._extract_ip(SimpleNamespace(client=None, headers={})) is None
    assert predictions_router._extract_ip(SimpleNamespace(client=None, headers={})) is None
    assert tasks_router._extract_ip(SimpleNamespace(client=None, headers={})) is None
    assert dataset_versions_router._extract_ip(SimpleNamespace(client=None, headers={})) is None


@pytest.mark.anyio
async def test_health_router_metrics_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    claims = UserClaims(sub="api-user")
    session = object()

    async def fake_db(session_obj):
        return {"ok": False, "error": "db down", "latency_ms": 1.0}

    async def fake_redis():
        return {"ok": True, "latency_ms": 1.0}

    monkeypatch.setattr(health_router, "_db_check", fake_db)
    monkeypatch.setattr(health_router, "_redis_check", fake_redis)
    monkeypatch.setattr(
        "app.routers.health.celery_app.control.inspect",
        lambda timeout=1.0: SimpleNamespace(ping=lambda: {"w1": "pong"}),
    )

    class FakeSession:
        def __init__(self):
            self.values = [5, 1, 2, 1, 4, 1, 3, 2, 1]

        async def execute(self, stmt):
            return SimpleNamespace(scalar_one=lambda: self.values.pop(0))

    fake_session = FakeSession()

    health = await health_router.healthz(_request(), session)
    ready = await health_router.readyz(_request(), session)
    metrics = await health_router.metrics_summary(_request(), claims, fake_session)

    assert health.data["status"] == "degraded"
    assert ready.data["ready"] is False
    assert metrics.data["active_workers"] == 1


@pytest.mark.anyio
async def test_health_internal_checks_cover_success_and_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class GoodSession:
        async def execute(self, stmt):
            return None

    class BadSession:
        async def execute(self, stmt):
            raise RuntimeError("db down")

    class GoodRedis:
        async def ping(self):
            return True

        async def aclose(self):
            return None

    class BadRedis:
        async def ping(self):
            raise RuntimeError("redis down")

        async def aclose(self):
            return None

    monkeypatch.setattr("app.routers.health.redis.from_url", lambda *args, **kwargs: GoodRedis())
    good_db = await health_router._db_check(GoodSession())
    good_redis = await health_router._redis_check()

    monkeypatch.setattr("app.routers.health.redis.from_url", lambda *args, **kwargs: BadRedis())
    bad_db = await health_router._db_check(BadSession())
    bad_redis = await health_router._redis_check()

    assert good_db["ok"] is True
    assert good_redis["ok"] is True
    assert bad_db["ok"] is False
    assert bad_redis["ok"] is False
