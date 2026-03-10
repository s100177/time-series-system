from __future__ import annotations

import asyncio
import statistics
import time

import httpx
import pytest


@pytest.mark.anyio
@pytest.mark.performance
async def test_health_endpoint_handles_concurrent_requests_under_budget(
    client: httpx.AsyncClient,
) -> None:
    samples: list[float] = []

    async def hit_healthz() -> None:
        started = time.perf_counter()
        response = await client.get("/api/v1/healthz")
        samples.append(time.perf_counter() - started)
        assert response.status_code == 200

    await asyncio.gather(*(hit_healthz() for _ in range(40)))

    assert statistics.mean(samples) < 0.2
    assert max(samples) < 0.5

