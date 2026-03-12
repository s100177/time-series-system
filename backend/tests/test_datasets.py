from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.models.audit_log import AuditLog
from app.models.dataset import Dataset
from app.models.dataset_version import DatasetVersion
from app.models.preprocess_job import PreprocessJob
from app.models.task_run import TaskRun
from app.schemas.auth import UserClaims


class ScalarNoneResult:
    def scalar_one_or_none(self):
        return None


class ExecuteNoneSession:
    async def execute(self, stmt):
        return ScalarNoneResult()


class UploadScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class UploadRouteSession:
    def __init__(self) -> None:
        self.added: list[object] = []
        self._next_id = 1
        self.commit = AsyncMock()
        self.refresh = AsyncMock()

    def add(self, obj: object) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                setattr(obj, "id", self._next_id)
                self._next_id += 1

    async def execute(self, stmt):
        # Active preprocess check returns no active task.
        return UploadScalarResult(None)

    async def get(self, model, key: int):
        for obj in self.added:
            if isinstance(obj, model) and getattr(obj, "id", None) == key:
                return obj
        return None


def _admin_claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


@pytest.mark.anyio
async def test_upload_dataset_rejects_invalid_target_columns(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield ExecuteNoneSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/datasets/upload",
            headers={"Authorization": "Bearer test-token"},
            files={"file": ("demo.csv", b"ts,load\n2026-03-10T00:00:00Z,231.5\n", "text/csv")},
            data={
                "name": "load-dataset",
                "description": "demo",
                "time_column": "ts",
                "target_columns": "[invalid-json",
                "frequency": "1h",
            },
        )

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert payload["data"] is None
        assert "hint" in payload["details"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_get_dataset_missing_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield ExecuteNoneSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/datasets/5", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "dataset 5 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_preview_dataset_missing_returns_404(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    async def override_session():
        yield ExecuteNoneSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/datasets/5/preview?rows=2", headers={"Authorization": "Bearer test-token"})

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == 10004
        assert "dataset 5 does not exist" in payload["message"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_upload_dataset_triggers_preprocess_and_returns_task_id(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    session = UploadRouteSession()

    async def override_session():
        yield session

    monkeypatch.setattr("app.services.dataset_service.settings.raw_data_root", tmp_path)
    monkeypatch.setattr(
        "app.tasks.preprocess_dataset",
        SimpleNamespace(apply_async=lambda **kwargs: SimpleNamespace(id="celery-preprocess")),
    )

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        multipart = [
            ("file", ("demo.csv", b"ts,load,temp\n2026-03-10T00:00:00Z,231.5,17.2\n", "text/csv")),
            ("name", (None, "load-dataset")),
            ("description", (None, "demo")),
            ("time_column", (None, "ts")),
            ("target_columns", (None, "load")),
            ("target_columns", (None, "temp")),
            ("frequency", (None, "1h")),
        ]
        response = await client.post(
            "/api/v1/datasets/upload",
            headers={"Authorization": "Bearer test-token"},
            files=multipart,
        )

        assert response.status_code == 201
        payload = response.json()["data"]
        assert payload["status"] == "processing"
        created_dataset = next(item for item in session.added if isinstance(item, Dataset))
        created_version = next(item for item in session.added if isinstance(item, DatasetVersion))
        created_task = next(item for item in session.added if isinstance(item, TaskRun))
        created_preprocess_job = next(item for item in session.added if isinstance(item, PreprocessJob))
        assert payload["dataset_id"] == created_dataset.id
        assert payload["dataset_version_id"] == created_version.id
        assert payload["preprocess_task_id"] == created_task.id
        assert created_version.target_columns == ["load", "temp"]
        assert created_task.status == "queued"
        assert created_preprocess_job.status == "queued"
        assert {
            item.action for item in session.added if isinstance(item, AuditLog)
        } == {"upload_dataset", "create_preprocess_task"}
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_upload_dataset_target_columns_json_array_remains_compatible(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    async def override_user() -> UserClaims:
        return _admin_claims()

    session = UploadRouteSession()

    async def override_session():
        yield session

    monkeypatch.setattr("app.services.dataset_service.settings.raw_data_root", tmp_path)
    monkeypatch.setattr(
        "app.tasks.preprocess_dataset",
        SimpleNamespace(apply_async=lambda **kwargs: SimpleNamespace(id="celery-preprocess")),
    )

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/datasets/upload",
            headers={"Authorization": "Bearer test-token"},
            files={"file": ("demo.csv", b"ts,load,temp\n2026-03-10T00:00:00Z,231.5,17.2\n", "text/csv")},
            data={
                "name": "load-dataset",
                "description": "demo",
                "time_column": "ts",
                "target_columns": "[\"load\", \"temp\"]",
                "frequency": "1h",
            },
        )

        assert response.status_code == 201
        created_version = next(item for item in session.added if isinstance(item, DatasetVersion))
        assert created_version.target_columns == ["load", "temp"]
    finally:
        app.dependency_overrides.clear()
