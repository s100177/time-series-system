import asyncio

import httpx
import pytest

from app.celery_app import celery_app
from app.main import app
from app.services.store import InMemoryStore


@pytest.fixture(autouse=True)
def reset_store() -> None:
    asyncio.run(InMemoryStore.reset())


@pytest.fixture(autouse=True)
def eager_celery() -> None:
    previous_always_eager = celery_app.conf.task_always_eager
    previous_eager_propagates = celery_app.conf.task_eager_propagates
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    try:
        yield
    finally:
        celery_app.conf.task_always_eager = previous_always_eager
        celery_app.conf.task_eager_propagates = previous_eager_propagates


@pytest.fixture()
async def client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


@pytest.fixture()
async def auth_headers(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post("/api/v1/auth/token")
    token = response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}
