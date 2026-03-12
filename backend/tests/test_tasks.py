from __future__ import annotations

import httpx
import pytest
from unittest.mock import AsyncMock

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.models.task_run import TaskRun
from app.schemas.auth import UserClaims


@pytest.mark.anyio
async def test_cancel_task_is_idempotent_for_cancel_requested_with_real_service(client: httpx.AsyncClient) -> None:
    class _SessionForIdempotentCancel:
        def __init__(self) -> None:
            self.task = TaskRun(
                id=501,
                task_type="training",
                business_type="training_job",
                business_id=301,
                status="cancel_requested",
                progress=1.0,
            )
            self.added: list[object] = []
            self.commit = AsyncMock()

        async def get(self, model, key):
            if model is TaskRun and key == 501:
                return self.task
            return None

        def add(self, obj) -> None:
            self.added.append(obj)

    fake_session = _SessionForIdempotentCancel()

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield fake_session

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        cancel = await client.post("/api/v1/tasks/501/cancel", headers={"Authorization": "Bearer t"})
        assert cancel.status_code == 200
        payload = cancel.json()
        assert payload["code"] == 0
        assert payload["data"]["task_id"] == 501
        assert payload["data"]["status"] == "cancel_requested"
        assert payload["data"]["message"] == "task already in cancel flow"
        assert payload["message"] == "success"
        assert payload["request_id"]
        assert fake_session.commit.await_count == 1
        assert any(item.__class__.__name__ == "AuditLog" for item in fake_session.added)
    finally:
        app.dependency_overrides.clear()
