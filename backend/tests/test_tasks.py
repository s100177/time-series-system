from __future__ import annotations

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.models.task_run import TaskRun
from app.schemas.auth import UserClaims


@pytest.mark.anyio
async def test_cancel_task_rejects_terminal_status_with_real_service(client: httpx.AsyncClient) -> None:
    class _SessionGetOnly:
        async def get(self, model, key):
            if model is TaskRun and key == 501:
                return TaskRun(
                    id=501,
                    task_type="training",
                    business_type="training_job",
                    business_id=301,
                    status="succeeded",
                    progress=1.0,
                )
            return None

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield _SessionGetOnly()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        cancel = await client.post("/api/v1/tasks/501/cancel", headers={"Authorization": "Bearer t"})
        assert cancel.status_code == 422
        payload = cancel.json()
        assert payload["code"] == 10001
        assert "cannot be cancelled" in payload["message"]
        assert payload["data"] is None
        assert payload["request_id"]
    finally:
        app.dependency_overrides.clear()
