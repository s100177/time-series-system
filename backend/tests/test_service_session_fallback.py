from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.error_handlers import BusinessException
from app.models.model_version import ModelVersion
from app.models.task_run import TaskRun
from app.models.training_job import TrainingJob
from app.services.task_service import TaskService
from app.services.training_service import TrainingService


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one(self):
        return self._value

    def scalar_one_or_none(self):
        return self._value

    def scalars(self):
        return SimpleNamespace(all=lambda: list(self._value))


class _FakeSession:
    def __init__(
        self,
        *,
        execute_results: list[_ScalarResult] | None = None,
        get_mapping: dict[tuple[type, int], object] | None = None,
    ) -> None:
        self.execute_results = list(execute_results or [])
        self.get_mapping = get_mapping or {}

    async def execute(self, _stmt):
        if not self.execute_results:
            raise AssertionError("unexpected execute call")
        return self.execute_results.pop(0)

    async def get(self, model, key: int):
        return self.get_mapping.get((model, key))


@dataclass
class _SessionContext:
    session: _FakeSession

    async def __aenter__(self) -> _FakeSession:
        return self.session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


def _task(task_id: int, *, status: str = "queued") -> TaskRun:
    return TaskRun(
        id=task_id,
        task_type="training",
        business_type="training_job",
        business_id=101,
        queue_name="training",
        status=status,
        progress=10.0,
        retry_count=0,
        created_at=datetime.now(UTC),
    )


@pytest.mark.anyio
async def test_task_service_list_tasks_without_session_uses_session_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TaskService()
    session = _FakeSession(execute_results=[_ScalarResult(1), _ScalarResult([_task(7)])])
    monkeypatch.setattr("app.services.task_service.AsyncSessionLocal", lambda: _SessionContext(session))

    result = await service.list_tasks(page=1, page_size=20, task_type="training", status="queued")

    assert result.total == 1
    assert len(result.items) == 1
    assert result.items[0].task_id == 7
    assert result.items[0].status == "queued"


@pytest.mark.anyio
async def test_task_service_get_task_without_session_raises_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TaskService()
    session = _FakeSession()
    monkeypatch.setattr("app.services.task_service.AsyncSessionLocal", lambda: _SessionContext(session))

    with pytest.raises(BusinessException) as exc:
        await service.get_task(404)

    assert exc.value.code == 10004
    assert "task 404 does not exist" in exc.value.message


@pytest.mark.anyio
async def test_task_service_get_task_logs_without_session_returns_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TaskService()
    session = _FakeSession(
        execute_results=[_ScalarResult(0), _ScalarResult([])],
        get_mapping={(TaskRun, 11): _task(11)},
    )
    monkeypatch.setattr("app.services.task_service.AsyncSessionLocal", lambda: _SessionContext(session))

    result = await service.get_task_logs(11, page=1, page_size=50)

    assert result.total == 0
    assert result.items == []


@pytest.mark.anyio
async def test_task_service_retry_without_session_raises_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TaskService()
    session = _FakeSession()
    monkeypatch.setattr("app.services.task_service.AsyncSessionLocal", lambda: _SessionContext(session))

    with pytest.raises(BusinessException) as exc:
        await service.retry_task(77)

    assert exc.value.code == 10004
    assert "task 77 does not exist" in exc.value.message


@pytest.mark.anyio
async def test_training_service_get_training_job_without_session_raises_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrainingService()
    session = _FakeSession(execute_results=[_ScalarResult(None)])
    monkeypatch.setattr("app.services.training_service.AsyncSessionLocal", lambda: _SessionContext(session))

    with pytest.raises(BusinessException) as exc:
        await service.get_training_job(55)

    assert exc.value.code == 10004
    assert "training job 55 does not exist" in exc.value.message


@pytest.mark.anyio
async def test_training_service_list_model_versions_without_session_uses_session_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    service = TrainingService()
    version = ModelVersion(
        id=19,
        training_job_id=8,
        model_name="demo",
        model_type="informer",
        version_no="1",
        status="ready",
        model_file_uri="/tmp/model.pt",
        config_snapshot_uri="/tmp/config.json",
        framework="pytorch",
        framework_version="2.x",
        created_at=now,
        updated_at=now,
    )
    session = _FakeSession(execute_results=[_ScalarResult(1), _ScalarResult([version])])
    monkeypatch.setattr("app.services.training_service.AsyncSessionLocal", lambda: _SessionContext(session))

    result = await service.list_model_versions(page=1, page_size=20, model_type="informer", status="ready")

    assert result.total == 1
    assert len(result.items) == 1
    assert result.items[0].id == 19
    assert result.items[0].model_type == "informer"


@pytest.mark.anyio
async def test_training_service_get_model_version_without_session_raises_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrainingService()
    session = _FakeSession()
    monkeypatch.setattr("app.services.training_service.AsyncSessionLocal", lambda: _SessionContext(session))

    with pytest.raises(BusinessException) as exc:
        await service.get_model_version(123)

    assert exc.value.code == 10004
    assert "model version 123 does not exist" in exc.value.message


@pytest.mark.anyio
async def test_training_service_list_training_jobs_without_session_uses_session_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = TrainingService()
    now = datetime.now(UTC)
    task_run = TaskRun(
        id=31,
        task_type="training",
        business_type="training_job",
        business_id=21,
        queue_name="training",
        status="queued",
        progress=30.0,
        retry_count=1,
        created_at=now,
    )
    job = TrainingJob(
        id=21,
        dataset_version_id=12,
        task_run_id=31,
        model_type="informer",
        train_config={"epochs": 10},
        runtime_config={"device": "cpu"},
        status="queued",
        created_at=now,
    )
    job.task_run = task_run

    session = _FakeSession(execute_results=[_ScalarResult(1), _ScalarResult([job])])
    monkeypatch.setattr("app.services.training_service.AsyncSessionLocal", lambda: _SessionContext(session))

    result = await service.list_training_jobs(page=1, page_size=20, status="queued")

    assert result.total == 1
    assert result.items[0].id == 21
    assert result.items[0].status == "queued"
