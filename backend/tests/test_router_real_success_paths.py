from __future__ import annotations

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.main import app
from app.schemas.auth import UserClaims


class ExecuteShouldNotRunSession:
    async def execute(self, stmt):
        raise AssertionError(f"execute should not be called for invalid query params: {stmt}")

    async def get(self, model, key):
        raise AssertionError(f"get should not be called for invalid query params: model={model}, key={key}")


def _claims() -> UserClaims:
    return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")


def _headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-token"}


@pytest.mark.anyio
async def test_models_route_returns_supported_catalog(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await client.get("/api/v1/models", headers=auth_headers)

    assert response.status_code == 200
    payload = response.json()["data"]
    model_types = {item["model_type"] for item in payload}
    assert {"informer", "autoformer", "transformer"}.issubset(model_types)


@pytest.mark.anyio
async def test_list_training_jobs_rejects_invalid_status_before_db_access(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/training-jobs?status=bad_status", headers=_headers())
        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_datasets_rejects_invalid_status_before_db_access(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/datasets?status=bad_status", headers=_headers())
        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_prediction_jobs_rejects_invalid_status_before_db_access(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/prediction-jobs?status=bad_status", headers=_headers())
        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_model_versions_rejects_invalid_status_before_db_access(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/model-versions?status=bad_status", headers=_headers())
        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_tasks_rejects_invalid_task_type_before_db_access(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/tasks?task_type=bad_type", headers=_headers())
        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_tasks_rejects_invalid_status_before_db_access(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/tasks?status=bad_status", headers=_headers())
        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_get_task_logs_rejects_page_size_over_100_before_db_access(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return _claims()

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get("/api/v1/tasks/201/logs?page=1&page_size=101", headers=_headers())
        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
    finally:
        app.dependency_overrides.clear()
