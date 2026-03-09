import httpx
import pytest


@pytest.mark.anyio
async def test_healthz_returns_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/healthz")

    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == 0
    assert payload["message"] == "success"
    assert payload["data"]["status"] == "ok"
    assert "request_id" in payload
    assert response.headers["X-Request-Id"] == payload["request_id"]


@pytest.mark.anyio
async def test_readyz_returns_ready(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/readyz")

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["status"] == "ready"
