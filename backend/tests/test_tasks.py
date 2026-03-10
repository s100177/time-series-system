from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.routers import tasks as tasks_router
from app.schemas.auth import UserClaims
from app.schemas.common import PaginatedResponse
from app.schemas.task import TaskActionResponse, TaskDetail, TaskListItem, TaskLogItem


@pytest.mark.anyio
async def test_task_center_crud_and_actions(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield object()

    async def fake_list_tasks(*, page, page_size, task_type, status, session=None):
        assert page == 1
        assert page_size == 20
        return PaginatedResponse[TaskListItem](
            items=[
                TaskListItem(
                    task_id=501,
                    task_type="training",
                    business_type="training_job",
                    business_id=301,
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

    async def fake_get_task(task_id: int, *, session=None):
        assert task_id == 501
        return TaskDetail(
            task_id=501,
            task_type="training",
            business_type="training_job",
            business_id=301,
            status="queued",
            progress=0.0,
            queue_name="training",
            retry_count=0,
            created_at=now,
            started_at=None,
            finished_at=None,
            celery_task_id="celery-123",
            worker_name="worker@node1",
            error_code=None,
            error_message=None,
            input_snapshot={"dataset_version_id": 12},
            result_snapshot=None,
        )

    async def fake_get_task_logs(task_id: int, *, page, page_size, session=None):
        assert task_id == 501
        return PaginatedResponse[TaskLogItem](
            items=[
                TaskLogItem(
                    id=1,
                    task_run_id=501,
                    level="info",
                    message="queued",
                    details={"queue": "training"},
                    created_at=now,
                )
            ],
            page=page,
            page_size=page_size,
            total=1,
        )

    async def fake_cancel_task(task_id: int, *, session=None, audit=None):
        assert task_id == 501
        assert audit and audit.user_id == 101
        return TaskActionResponse(task_id=501, status="cancel_requested", message="cancel submitted")

    async def fake_retry_task(task_id: int, *, session=None, audit=None):
        assert task_id == 501
        assert audit and audit.user_id == 101
        return TaskActionResponse(task_id=777, status="queued", message="retried from 501")

    monkeypatch.setattr(tasks_router.service, "list_tasks", fake_list_tasks)
    monkeypatch.setattr(tasks_router.service, "get_task", fake_get_task)
    monkeypatch.setattr(tasks_router.service, "get_task_logs", fake_get_task_logs)
    monkeypatch.setattr(tasks_router.service, "cancel_task", fake_cancel_task)
    monkeypatch.setattr(tasks_router.service, "retry_task", fake_retry_task)

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        listed = await client.get("/api/v1/tasks?page=1&page_size=20", headers={"Authorization": "Bearer t"})
        assert listed.status_code == 200
        listed_payload = listed.json()["data"]
        assert listed_payload["items"][0]["task_id"] == 501
        assert listed_payload["total"] == 1

        detail = await client.get("/api/v1/tasks/501", headers={"Authorization": "Bearer t"})
        assert detail.status_code == 200
        detail_payload = detail.json()["data"]
        assert detail_payload["task_id"] == 501
        assert detail_payload["queue_name"] == "training"

        logs = await client.get("/api/v1/tasks/501/logs?page=1&page_size=50", headers={"Authorization": "Bearer t"})
        assert logs.status_code == 200
        logs_payload = logs.json()["data"]
        assert logs_payload["items"][0]["message"] == "queued"

        cancel = await client.post("/api/v1/tasks/501/cancel", headers={"Authorization": "Bearer t"})
        assert cancel.status_code == 200
        assert cancel.json()["data"]["status"] == "cancel_requested"

        retry = await client.post("/api/v1/tasks/501/retry", headers={"Authorization": "Bearer t"})
        assert retry.status_code == 200
        assert retry.json()["data"]["task_id"] == 777
        assert retry.json()["data"]["status"] == "queued"
    finally:
        app.dependency_overrides.clear()
