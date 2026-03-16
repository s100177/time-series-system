from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_db_session
from app.main import app
from app.routers.pipelines import get_pipeline_service
from app.schemas.auth import UserClaims


class _SessionStub:
    def __init__(self) -> None:
        self.commit_calls = 0

    async def commit(self) -> None:
        self.commit_calls += 1


class _PipelineServiceSpy:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def create_pipeline(
        self,
        session,
        *,
        name: str,
        config,
        description: str | None = None,
        owner_id: int | None = None,
        audit=None,
    ):
        self.calls.append(
            {
                "session": session,
                "name": name,
                "description": description,
                "owner_id": owner_id,
                "audit": audit,
            }
        )
        now = datetime.now(UTC)
        return SimpleNamespace(
            id=501,
            name=name,
            description=description,
            owner_id=owner_id,
            missing_value_strategy=config.missing_value_strategy,
            scaling_strategy=config.scaling_strategy,
            outlier_strategy=config.outlier_strategy,
            outlier_threshold=config.outlier_threshold,
            drop_outliers=config.drop_outliers,
            fill_value=config.fill_value,
            window_size=config.window_size,
            horizon=config.horizon,
            feature_columns=config.feature_columns,
            usage_count=0,
            last_used_at=None,
            is_active=True,
            created_at=now,
            updated_at=now,
        )


@pytest.mark.anyio
async def test_preprocess_pipeline_routes_require_auth(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/preprocess-pipelines")
    assert response.status_code == 401
    payload = response.json()
    assert payload["code"] == 20001
    assert payload["message"] == "missing bearer token"


@pytest.mark.anyio
async def test_create_preprocess_pipeline_passes_claim_user_id_and_request_id_to_audit(
    client: httpx.AsyncClient,
) -> None:
    session = _SessionStub()
    service = _PipelineServiceSpy()

    async def override_user() -> UserClaims:
        return UserClaims(sub="pipeline-user", uid=321, email="pipeline@example.com", role="admin")

    async def override_db():
        yield session

    def override_service() -> _PipelineServiceSpy:
        return service

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_pipeline_service] = override_service
    try:
        response = await client.post(
            "/api/v1/preprocess-pipelines",
            headers={
                "Authorization": "Bearer test-token",
                "X-Request-Id": "req-pipeline-123",
            },
            json={
                "name": "pipeline-audit-test",
                "description": "verify audit mapping",
                "missing_value_strategy": "mean",
                "scaling_strategy": "standard",
                "outlier_strategy": "none",
                "outlier_threshold": 3.0,
                "drop_outliers": False,
                "fill_value": None,
                "window_size": 96,
                "horizon": 24,
                "feature_columns": ["load"],
            },
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["request_id"] == "req-pipeline-123"
        assert payload["data"]["owner_id"] == 321
        assert session.commit_calls == 1
        assert len(service.calls) == 1
        call = service.calls[0]
        assert call["owner_id"] == 321
        audit = call["audit"]
        assert getattr(audit, "request_id") == "req-pipeline-123"
        assert getattr(audit, "user_id") == 321
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
