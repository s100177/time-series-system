from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.error_handlers import BusinessException, ERROR_CODES
from app.models.dataset_version import DatasetVersion
from app.models.model_version import ModelVersion
from app.models.prediction_job import PredictionJob
from app.models.preprocess_job import PreprocessJob
from app.models.task_run import TaskRun
from app.models.training_job import TrainingJob
from app.services.prediction_service import AuditContext as PredictionAuditContext
from app.services.prediction_service import PredictionService
from app.services.task_service import AuditContext as TaskAuditContext
from app.services.task_service import TaskService
from app.services.training_service import AuditContext as TrainingAuditContext
from app.services.training_service import TrainingService


class FakeScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one(self):
        return self._value

    def scalar_one_or_none(self):
        return self._value

    def scalars(self):
        return SimpleNamespace(all=lambda: list(self._value))


class FakeSession:
    def __init__(self, mapping: dict[tuple[type, int], object] | None = None):
        self.mapping = mapping or {}
        self.added: list[object] = []
        self._next_id = 100
        self.commit = AsyncMock()
        self._execute_queue: list[FakeScalarResult] = []

    async def get(self, model, key):
        return self.mapping.get((model, key))

    def add(self, obj) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = self._next_id
                self._next_id += 1

    async def execute(self, stmt):
        if not self._execute_queue:
            raise AssertionError(f"unexpected execute: {stmt}")
        return self._execute_queue.pop(0)


class GuardedSession(FakeSession):
    async def execute(self, stmt):
        raise AssertionError(f"execute should not run for invalid filters: {stmt}")


@dataclass
class FakePredictResult:
    prediction_points: list[dict[str, object]]
    summary_metrics: dict[str, float]
    warnings: list[str]


def _ready_dataset_version(version_id: int = 12) -> DatasetVersion:
    now = datetime.now(UTC)
    return DatasetVersion(
        id=version_id,
        dataset_id=3,
        version_no=1,
        source_type="csv",
        raw_file_uri="/tmp/raw.csv",
        processed_file_uri="/tmp/processed.csv",
        time_column="ts",
        target_columns=["load"],
        feature_columns=["temp"],
        frequency="1h",
        row_count=24,
        status="ready",
        schema_snapshot={},
        preprocess_snapshot={},
        created_by=1,
        created_at=now,
        updated_at=now,
    )


def _ready_model_version(version_id: int = 8) -> ModelVersion:
    now = datetime.now(UTC)
    return ModelVersion(
        id=version_id,
        training_job_id=7,
        model_name="load-model",
        model_type="informer",
        version_no="1",
        status="ready",
        model_file_uri="/tmp/model.pt",
        config_snapshot_uri="/tmp/config.json",
        train_metrics_snapshot={"mae": 0.1},
        framework="pytorch",
        framework_version="2.x",
        created_at=now,
        updated_at=now,
    )


@pytest.mark.anyio
async def test_training_service_create_job_success(monkeypatch: pytest.MonkeyPatch) -> None:
    service = TrainingService()
    session = FakeSession({(DatasetVersion, 12): _ready_dataset_version(12)})
    audit = TrainingAuditContext("req-1", 9, "127.0.0.1", "pytest")

    async def fake_supported_models():
        return [SimpleNamespace(model_type="informer"), SimpleNamespace(model_type="autoformer")]

    fake_async_result = SimpleNamespace(id="celery-training-1")

    monkeypatch.setattr(service.model_service, "list_supported_models", fake_supported_models)
    monkeypatch.setattr(
        "app.tasks.train_model",
        SimpleNamespace(apply_async=lambda **kwargs: fake_async_result),
    )

    payload = SimpleNamespace(
        dataset_version_id=12,
        model_type="informer",
        train_config={"epochs": 5},
        runtime_config={"device": "cpu"},
        model_dump=lambda: {
            "dataset_version_id": 12,
            "model_type": "informer",
            "train_config": {"epochs": 5},
            "runtime_config": {"device": "cpu"},
        },
    )

    response = await service.create_training_job(payload, session=session, audit=audit)

    assert response.status == "queued"
    assert response.training_job_id > 0
    assert response.task_id > 0
    training_job = next(item for item in session.added if isinstance(item, TrainingJob))
    task_run = next(item for item in session.added if isinstance(item, TaskRun))
    assert training_job.status == "queued"
    assert task_run.celery_task_id == "celery-training-1"


@pytest.mark.anyio
async def test_training_service_rejects_non_ready_dataset() -> None:
    service = TrainingService()
    version = _ready_dataset_version(12)
    version.status = "processing"
    session = FakeSession({(DatasetVersion, 12): version})
    payload = SimpleNamespace(dataset_version_id=12, model_type="informer", train_config={}, runtime_config={})

    with pytest.raises(BusinessException) as exc:
        await service.create_training_job(payload, session=session)

    assert exc.value.code == 30004


@pytest.mark.anyio
async def test_prediction_service_realtime_predict_success(monkeypatch: pytest.MonkeyPatch) -> None:
    service = PredictionService()
    session = FakeSession({(ModelVersion, 8): _ready_model_version(8)})
    audit = PredictionAuditContext("req-2", 1, "127.0.0.1", "pytest")

    fake_adapter = SimpleNamespace(
        predict=lambda **kwargs: FakePredictResult(
            prediction_points=[{"ts": "2026-03-10T02:00:00Z", "value": 12.5}],
            summary_metrics={"count": 1.0},
            warnings=[],
        )
    )
    monkeypatch.setattr("app.services.prediction_service._get_tslib_adapter", lambda: fake_adapter)

    response = await service.realtime_predict(
        model_version_id=8,
        series=[{"timestamp": "2026-03-10T00:00:00Z", "values": {"load": 10.0}}],
        predict_config={"horizon": 1},
        session=session,
        audit=audit,
    )

    assert response.model_version_id == 8
    assert len(response.prediction_points) == 1
    assert response.summary_metrics["count"] == 1.0
    assert any(item.__class__.__name__ == "AuditLog" for item in session.added)


@pytest.mark.anyio
async def test_prediction_service_maps_short_input_error(monkeypatch: pytest.MonkeyPatch) -> None:
    service = PredictionService()
    session = FakeSession({(ModelVersion, 8): _ready_model_version(8)})
    fake_adapter = SimpleNamespace(
        predict=lambda **kwargs: (_ for _ in ()).throw(ValueError("input_data requires at least 96 points"))
    )
    monkeypatch.setattr("app.services.prediction_service._get_tslib_adapter", lambda: fake_adapter)

    with pytest.raises(BusinessException) as exc:
        await service.realtime_predict(
            model_version_id=8,
            series=[{"timestamp": "2026-03-10T00:00:00Z", "values": {"load": 10.0}}],
            predict_config={},
            session=session,
        )

    assert exc.value.code == 50003


@pytest.mark.anyio
async def test_prediction_service_create_job_success(monkeypatch: pytest.MonkeyPatch) -> None:
    service = PredictionService()
    session = FakeSession(
        {
            (ModelVersion, 8): _ready_model_version(8),
            (DatasetVersion, 12): _ready_dataset_version(12),
        }
    )
    fake_async_result = SimpleNamespace(id="celery-predict-1")
    monkeypatch.setattr(
        "app.tasks.batch_predict",
        SimpleNamespace(apply_async=lambda **kwargs: fake_async_result),
    )

    payload = SimpleNamespace(
        model_version_id=8,
        dataset_version_id=12,
        input_file_uri=None,
        predict_config={"horizon": 24},
        output_format="csv",
        model_dump=lambda: {
            "model_version_id": 8,
            "dataset_version_id": 12,
            "predict_config": {"horizon": 24},
            "output_format": "csv",
        },
    )

    response = await service.create_prediction_job(payload, session=session)

    assert response.status == "queued"
    prediction_job = next(item for item in session.added if isinstance(item, PredictionJob))
    task_run = next(item for item in session.added if isinstance(item, TaskRun))
    assert prediction_job.status == "queued"
    assert task_run.celery_task_id == "celery-predict-1"


@pytest.mark.anyio
async def test_task_service_cancel_task_revokes_celery(monkeypatch: pytest.MonkeyPatch) -> None:
    service = TaskService()
    task = TaskRun(
        id=7,
        task_type="training",
        business_type="training_job",
        business_id=99,
        queue_name="training",
        status="running",
        progress=50.0,
        retry_count=0,
        celery_task_id="celery-1",
        created_at=datetime.now(UTC),
    )
    session = FakeSession({(TaskRun, 7): task})
    revoke_calls: list[tuple[str, bool]] = []

    async def fake_update_business_status(session_obj, *, task, status):
        return None

    monkeypatch.setattr(service, "_update_business_status", fake_update_business_status)
    monkeypatch.setattr(
        "app.celery_app.celery_app.control.revoke",
        lambda task_id, terminate=False: revoke_calls.append((task_id, terminate)),
    )

    response = await service.cancel_task(
        7,
        session=session,
        audit=TaskAuditContext("req-3", 2, "127.0.0.1", "pytest"),
    )

    assert response.status == "cancel_requested"
    assert revoke_calls == [("celery-1", True)]
    assert any(item.__class__.__name__ == "TaskLog" for item in session.added)


@pytest.mark.anyio
async def test_task_service_cancel_task_is_idempotent_for_cancel_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TaskService()
    task = TaskRun(
        id=8,
        task_type="training",
        business_type="training_job",
        business_id=88,
        queue_name="training",
        status="cancel_requested",
        progress=60.0,
        retry_count=0,
        celery_task_id="celery-2",
        created_at=datetime.now(UTC),
    )
    session = FakeSession({(TaskRun, 8): task})
    revoke_calls: list[tuple[str, bool]] = []
    update_called = False

    async def fake_update_business_status(session_obj, *, task, status):
        nonlocal update_called
        update_called = True
        return None

    monkeypatch.setattr(service, "_update_business_status", fake_update_business_status)
    monkeypatch.setattr(
        "app.celery_app.celery_app.control.revoke",
        lambda task_id, terminate=False: revoke_calls.append((task_id, terminate)),
    )

    response = await service.cancel_task(
        8,
        session=session,
        audit=TaskAuditContext("req-4", 3, "127.0.0.1", "pytest"),
    )

    assert response.status == "cancel_requested"
    assert response.message == "task already in cancel flow"
    assert not update_called
    assert revoke_calls == []
    assert not any(item.__class__.__name__ == "TaskLog" for item in session.added)
    assert any(item.__class__.__name__ == "AuditLog" for item in session.added)
    assert session.commit.await_count == 1


@pytest.mark.anyio
async def test_prediction_service_list_prediction_jobs_rejects_invalid_status_before_db_access() -> None:
    service = PredictionService()
    session = GuardedSession()

    with pytest.raises(BusinessException) as exc_info:
        await service.list_prediction_jobs(page=1, page_size=20, status="bad_status", session=session)

    assert exc_info.value.code == ERROR_CODES["VALIDATION_ERROR"].code


@pytest.mark.anyio
async def test_training_service_list_training_jobs_rejects_invalid_status_before_db_access() -> None:
    service = TrainingService()
    session = GuardedSession()

    with pytest.raises(BusinessException) as exc_info:
        await service.list_training_jobs(page=1, page_size=20, status="bad_status", session=session)

    assert exc_info.value.code == ERROR_CODES["VALIDATION_ERROR"].code


@pytest.mark.anyio
async def test_training_service_list_model_versions_rejects_invalid_status_before_db_access() -> None:
    service = TrainingService()
    session = GuardedSession()

    with pytest.raises(BusinessException) as exc_info:
        await service.list_model_versions(
            page=1,
            page_size=20,
            model_type=None,
            status="bad_status",
            session=session,
        )

    assert exc_info.value.code == ERROR_CODES["VALIDATION_ERROR"].code


@pytest.mark.anyio
async def test_task_service_list_tasks_rejects_invalid_task_type_before_db_access() -> None:
    service = TaskService()
    session = GuardedSession()

    with pytest.raises(BusinessException) as exc_info:
        await service.list_tasks(page=1, page_size=20, task_type="bad_type", status=None, session=session)

    assert exc_info.value.code == ERROR_CODES["VALIDATION_ERROR"].code


@pytest.mark.anyio
async def test_task_service_list_tasks_rejects_invalid_status_before_db_access() -> None:
    service = TaskService()
    session = GuardedSession()

    with pytest.raises(BusinessException) as exc_info:
        await service.list_tasks(page=1, page_size=20, task_type=None, status="bad_status", session=session)

    assert exc_info.value.code == ERROR_CODES["VALIDATION_ERROR"].code


@pytest.mark.anyio
async def test_task_service_cancel_task_updates_preprocess_job_status() -> None:
    service = TaskService()
    now = datetime.now(UTC)
    task = TaskRun(
        id=1,
        task_type="preprocess",
        business_type="preprocess_job",
        business_id=2,
        queue_name="preprocessing",
        status="created",
        progress=0.0,
        retry_count=0,
        created_at=now,
    )
    preprocess_job = PreprocessJob(
        id=2,
        dataset_version_id=10,
        task_run_id=1,
        config_snapshot={"missing_value_strategy": "mean"},
        status="created",
        created_at=now,
    )
    session = FakeSession({(TaskRun, 1): task, (PreprocessJob, 2): preprocess_job})

    response = await service.cancel_task(1, session=session)

    assert response.status == "cancelled"
    assert preprocess_job.status == "cancelled"
    assert preprocess_job.finished_at is not None
    assert any(item.__class__.__name__ == "TaskLog" for item in session.added)


@pytest.mark.anyio
async def test_task_service_cancel_task_updates_preprocess_job_with_legacy_business_id() -> None:
    service = TaskService()
    now = datetime.now(UTC)
    task = TaskRun(
        id=1,
        task_type="preprocess",
        business_type="dataset_version",
        business_id=10,
        queue_name="preprocessing",
        status="created",
        progress=0.0,
        retry_count=0,
        created_at=now,
    )
    preprocess_job = PreprocessJob(
        id=2,
        dataset_version_id=10,
        task_run_id=1,
        config_snapshot={"missing_value_strategy": "mean"},
        status="created",
        created_at=now,
    )
    session = FakeSession({(TaskRun, 1): task})
    session._execute_queue = [FakeScalarResult(preprocess_job)]

    response = await service.cancel_task(1, session=session)

    assert response.status == "cancelled"
    assert preprocess_job.status == "cancelled"
    assert preprocess_job.finished_at is not None


@pytest.mark.anyio
async def test_task_service_retry_variants(monkeypatch: pytest.MonkeyPatch) -> None:
    service = TaskService()
    now = datetime.now(UTC)

    old_pre = TaskRun(
        id=1,
        task_type="preprocess",
        business_type="dataset_version",
        business_id=101,
        queue_name="preprocessing",
        status="failed",
        progress=0.0,
        retry_count=1,
        requested_by=7,
        created_at=now,
    )
    old_train = TaskRun(
        id=2,
        task_type="training",
        business_type="training_job",
        business_id=102,
        queue_name="training",
        status="cancelled",
        progress=0.0,
        retry_count=0,
        requested_by=7,
        created_at=now,
    )
    old_pred = TaskRun(
        id=3,
        task_type="prediction",
        business_type="prediction_job",
        business_id=103,
        queue_name="prediction",
        status="failed",
        progress=0.0,
        retry_count=2,
        requested_by=7,
        created_at=now,
    )
    pre_job = PreprocessJob(
        id=101,
        dataset_version_id=12,
        task_run_id=1,
        config_snapshot={"missing_strategy": "mean"},
        status="failed",
        created_at=now,
    )
    train_job = TrainingJob(
        id=102,
        dataset_version_id=12,
        task_run_id=2,
        model_type="informer",
        train_config={"epochs": 5},
        runtime_config={"device": "cpu"},
        status="cancelled",
        created_at=now,
    )
    pred_job = PredictionJob(
        id=103,
        model_version_id=8,
        dataset_version_id=12,
        task_run_id=3,
        input_file_uri="/tmp/in.csv",
        predict_config={"horizon": 24},
        status="failed",
        created_at=now,
    )

    session = FakeSession(
        {
            (TaskRun, 1): old_pre,
            (TaskRun, 2): old_train,
            (TaskRun, 3): old_pred,
        }
    )
    session._execute_queue = [
        FakeScalarResult(pre_job),
        FakeScalarResult(train_job),
        FakeScalarResult(pred_job),
    ]

    monkeypatch.setattr(
        "app.tasks.preprocess_dataset",
        SimpleNamespace(apply_async=lambda **kwargs: SimpleNamespace(id="celery-pre")),
    )
    monkeypatch.setattr(
        "app.tasks.train_model",
        SimpleNamespace(apply_async=lambda **kwargs: SimpleNamespace(id="celery-train")),
    )
    monkeypatch.setattr(
        "app.tasks.batch_predict",
        SimpleNamespace(apply_async=lambda **kwargs: SimpleNamespace(id="celery-pred")),
    )

    retry_pre = await service.retry_task(1, session=session)
    retry_train = await service.retry_task(2, session=session)
    retry_pred = await service.retry_task(3, session=session)

    assert retry_pre.status == "queued"
    assert retry_train.status == "queued"
    assert retry_pred.status == "queued"
    created_task_runs = [item for item in session.added if isinstance(item, TaskRun)]
    assert len(created_task_runs) == 3
    created_pre_task = next(item for item in created_task_runs if item.task_type == "preprocess")
    created_train_task = next(item for item in created_task_runs if item.task_type == "training")
    created_pred_task = next(item for item in created_task_runs if item.task_type == "prediction")
    assert created_pre_task.business_type == "preprocess_job"
    assert created_train_task.business_type == "training_job"
    assert created_pred_task.business_type == "prediction_job"
    assert created_pre_task.business_type != old_pre.business_type

    created_pre_job = next(item for item in session.added if isinstance(item, PreprocessJob) and item.task_run_id != 1)
    created_train_job = next(item for item in session.added if isinstance(item, TrainingJob) and item.task_run_id != 2)
    created_pred_job = next(item for item in session.added if isinstance(item, PredictionJob) and item.task_run_id != 3)
    assert created_pre_task.business_id == created_pre_job.id
    assert created_train_task.business_id == created_train_job.id
    assert created_pred_task.business_id == created_pred_job.id
