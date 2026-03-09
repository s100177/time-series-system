import asyncio

import httpx
import pytest

from app.main import app
from app.services.store import InMemoryStore


@pytest.fixture(autouse=True)
def reset_store() -> None:
    asyncio.run(InMemoryStore.reset())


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
