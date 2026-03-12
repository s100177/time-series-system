from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.models.dataset import Dataset
from app.models.dataset_version import DatasetVersion
from app.models.model_version import ModelVersion
from app.models.prediction_job import PredictionJob
from app.models.task_log import TaskLog
from app.models.task_run import TaskRun
from app.models.training_job import TrainingJob
from app.schemas.auth import UserClaims


class ScalarResult:
    def __init__(
        self,
        *,
        scalar: int | None = None,
        one_or_none: object | None = None,
        items: list[object] | None = None,
    ) -> None:
        self._scalar = scalar
        self._one_or_none = one_or_none
        self._items = items or []

    def scalar_one(self):
        if self._scalar is None:
            raise AssertionError("scalar_one called without scalar value")
        return self._scalar

    def scalar_one_or_none(self):
        return self._one_or_none

    def scalars(self):
        return SimpleNamespace(all=lambda: self._items)


class ScriptedSession:
    def __init__(
        self,
        *,
        execute_results: list[ScalarResult] | None = None,
        get_map: dict[tuple[type, int], object] | None = None,
    ) -> None:
        self._execute_results = list(execute_results or [])
        self._get_map = get_map or {}

    async def execute(self, stmt):
        if not self._execute_results:
            raise AssertionError("unexpected execute call")
        return self._execute_results.pop(0)

    async def get(self, model, key):
        return self._get_map.get((model, key))


def _claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


def _request_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-token"}


@pytest.mark.anyio
async def test_list_datasets_success_with_real_service(client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    dataset = Dataset(
        id=1,
        name="load-dataset",
        description="demo",
        owner_id=101,
        status="active",
        current_version_id=2,
        created_at=now,
        updated_at=now,
    )

    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ScriptedSession(
            execute_results=[
                ScalarResult(scalar=1),
                ScalarResult(items=[dataset]),
            ]
        )

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/datasets?page=1&page_size=20", headers=_request_headers())

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["total"] == 1
        assert payload["items"][0]["name"] == "load-dataset"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_get_dataset_success_with_real_service(client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    version = DatasetVersion(
        id=2,
        dataset_id=1,
        version_no=1,
        source_type="upload",
        raw_file_uri="/tmp/raw.csv",
        processed_file_uri=None,
        time_column="ts",
        target_columns=["load"],
        feature_columns=[],
        frequency="1h",
        row_count=10,
        status="ready",
        schema_snapshot={},
        preprocess_snapshot={},
        created_by=101,
        created_at=now,
        updated_at=now,
    )
    dataset = Dataset(
        id=1,
        name="load-dataset",
        description="demo",
        owner_id=101,
        status="active",
        current_version_id=2,
        created_at=now,
        updated_at=now,
    )
    dataset.versions = [version]

    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ScriptedSession(execute_results=[ScalarResult(one_or_none=dataset)])

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/datasets/1", headers=_request_headers())

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["id"] == 1
        assert payload["versions"][0]["id"] == 2
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_training_jobs_success_with_real_service(client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    job = TrainingJob(
        id=9,
        dataset_version_id=2,
        task_run_id=101,
        model_type="informer",
        train_config={"epochs": 20},
        runtime_config={"device": "cpu"},
        status="queued",
        best_model_version_id=None,
        created_at=now,
        started_at=None,
        finished_at=None,
    )

    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ScriptedSession(execute_results=[ScalarResult(scalar=1), ScalarResult(items=[job])])

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/training-jobs?page=1&page_size=20", headers=_request_headers())

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["total"] == 1
        assert payload["items"][0]["id"] == 9
        assert payload["items"][0]["task_id"] == 101
        assert payload["items"][0]["task_run_id"] == 101
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_prediction_jobs_success_with_real_service(client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    job = PredictionJob(
        id=7,
        model_version_id=8,
        dataset_version_id=2,
        task_run_id=103,
        input_file_uri=None,
        predict_config={"horizon": 12},
        result_summary={},
        result_file_uri=None,
        status="queued",
        created_at=now,
        started_at=None,
        finished_at=None,
    )

    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ScriptedSession(execute_results=[ScalarResult(scalar=1), ScalarResult(items=[job])])

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/prediction-jobs?page=1&page_size=20", headers=_request_headers())

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["total"] == 1
        assert payload["items"][0]["id"] == 7
        assert payload["items"][0]["task_id"] == 103
        assert payload["items"][0]["task_run_id"] == 103
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_tasks_and_get_logs_success_with_real_service(client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    task = TaskRun(
        id=201,
        task_type="training",
        business_type="training_job",
        business_id=9,
        queue_name="training",
        celery_task_id=None,
        status="running",
        progress=0.45,
        input_snapshot={},
        result_snapshot={},
        retry_count=0,
        worker_name=None,
        error_code=None,
        error_message=None,
        requested_by=101,
        created_at=now,
        started_at=now,
        finished_at=None,
    )
    log = TaskLog(
        id=1,
        task_run_id=201,
        level="info",
        message="job started",
        details={"step": "load"},
        created_at=now,
    )

    async def override_user() -> UserClaims:
        return _claims()

    # First request: list_tasks (count + rows). Second request: task logs (count + rows).
    scripted = ScriptedSession(
        execute_results=[
            ScalarResult(scalar=1),
            ScalarResult(items=[task]),
            ScalarResult(scalar=1),
            ScalarResult(items=[log]),
        ],
        get_map={(TaskRun, 201): task},
    )

    async def override_session():
        yield scripted

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        listed = await client.get("/api/v1/tasks?page=1&page_size=20", headers=_request_headers())
        assert listed.status_code == 200
        listed_payload = listed.json()["data"]
        assert listed_payload["total"] == 1
        assert listed_payload["items"][0]["task_id"] == 201

        logs = await client.get("/api/v1/tasks/201/logs?page=1&page_size=50", headers=_request_headers())
        assert logs.status_code == 200
        logs_payload = logs.json()["data"]
        assert logs_payload["total"] == 1
        assert logs_payload["items"][0]["message"] == "job started"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_get_model_version_success_with_real_service(client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    version = ModelVersion(
        id=11,
        training_job_id=9,
        model_name="load-forecast",
        model_type="informer",
        version_no="v1",
        status="ready",
        model_file_uri="/tmp/model.pt",
        config_snapshot_uri="/tmp/config.json",
        framework="pytorch",
        framework_version="2.2",
        train_metrics_snapshot={"mae": 0.1},
        created_at=now,
        updated_at=now,
    )

    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ScriptedSession(get_map={(ModelVersion, 11): version})

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/model-versions/11", headers=_request_headers())

        assert response.status_code == 200
        payload = response.json()["data"]
        assert payload["id"] == 11
        assert payload["status"] == "ready"
    finally:
        app.dependency_overrides.clear()
