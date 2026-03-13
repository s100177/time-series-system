from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.auth import get_current_user
from app.database import get_async_session
from app.error_handlers import BusinessException, ERROR_CODES
from app.main import app
from app.models.audit_log import AuditLog
from app.models.data_quality_report import DataQualityReport
from app.models.dataset_version import DatasetVersion
from app.models.model_metric import ModelMetric
from app.models.model_version import ModelVersion
from app.schemas.auth import UserClaims
from app.schemas.model import ModelMetricCreate, ModelVersionCompareRequest
from app.services.dataset_service import AuditContext as DatasetAuditContext, DatasetService
from app.services.model_service import AuditContext as ModelAuditContext, ModelService


class FakeWriteSession:
    def __init__(self) -> None:
        self.added: list[object] = []
        self._next_id = 1
        self._get_results: dict[tuple[type, int], object] = {}
        self._execute_results: list[FakeScalarResult] = []
        self.commit = AsyncMock()
        self.flush = AsyncMock(side_effect=self._do_flush)
        self.refresh = AsyncMock(side_effect=self._do_refresh)

    def add(self, obj: object) -> None:
        self.added.append(obj)

    async def get(self, model: type, key: int):
        return self._get_results.get((model, key))

    async def execute(self, stmt):
        if self._execute_results:
            return self._execute_results.pop(0)
        return FakeScalarResult(None)

    async def _do_flush(self) -> None:
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                setattr(obj, "id", self._next_id)
                self._next_id += 1

    async def _do_refresh(self, obj: object) -> None:
        if getattr(obj, "id", None) is None:
            setattr(obj, "id", self._next_id)
            self._next_id += 1
        if getattr(obj, "created_at", None) is None:
            setattr(obj, "created_at", datetime.now(UTC))


class FakeScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalar_one(self):
        return self._value

    def scalars(self):
        return SimpleNamespace(all=lambda: self._value if isinstance(self._value, list) else [])


class ExecuteShouldNotRunSession:
    async def execute(self, stmt):
        raise AssertionError("service layer execute should not run for request validation failures")


@pytest.mark.anyio
async def test_create_model_metric_commits_and_writes_audit_log() -> None:
    service = ModelService()
    session = FakeWriteSession()
    now = datetime.now(UTC)
    session._get_results[(ModelVersion, 10)] = ModelVersion(
        id=10,
        model_name="informer-load",
        model_type="informer",
        version_no="v1",
        status="ready",
        created_at=now,
        updated_at=now,
    )

    result = await service.create_metric(
        model_version_id=10,
        metric_name="mse",
        metric_value=0.12,
        split_type="val",
        epoch=3,
        labels={"stage": "epoch-end"},
        audit=ModelAuditContext(
            request_id="req_metric_1",
            user_id=7,
            ip_address="127.0.0.1",
            user_agent="pytest",
        ),
        session=session,
    )

    assert result.metric_name == "mse"
    assert result.model_version_id == 10
    assert session.commit.await_count == 1
    assert any(isinstance(item, ModelMetric) for item in session.added)
    assert any(isinstance(item, AuditLog) and item.action == "create_model_metric" for item in session.added)


@pytest.mark.anyio
async def test_bulk_create_metrics_commits_and_writes_audit_log() -> None:
    service = ModelService()
    session = FakeWriteSession()
    now = datetime.now(UTC)
    session._get_results[(ModelVersion, 11)] = ModelVersion(
        id=11,
        model_name="autoformer-load",
        model_type="autoformer",
        version_no="v2",
        status="ready",
        created_at=now,
        updated_at=now,
    )

    result = await service.bulk_create_metrics(
        model_version_id=11,
        metrics=[
            ModelMetricCreate(metric_name="mse", metric_value=0.10, split_type="train", epoch=1),
            ModelMetricCreate(metric_name="mse", metric_value=0.08, split_type="val", epoch=1),
        ],
        audit=ModelAuditContext(
            request_id="req_metric_bulk_1",
            user_id=8,
            ip_address="127.0.0.2",
            user_agent="pytest",
        ),
        session=session,
    )

    assert result.total == 2
    assert len(result.metrics) == 2
    assert session.commit.await_count == 1
    assert len([item for item in session.added if isinstance(item, ModelMetric)]) == 2
    assert any(isinstance(item, AuditLog) and item.action == "bulk_create_model_metrics" for item in session.added)


@pytest.mark.anyio
async def test_create_quality_report_commits_and_writes_audit_log() -> None:
    service = DatasetService()
    session = FakeWriteSession()
    now = datetime.now(UTC)
    session._get_results[(DatasetVersion, 6)] = DatasetVersion(
        id=6,
        dataset_id=2,
        version_no=1,
        time_column="timestamp",
        target_columns=["load"],
        status="ready",
        schema_snapshot={},
        created_at=now,
        updated_at=now,
    )

    result = await service.create_quality_report(
        dataset_version_id=6,
        report_type="completeness",
        metrics={"missing_rate": 0.02},
        overall_score=0.98,
        issues={"missing_columns": []},
        recommendations={"impute": False},
        row_count=1200,
        analyzed_columns=["load"],
        audit=DatasetAuditContext(
            request_id="req_quality_1",
            user_id=9,
            ip_address="127.0.0.3",
            user_agent="pytest",
        ),
        session=session,
    )

    assert result.dataset_version_id == 6
    assert result.report_type == "completeness"
    assert session.commit.await_count == 1
    assert any(isinstance(item, DataQualityReport) for item in session.added)
    assert any(
        isinstance(item, AuditLog) and item.action == "create_data_quality_report" for item in session.added
    )


@pytest.mark.anyio
async def test_create_metric_model_missing_raises_and_does_not_commit() -> None:
    service = ModelService()
    session = FakeWriteSession()

    with pytest.raises(BusinessException):
        await service.create_metric(
            model_version_id=404,
            metric_name="mse",
            metric_value=0.1,
            session=session,
        )

    assert session.commit.await_count == 0
    assert not any(isinstance(item, ModelMetric) for item in session.added)


@pytest.mark.anyio
async def test_bulk_create_model_metrics_api_returns_metrics_and_total(client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    session = FakeWriteSession()
    session._get_results[(ModelVersion, 20)] = ModelVersion(
        id=20,
        model_name="informer-load",
        model_type="informer",
        version_no="v3",
        status="ready",
        created_at=now,
        updated_at=now,
    )

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield session

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/model-versions/20/metrics/bulk",
            headers={"Authorization": "Bearer test-token"},
            json=[
                {"metric_name": "mse", "metric_value": 0.10, "split_type": "train", "epoch": 1},
                {"metric_name": "mae", "metric_value": 0.08, "split_type": "val", "epoch": 1},
            ],
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["code"] == 0
        assert payload["data"]["total"] == 2
        assert len(payload["data"]["metrics"]) == 2
        assert payload["data"]["metrics"][0]["model_version_id"] == 20
        assert payload["data"]["page"] == 1
        assert payload["data"]["page_size"] == 2
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_bulk_create_model_metrics_api_rejects_payload_over_100(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/model-versions/20/metrics/bulk",
            headers={"Authorization": "Bearer test-token"},
            json=[
                {"metric_name": "mse", "metric_value": 0.10 + i * 0.001, "split_type": "train", "epoch": i}
                for i in range(101)
            ],
        )

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert payload["message"] == "parameter validation failed"
        error_fields = [tuple(err.get("loc", [])) for err in payload["details"]["errors"]]
        assert ("body",) in error_fields
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_bulk_create_model_metrics_api_rejects_empty_payload(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/model-versions/20/metrics/bulk",
            headers={"Authorization": "Bearer test-token"},
            json=[],
        )

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert payload["message"] == "parameter validation failed"
        error_fields = [tuple(err.get("loc", [])) for err in payload["details"]["errors"]]
        assert ("body",) in error_fields
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_model_metrics_api_rejects_invalid_split_type(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get(
            "/api/v1/model-versions/20/metrics?split_type=invalid",
            headers={"Authorization": "Bearer test-token"},
        )

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert payload["message"] == "parameter validation failed"
        error_fields = [tuple(err.get("loc", [])) for err in payload["details"]["errors"]]
        assert ("query", "split_type") in error_fields
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_create_quality_report_api_rejects_invalid_report_type(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield FakeWriteSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/dataset-versions/6/quality-reports",
            headers={"Authorization": "Bearer test-token"},
            json={
                "report_type": "custom_report",
                "metrics": {"missing_rate": 0.01},
                "overall_score": 0.99,
            },
        )

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert payload["message"] == "parameter validation failed"
        error_fields = [tuple(err.get("loc", [])) for err in payload["details"]["errors"]]
        assert ("body", "report_type") in error_fields
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_quality_reports_api_rejects_invalid_report_type_filter(client: httpx.AsyncClient) -> None:
    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield ExecuteShouldNotRunSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.get(
            "/api/v1/dataset-versions/6/quality-reports?report_type=invalid",
            headers={"Authorization": "Bearer test-token"},
        )

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == 10001
        assert payload["message"] == "parameter validation failed"
        error_fields = [tuple(err.get("loc", [])) for err in payload["details"]["errors"]]
        assert ("query", "report_type") in error_fields
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_trigger_preprocess_api_rejects_when_active_task_exists(client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    session = FakeWriteSession()
    session._get_results[(DatasetVersion, 6)] = DatasetVersion(
        id=6,
        dataset_id=2,
        version_no=1,
        source_type="upload",
        raw_file_uri="/tmp/raw.csv",
        processed_file_uri=None,
        time_column="timestamp",
        target_columns=["load"],
        status="processing",
        schema_snapshot={},
        preprocess_snapshot={},
        created_at=now,
        updated_at=now,
    )
    session._execute_results = [FakeScalarResult(77)]

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield session

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/dataset-versions/6/preprocess",
            headers={"Authorization": "Bearer test-token"},
            json={"missing_value_strategy": "mean"},
        )

        assert response.status_code == 409
        payload = response.json()
        assert payload["code"] == ERROR_CODES["PREPROCESS_TASK_ACTIVE"].code
        assert payload["message"] == ERROR_CODES["PREPROCESS_TASK_ACTIVE"].message
        assert payload["details"]["dataset_version_id"] == 6
        assert payload["details"]["active_task_run_id"] == 77
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_compare_model_versions_api_success(client: httpx.AsyncClient) -> None:
    """Test model comparison API returns ranked results."""
    now = datetime.now(UTC)

    session = FakeWriteSession()

    # Create model versions
    v1 = ModelVersion(
        id=1,
        model_name="informer-v1",
        model_type="informer",
        version_no="v1",
        status="ready",
        created_at=now,
        updated_at=now,
    )
    v2 = ModelVersion(
        id=2,
        model_name="autoformer-v1",
        model_type="autoformer",
        version_no="v1",
        status="ready",
        created_at=now,
        updated_at=now,
    )
    session._get_results[(ModelVersion, 1)] = v1
    session._get_results[(ModelVersion, 2)] = v2

    # Create metrics for both models (v2 has better MSE)
    m1_mse = ModelMetric(id=1, model_version_id=1, metric_name="MSE", metric_value=0.0234, split_type="test", created_at=now)
    m1_mae = ModelMetric(id=2, model_version_id=1, metric_name="MAE", metric_value=0.1456, split_type="test", created_at=now)
    m2_mse = ModelMetric(id=3, model_version_id=2, metric_name="MSE", metric_value=0.0198, split_type="test", created_at=now)
    m2_mae = ModelMetric(id=4, model_version_id=2, metric_name="MAE", metric_value=0.1234, split_type="test", created_at=now)

    session._execute_results = [
        FakeScalarResult([v1, v2]),  # Model versions query
        FakeScalarResult([m1_mse, m1_mae, m2_mse, m2_mae]),  # Metrics query
    ]

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield session

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/model-versions/compare",
            headers={"Authorization": "Bearer test-token"},
            json={"model_version_ids": [1, 2], "metric_names": ["MSE", "MAE"], "split_type": "test"},
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["code"] == 0
        data = payload["data"]

        # Check models are returned
        assert len(data["models"]) == 2
        assert data["models"][0]["rank"] == 1  # v2 should be first (better MSE)
        assert data["models"][0]["model_version_id"] == 2
        assert data["models"][0]["metrics"]["MSE"] == 0.0198

        assert data["models"][1]["rank"] == 2
        assert data["models"][1]["model_version_id"] == 1
        assert data["models"][1]["metrics"]["MSE"] == 0.0234

        # Check best model
        assert data["best_model"]["model_version_id"] == 2
        assert data["best_model"]["primary_metric"] == "MSE"
        assert data["best_model"]["primary_value"] == 0.0198

        # Check summary
        assert data["comparison_summary"]["model_count"] == 2
        assert data["comparison_summary"]["metric_count"] == 2
        assert data["comparison_summary"]["split_type"] == "test"
        assert data["comparison_summary"]["primary_metric"] == "MSE"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_compare_model_versions_api_rejects_single_model(client: httpx.AsyncClient) -> None:
    """Test model comparison API rejects single model (requires 2-10)."""
    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield FakeWriteSession()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/model-versions/compare",
            headers={"Authorization": "Bearer test-token"},
            json={"model_version_ids": [1]},
        )

        assert response.status_code == 422
        payload = response.json()
        assert payload["code"] == ERROR_CODES["VALIDATION_ERROR"].code
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_compare_model_versions_api_rejects_missing_model(client: httpx.AsyncClient) -> None:
    """Test model comparison API returns 404 for missing model versions."""
    now = datetime.now(UTC)
    session = FakeWriteSession()

    # Only v1 exists, v999 does not
    v1 = ModelVersion(id=1, model_name="informer-v1", model_type="informer", version_no="v1", status="ready", created_at=now, updated_at=now)
    session._get_results[(ModelVersion, 1)] = v1
    session._execute_results = [FakeScalarResult([v1])]

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield session

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/model-versions/compare",
            headers={"Authorization": "Bearer test-token"},
            json={"model_version_ids": [1, 999]},
        )

        assert response.status_code == 404
        payload = response.json()
        assert payload["code"] == ERROR_CODES["RESOURCE_NOT_FOUND"].code
        assert 999 in payload["details"]["missing_ids"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_compare_model_versions_api_rejects_not_ready_model(client: httpx.AsyncClient) -> None:
    """Test model comparison API rejects models that are not ready."""
    now = datetime.now(UTC)
    session = FakeWriteSession()

    # v1 is ready, v2 is still training
    v1 = ModelVersion(id=1, model_name="informer-v1", model_type="informer", version_no="v1", status="ready", created_at=now, updated_at=now)
    v2 = ModelVersion(id=2, model_name="autoformer-v1", model_type="autoformer", version_no="v1", status="training", created_at=now, updated_at=now)
    session._get_results[(ModelVersion, 1)] = v1
    session._get_results[(ModelVersion, 2)] = v2
    session._execute_results = [FakeScalarResult([v1, v2])]

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield session

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        response = await client.post(
            "/api/v1/model-versions/compare",
            headers={"Authorization": "Bearer test-token"},
            json={"model_version_ids": [1, 2]},
        )

        assert response.status_code == 409
        payload = response.json()
        assert payload["code"] == ERROR_CODES["MODEL_VERSION_NOT_READY"].code
        assert 2 in payload["details"]["not_ready_ids"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_model_service_compare_model_versions_basic() -> None:
    """Test service layer comparison with basic metrics."""
    now = datetime.now(UTC)
    session = FakeWriteSession()

    v1 = ModelVersion(id=1, model_name="informer-v1", model_type="informer", version_no="v1", status="ready", created_at=now, updated_at=now)
    v2 = ModelVersion(id=2, model_name="autoformer-v1", model_type="autoformer", version_no="v1", status="ready", created_at=now, updated_at=now)
    session._get_results[(ModelVersion, 1)] = v1
    session._get_results[(ModelVersion, 2)] = v2

    m1 = ModelMetric(id=1, model_version_id=1, metric_name="MSE", metric_value=0.05, split_type="test", created_at=now)
    m2 = ModelMetric(id=2, model_version_id=2, metric_name="MSE", metric_value=0.03, split_type="test", created_at=now)
    session._execute_results = [
        FakeScalarResult([v1, v2]),
        FakeScalarResult([m1, m2]),
    ]

    service = ModelService()
    payload = ModelVersionCompareRequest(model_version_ids=[1, 2], split_type="test")

    result = await service.compare_model_versions(payload, session=session)

    assert len(result.models) == 2
    assert result.models[0].rank == 1
    assert result.models[0].model_version_id == 2  # Better MSE
    assert result.best_model.model_version_id == 2
    assert result.best_model.primary_metric == "MSE"
    assert result.best_model.primary_value == 0.03
