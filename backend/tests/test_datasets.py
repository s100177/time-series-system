from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.routers import datasets as datasets_router
from app.schemas.auth import UserClaims
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import DatasetListItem, DatasetPreviewResponse


@pytest.mark.anyio
async def test_upload_list_preview_dataset(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield object()

    async def fake_create_dataset_with_file(session, *, file, metadata, audit):
        assert metadata.name == "load-dataset"
        assert metadata.target_columns == ["load", "temp"]
        assert audit.user_id == 101
        return SimpleNamespace(id=11, dataset_id=5, status="uploaded")

    async def fake_trigger_preprocess(session, *, version_id, config, audit):
        assert version_id == 11
        assert audit.request_id
        return SimpleNamespace(task_id=88, status="queued")

    async def fake_list_datasets(session, *, page, page_size, keyword=None, status=None):
        return PaginatedResponse[DatasetListItem](
            items=[
                DatasetListItem(
                    id=5,
                    name="load-dataset",
                    description="demo",
                    status="active",
                    owner_id=101,
                    current_version_id=11,
                    created_at=now,
                    updated_at=now,
                )
            ],
            page=page,
            page_size=page_size,
            total=1,
        )

    async def fake_get_preview(session, dataset_id: int, *, rows: int = 100):
        assert dataset_id == 5
        assert rows == 2
        return DatasetPreviewResponse(
            dataset_id=5,
            dataset_version_id=11,
            columns=["ts", "load"],
            rows=[{"ts": "2026-03-10T00:00:00Z", "load": 231.5}],
            preview_count=1,
            row_count=42,
        )

    monkeypatch.setattr(datasets_router.service, "create_dataset_with_file", fake_create_dataset_with_file)
    monkeypatch.setattr(datasets_router.service, "trigger_preprocess", fake_trigger_preprocess)
    monkeypatch.setattr(datasets_router.service, "list_datasets", fake_list_datasets)
    monkeypatch.setattr(datasets_router.service, "get_preview", fake_get_preview)

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        upload = await client.post(
            "/api/v1/datasets/upload",
            headers={"Authorization": "Bearer test-token"},
            files={"file": ("demo.csv", b"ts,load\n2026-03-10T00:00:00Z,231.5\n", "text/csv")},
            data={
                "name": "load-dataset",
                "description": "demo",
                "time_column": "ts",
                "target_columns": "[\"load\", \"temp\"]",
                "frequency": "1h",
            },
        )
        assert upload.status_code == 201
        upload_payload = upload.json()
        assert upload_payload["code"] == 0
        assert upload_payload["data"]["dataset_id"] == 5
        assert upload_payload["data"]["dataset_version_id"] == 11

        listed = await client.get(
            "/api/v1/datasets?page=1&page_size=20",
            headers={"Authorization": "Bearer test-token"},
        )
        assert listed.status_code == 200
        listed_payload = listed.json()["data"]
        assert listed_payload["items"][0]["name"] == "load-dataset"
        assert listed_payload["total"] == 1

        preview = await client.get(
            "/api/v1/datasets/5/preview?rows=2",
            headers={"Authorization": "Bearer test-token"},
        )
        assert preview.status_code == 200
        preview_payload = preview.json()["data"]
        assert preview_payload["dataset_id"] == 5
        assert preview_payload["columns"] == ["ts", "load"]
        assert preview_payload["preview_count"] == 1
    finally:
        app.dependency_overrides.clear()
