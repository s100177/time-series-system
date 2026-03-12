"""Tests for StorageService and ModelMetric/DataQualityReport CRUD operations."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.error_handlers import BusinessException
from app.models.data_quality_report import DataQualityReport
from app.models.dataset_version import DatasetVersion
from app.models.model_metric import ModelMetric
from app.models.model_version import ModelVersion
from app.schemas.dataset import DataQualityReportCreate
from app.schemas.model import ModelMetricCreate
from app.services.dataset_service import DatasetService
from app.services.model_service import ModelService
from app.services.storage import StorageService, get_storage_service


class FakeSession:
    """Fake SQLAlchemy session for unit tests."""

    def __init__(self):
        self.added: list[object] = []
        self._next_id = 1
        self.commit = AsyncMock()
        self.flush = AsyncMock(side_effect=self._do_flush)
        self.refresh = AsyncMock(side_effect=self._do_refresh)
        self._get_results: dict = {}
        self._execute_results: list = []

    def add(self, obj) -> None:
        self.added.append(obj)

    async def _do_flush(self) -> None:
        """Assign IDs to added objects."""
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = self._next_id
                self._next_id += 1

    async def _do_refresh(self, obj) -> None:
        """Simulate refresh by setting server-generated fields."""
        if getattr(obj, "id", None) is None:
            obj.id = self._next_id
            self._next_id += 1
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(UTC)

    async def execute(self, stmt):
        if self._execute_results:
            return self._execute_results.pop(0)
        return FakeScalarResult([])

    async def get(self, model, key):
        return self._get_results.get((model, key), None)


class FakeScalarResult:
    """Fake SQLAlchemy execute result."""

    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        if isinstance(self._value, list) and len(self._value) == 0:
            return None
        if isinstance(self._value, list):
            return self._value[0] if self._value else None
        return self._value

    def scalar_one(self):
        return self._value if not isinstance(self._value, list) else len(self._value)

    def scalars(self):
        return SimpleNamespace(all=lambda: self._value if isinstance(self._value, list) else [])


# ============== StorageService Tests ==============


@pytest.mark.anyio
async def test_storage_service_get_raw_data_path(tmp_path: Path) -> None:
    """Test raw data path generation."""
    service = StorageService()
    service.storage_root = tmp_path

    path = service.get_raw_data_path(dataset_id=1, version=2)

    assert path == tmp_path / "raw" / "1" / "2"
    assert path.exists()


@pytest.mark.anyio
async def test_storage_service_get_processed_data_path(tmp_path: Path) -> None:
    """Test processed data path generation."""
    service = StorageService()
    service.storage_root = tmp_path

    path = service.get_processed_data_path(dataset_id=1, version=2)

    assert path == tmp_path / "processed" / "1" / "2"
    assert path.exists()


@pytest.mark.anyio
async def test_storage_service_get_model_path(tmp_path: Path) -> None:
    """Test model path generation."""
    service = StorageService()
    service.storage_root = tmp_path

    path = service.get_model_path(model_name="informer", version="v1")

    assert path == tmp_path / "models" / "informer" / "v1"
    assert path.exists()


@pytest.mark.anyio
async def test_storage_service_get_prediction_path(tmp_path: Path) -> None:
    """Test prediction path generation."""
    service = StorageService()
    service.storage_root = tmp_path

    path = service.get_prediction_path(prediction_job_id=123)

    assert path == tmp_path / "predictions" / "123"
    assert path.exists()


@pytest.mark.anyio
async def test_storage_service_get_log_path(tmp_path: Path) -> None:
    """Test log path generation."""
    service = StorageService()
    service.storage_root = tmp_path

    path = service.get_log_path(task_type="training", task_id=456)

    assert path == tmp_path / "logs" / "training" / "456"
    assert path.exists()


@pytest.mark.anyio
async def test_storage_service_ensure_directory(tmp_path: Path) -> None:
    """Test directory creation."""
    service = StorageService()
    service.storage_root = tmp_path

    new_path = tmp_path / "nested" / "deep" / "path"
    result = service.ensure_directory(new_path)

    assert result == new_path
    assert new_path.exists()


@pytest.mark.anyio
async def test_storage_service_get_file_uri(tmp_path: Path) -> None:
    """Test file URI conversion."""
    service = StorageService()
    service.storage_root = tmp_path

    path = tmp_path / "test" / "file.csv"
    uri = service.get_file_uri(path)

    assert uri == str(path)


@pytest.mark.anyio
async def test_storage_service_resolve_path(tmp_path: Path) -> None:
    """Test path resolution from URI."""
    service = StorageService()
    service.storage_root = tmp_path

    uri = str(tmp_path / "test" / "file.csv")
    path = service.resolve_path(uri)

    assert path == Path(uri)


@pytest.mark.anyio
async def test_get_storage_service_singleton() -> None:
    """Test storage service singleton."""
    service1 = get_storage_service()
    service2 = get_storage_service()

    assert service1 is service2


# ============== ModelService ModelMetric Tests ==============


@pytest.mark.anyio
async def test_model_service_list_metrics() -> None:
    """Test listing model metrics."""
    service = ModelService()
    session = FakeSession()

    now = datetime.now(UTC)
    metric1 = ModelMetric(
        id=1,
        model_version_id=10,
        metric_name="mse",
        metric_value=0.05,
        split_type="test",
        epoch=5,
        created_at=now,
    )
    metric2 = ModelMetric(
        id=2,
        model_version_id=10,
        metric_name="mae",
        metric_value=0.03,
        split_type="test",
        epoch=5,
        created_at=now,
    )
    session._execute_results = [
        FakeScalarResult([metric1, metric2]),
        FakeScalarResult(2),
    ]

    result = await service.list_metrics(model_version_id=10, session=session)

    assert result.total == 2
    assert len(result.metrics) == 2
    assert result.metrics[0].metric_name == "mse"
    assert result.metrics[1].metric_name == "mae"


@pytest.mark.anyio
async def test_model_service_list_metrics_with_filters() -> None:
    """Test listing model metrics with filters."""
    service = ModelService()
    session = FakeSession()

    now = datetime.now(UTC)
    metric = ModelMetric(
        id=1,
        model_version_id=10,
        metric_name="mse",
        metric_value=0.05,
        split_type="test",
        epoch=5,
        created_at=now,
    )
    session._execute_results = [
        FakeScalarResult([metric]),
        FakeScalarResult(1),
    ]

    result = await service.list_metrics(
        model_version_id=10,
        metric_name="mse",
        split_type="test",
        session=session,
    )

    assert result.total == 1
    assert len(result.metrics) == 1


@pytest.mark.anyio
async def test_model_service_get_metric() -> None:
    """Test getting a single metric."""
    service = ModelService()
    session = FakeSession()

    now = datetime.now(UTC)
    metric = ModelMetric(
        id=1,
        model_version_id=10,
        metric_name="mse",
        metric_value=0.05,
        split_type="test",
        created_at=now,
    )
    session._get_results[(ModelMetric, 1)] = metric

    result = await service.get_metric(metric_id=1, session=session)

    assert result is not None
    assert result.id == 1
    assert result.metric_name == "mse"
    assert result.metric_value == 0.05


@pytest.mark.anyio
async def test_model_service_get_metric_not_found() -> None:
    """Test getting a non-existent metric."""
    service = ModelService()
    session = FakeSession()

    result = await service.get_metric(metric_id=999, session=session)

    assert result is None


@pytest.mark.anyio
async def test_model_service_create_metric() -> None:
    """Test creating a metric."""
    service = ModelService()
    session = FakeSession()

    now = datetime.now(UTC)
    model_version = ModelVersion(
        id=10,
        model_name="informer",
        model_type="informer",
        version_no="v1",
        status="trained",
        created_at=now,
        updated_at=now,
    )
    session._get_results[(ModelVersion, 10)] = model_version

    result = await service.create_metric(
        model_version_id=10,
        metric_name="mse",
        metric_value=0.05,
        split_type="test",
        epoch=5,
        session=session,
    )

    assert result is not None
    assert result.metric_name == "mse"
    assert result.metric_value == 0.05
    assert len(session.added) == 1
    assert isinstance(session.added[0], ModelMetric)


@pytest.mark.anyio
async def test_model_service_create_metric_model_not_found() -> None:
    """Test creating a metric with non-existent model version."""
    service = ModelService()
    session = FakeSession()

    with pytest.raises(BusinessException) as exc_info:
        await service.create_metric(
            model_version_id=999,
            metric_name="mse",
            metric_value=0.05,
            session=session,
        )

    assert "model version 999 does not exist" in str(exc_info.value)


@pytest.mark.anyio
async def test_model_service_bulk_create_metrics() -> None:
    """Test bulk creating metrics."""
    service = ModelService()
    session = FakeSession()

    now = datetime.now(UTC)
    model_version = ModelVersion(
        id=10,
        model_name="informer",
        model_type="informer",
        version_no="v1",
        status="trained",
        created_at=now,
        updated_at=now,
    )
    session._get_results[(ModelVersion, 10)] = model_version

    metrics = [
        ModelMetricCreate(metric_name="mse", metric_value=0.05, split_type="test", epoch=5),
        ModelMetricCreate(metric_name="mae", metric_value=0.03, split_type="test", epoch=5),
        ModelMetricCreate(metric_name="rmse", metric_value=0.22, split_type="test", epoch=5),
    ]

    result = await service.bulk_create_metrics(model_version_id=10, metrics=metrics, session=session)

    assert len(result) == 3
    assert len(session.added) == 3
    assert all(isinstance(m, ModelMetric) for m in session.added)


# ============== DatasetService DataQualityReport Tests ==============


@pytest.mark.anyio
async def test_dataset_service_list_quality_reports() -> None:
    """Test listing data quality reports."""
    service = DatasetService()
    session = FakeSession()

    now = datetime.now(UTC)
    report1 = DataQualityReport(
        id=1,
        dataset_version_id=10,
        report_type="completeness",
        overall_score=0.95,
        metrics={"missing_rate": 0.05},
        created_at=now,
    )
    report2 = DataQualityReport(
        id=2,
        dataset_version_id=10,
        report_type="uniqueness",
        overall_score=0.98,
        metrics={"duplicate_rate": 0.02},
        created_at=now,
    )
    session._execute_results = [
        FakeScalarResult([report1, report2]),
        FakeScalarResult(2),
    ]

    result = await service.list_quality_reports(dataset_version_id=10, session=session)

    assert result.total == 2
    assert len(result.reports) == 2
    assert result.reports[0].report_type == "completeness"
    assert result.reports[1].report_type == "uniqueness"


@pytest.mark.anyio
async def test_dataset_service_list_quality_reports_with_filter() -> None:
    """Test listing data quality reports with filter."""
    service = DatasetService()
    session = FakeSession()

    now = datetime.now(UTC)
    report = DataQualityReport(
        id=1,
        dataset_version_id=10,
        report_type="completeness",
        overall_score=0.95,
        metrics={"missing_rate": 0.05},
        created_at=now,
    )
    session._execute_results = [
        FakeScalarResult([report]),
        FakeScalarResult(1),
    ]

    result = await service.list_quality_reports(
        dataset_version_id=10,
        report_type="completeness",
        session=session,
    )

    assert result.total == 1
    assert len(result.reports) == 1


@pytest.mark.anyio
async def test_dataset_service_get_quality_report_by_id() -> None:
    """Test getting a single quality report."""
    service = DatasetService()
    session = FakeSession()

    now = datetime.now(UTC)
    report = DataQualityReport(
        id=1,
        dataset_version_id=10,
        report_type="completeness",
        overall_score=0.95,
        metrics={"missing_rate": 0.05},
        created_at=now,
    )
    session._get_results[(DataQualityReport, 1)] = report

    result = await service.get_quality_report_by_id(report_id=1, session=session)

    assert result is not None
    assert result.id == 1
    assert result.report_type == "completeness"
    assert result.overall_score == 0.95


@pytest.mark.anyio
async def test_dataset_service_get_quality_report_by_id_not_found() -> None:
    """Test getting a non-existent quality report."""
    service = DatasetService()
    session = FakeSession()

    result = await service.get_quality_report_by_id(report_id=999, session=session)

    assert result is None


@pytest.mark.anyio
async def test_dataset_service_create_quality_report() -> None:
    """Test creating a quality report."""
    service = DatasetService()
    session = FakeSession()

    now = datetime.now(UTC)
    dataset_version = DatasetVersion(
        id=10,
        dataset_id=1,
        version_no=1,
        time_column="ts",
        target_columns=["value"],
        status="ready",
        schema_snapshot={},
        created_at=now,
        updated_at=now,
    )
    session._get_results[(DatasetVersion, 10)] = dataset_version

    result = await service.create_quality_report(
        dataset_version_id=10,
        report_type="completeness",
        metrics={"missing_rate": 0.05, "null_count": 10},
        overall_score=0.95,
        issues={"missing_values": ["col1", "col2"]},
        recommendations={"fill_missing": True},
        row_count=1000,
        analyzed_columns=["col1", "col2", "col3"],
        session=session,
    )

    assert result is not None
    assert result.report_type == "completeness"
    assert result.overall_score == 0.95
    assert len(session.added) == 1
    assert isinstance(session.added[0], DataQualityReport)


@pytest.mark.anyio
async def test_dataset_service_create_quality_report_version_not_found() -> None:
    """Test creating a quality report with non-existent dataset version."""
    service = DatasetService()
    session = FakeSession()

    with pytest.raises(BusinessException) as exc_info:
        await service.create_quality_report(
            dataset_version_id=999,
            report_type="completeness",
            metrics={"missing_rate": 0.05},
            session=session,
        )

    assert "dataset version 999 does not exist" in str(exc_info.value)


@pytest.mark.anyio
async def test_dataset_service_get_quality_report_uses_new_table_first() -> None:
    """Test that get_quality_report uses DataQualityReport table first."""
    service = DatasetService()
    session = FakeSession()

    now = datetime.now(UTC)
    dataset_version = DatasetVersion(
        id=10,
        dataset_id=1,
        version_no=1,
        time_column="ts",
        target_columns=["value"],
        status="ready",
        schema_snapshot={},
        created_at=now,
        updated_at=now,
    )
    session._get_results[(DatasetVersion, 10)] = dataset_version

    # Return a DataQualityReport from the first query
    quality_report = DataQualityReport(
        id=1,
        dataset_version_id=10,
        report_type="completeness",
        overall_score=0.95,
        metrics={"missing_rate": 0.05},
        created_at=now,
    )
    session._execute_results = [
        FakeScalarResult(quality_report),  # DataQualityReport query
    ]

    result = await service.get_quality_report(session=session, version_id=10)

    assert result.dataset_version_id == 10
    assert result.report == {"missing_rate": 0.05}
