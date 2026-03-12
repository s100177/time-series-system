from __future__ import annotations

import httpx
import pytest


@pytest.mark.anyio
async def test_upload_dataset_rejects_malformed_target_columns_with_422(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/api/v1/datasets/upload",
        headers=auth_headers,
        files={"file": ("demo.csv", b"ts,load\n2026-03-10T00:00:00Z,231.5\n", "text/csv")},
        data={
            "name": "load-dataset",
            "description": "demo",
            "time_column": "ts",
            "target_columns": "[bad-json",
            "frequency": "1h",
        },
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == 10001
    assert payload["data"] is None
    assert "request_id" in payload and payload["request_id"]
    assert payload["details"]["hint"] == "check required fields and parameter formats"
