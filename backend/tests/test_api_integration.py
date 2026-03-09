import httpx
import pytest


@pytest.mark.anyio
async def test_auth_is_required(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/models")

    assert response.status_code == 401
    payload = response.json()
    assert payload["code"] == 401
    assert payload["message"] == "missing bearer token"
    assert payload["data"] is None
    assert "request_id" in payload


@pytest.mark.anyio
async def test_create_and_list_datasets(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    create_response = await client.post(
        "/api/v1/datasets",
        headers=auth_headers,
        json={
            "name": "power-load",
            "description": "Hourly load dataset",
            "time_column": "timestamp",
            "target_columns": ["load"],
            "frequency": "1h",
        },
    )

    assert create_response.status_code == 201
    created_payload = create_response.json()
    assert created_payload["data"]["id"] == 1
    assert created_payload["data"]["target_columns"] == ["load"]

    list_response = await client.get("/api/v1/datasets", headers=auth_headers)
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert list_payload["data"]["total"] == 1
    assert list_payload["data"]["items"][0]["name"] == "power-load"


@pytest.mark.anyio
async def test_create_and_list_models(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    create_response = await client.post(
        "/api/v1/models",
        headers=auth_headers,
        json={
            "model_name": "load-forecast-v1",
            "model_type": "informer",
            "version_no": "1.0.0",
            "train_config": {"epochs": 10},
        },
    )

    assert create_response.status_code == 201
    created_payload = create_response.json()
    assert created_payload["data"]["id"] == 1
    assert created_payload["data"]["status"] == "registered"

    list_response = await client.get("/api/v1/models", headers=auth_headers)
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert len(list_payload["data"]) == 1
    assert list_payload["data"][0]["model_name"] == "load-forecast-v1"


@pytest.mark.anyio
async def test_train_and_predict_return_task_ids(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    dataset_id = (
        await client.post(
        "/api/v1/datasets",
        headers=auth_headers,
        json={
            "name": "wind-power",
            "description": "Wind farm generation",
            "time_column": "timestamp",
            "target_columns": ["power"],
            "frequency": "15min",
        },
    )
    ).json()["data"]["id"]
    model_id = (
        await client.post(
        "/api/v1/models",
        headers=auth_headers,
        json={
            "model_name": "wind-forecast",
            "model_type": "autoformer",
            "version_no": "2026.03",
            "train_config": {"epochs": 5},
        },
    )
    ).json()["data"]["id"]

    train_response = await client.post(
        "/api/v1/train",
        headers=auth_headers,
        json={
            "model_id": model_id,
            "dataset_id": dataset_id,
            "train_config": {"epochs": 5},
        },
    )
    assert train_response.status_code == 202
    train_payload = train_response.json()
    assert train_payload["data"]["task_id"].startswith("train_")
    assert train_payload["data"]["status"] == "queued"

    predict_response = await client.post(
        "/api/v1/predict",
        headers=auth_headers,
        json={
            "model_id": model_id,
            "dataset_id": dataset_id,
            "series": [
                {"ts": "2026-03-10T00:00:00Z", "values": {"power": 10.5}},
                {"ts": "2026-03-10T00:15:00Z", "values": {"power": 11.0}},
            ],
            "predict_config": {"horizon": 2},
        },
    )
    assert predict_response.status_code == 202
    predict_payload = predict_response.json()
    assert predict_payload["data"]["task_id"].startswith("predict_")
    assert predict_payload["data"]["model_id"] == model_id


@pytest.mark.anyio
async def test_validation_errors_use_envelope(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    response = await client.post(
        "/api/v1/datasets",
        headers=auth_headers,
        json={
            "name": "",
            "description": "bad payload",
            "time_column": "timestamp",
            "target_columns": [],
            "frequency": "1h",
        },
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == 422
    assert payload["message"] == "validation error"
    assert payload["data"] is None
    assert "errors" in payload["details"]
