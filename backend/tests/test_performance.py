from __future__ import annotations

import asyncio
import statistics
import time

import httpx
import pytest

from app.routers import health as health_router


@pytest.mark.anyio
@pytest.mark.performance
async def test_health_endpoint_handles_concurrent_requests_under_budget(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    samples: list[float] = []

    async def fake_db_check(session) -> dict[str, object]:
        return {"ok": True, "latency_ms": 0.5}

    async def fake_redis_check() -> dict[str, object]:
        return {"ok": True, "latency_ms": 0.4}

    monkeypatch.setattr(health_router, "_db_check", fake_db_check)
    monkeypatch.setattr(health_router, "_redis_check", fake_redis_check)

    async def hit_healthz() -> None:
        started = time.perf_counter()
        response = await client.get("/api/v1/healthz")
        samples.append(time.perf_counter() - started)
        assert response.status_code == 200

    await asyncio.gather(*(hit_healthz() for _ in range(40)))

    assert statistics.mean(samples) < 0.2
    assert max(samples) < 0.5
