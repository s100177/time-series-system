import httpx
import pytest

from app.routers import health as health_router


@pytest.mark.anyio
async def test_healthz_returns_envelope(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_db_check(session) -> dict[str, object]:
        return {"ok": True, "latency_ms": 1.2}

    async def fake_redis_check() -> dict[str, object]:
        return {"ok": True, "latency_ms": 0.8}

    monkeypatch.setattr(health_router, "_db_check", fake_db_check)
    monkeypatch.setattr(health_router, "_redis_check", fake_redis_check)

    response = await client.get("/api/v1/healthz")

    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == 0
    assert payload["message"] == "success"
    assert payload["data"]["status"] == "ok"
    assert "request_id" in payload
    assert response.headers["X-Request-Id"] == payload["request_id"]


@pytest.mark.anyio
async def test_readyz_returns_ready(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_db_check(session) -> dict[str, object]:
        return {"ok": True, "latency_ms": 1.0}

    async def fake_redis_check() -> dict[str, object]:
        return {"ok": True, "latency_ms": 1.0}

    monkeypatch.setattr(health_router, "_db_check", fake_db_check)
    monkeypatch.setattr(health_router, "_redis_check", fake_redis_check)

    response = await client.get("/api/v1/readyz")

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["status"] == "ready"
