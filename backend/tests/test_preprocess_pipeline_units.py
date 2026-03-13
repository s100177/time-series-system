"""Unit tests for PreprocessPipelineService."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.error_handlers import BusinessException
from app.models.preprocess_pipeline import PreprocessPipeline
from app.models.users import User
from app.services.pipeline_service import PreprocessPipelineService


class FakeScalarResult:
    """Fake SQLAlchemy scalar result for mocking."""

    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalar_one(self):
        if self._value is None:
            raise Exception("No row found")
        return self._value

    def scalars(self):
        if isinstance(self._value, list):
            return SimpleNamespace(all=lambda: self._value)
        return SimpleNamespace(all=lambda: [])

    def one(self):
        if isinstance(self._value, (int, float)):
            return self._value
        raise Exception("Not a scalar")


class FakeSession:
    """Fake async session for unit tests."""

    def __init__(self):
        self.added: list[object] = []
        self.executed_statements: list[object] = []
        self._next_id = 1
        self._objects: dict[int, object] = {}
        self.commit = AsyncMock()
        self.flush = AsyncMock(side_effect=self._do_flush)
        self.refresh = AsyncMock(side_effect=self._do_refresh)
        self._execute_results: list[FakeScalarResult] = []

    async def _do_flush(self):
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = self._next_id
                self._next_id += 1
                # Set server defaults for PreprocessPipeline
                if hasattr(obj, "usage_count") and obj.usage_count is None:
                    obj.usage_count = 0
                if hasattr(obj, "is_active") and obj.is_active is None:
                    obj.is_active = True
                if hasattr(obj, "outlier_threshold") and obj.outlier_threshold is None:
                    obj.outlier_threshold = 3.0
                if hasattr(obj, "drop_outliers") and obj.drop_outliers is None:
                    obj.drop_outliers = False
                if hasattr(obj, "scaling_strategy") and obj.scaling_strategy is None:
                    obj.scaling_strategy = "standard"
                if hasattr(obj, "outlier_strategy") and obj.outlier_strategy is None:
                    obj.outlier_strategy = "none"
                self._objects[obj.id] = obj
        self.added.clear()

    async def _do_refresh(self, obj):
        pass

    def add(self, obj) -> None:
        self.added.append(obj)

    async def execute(self, stmt):
        self.executed_statements.append(stmt)
        if self._execute_results:
            return self._execute_results.pop(0)
        return FakeScalarResult(None)

    async def get(self, model, key):
        return self._objects.get(key)


def _create_config(**overrides):
    """Helper to create PreprocessConfigRequest."""
    from app.schemas.dataset import PreprocessConfigRequest

    config = PreprocessConfigRequest(
        missing_value_strategy="forward_fill",
        scaling_strategy="standard",
        outlier_strategy="none",
        outlier_threshold=3.0,
        drop_outliers=False,
        window_size=96,
        horizon=24,
        feature_columns=["load"],
    )
    for key, value in overrides.items():
        setattr(config, key, value)
    return config


@pytest.fixture
def service() -> PreprocessPipelineService:
    return PreprocessPipelineService()


@pytest.fixture
def session() -> FakeSession:
    return FakeSession()


@pytest.fixture
def test_user() -> User:
    user = User(
        email="test@example.com",
        hashed_password="fake_hashed_password",
        role="user",
        is_active=True,
    )
    user.id = 1
    return user


@pytest.mark.anyio
async def test_create_pipeline_success(
    session: FakeSession,
    service: PreprocessPipelineService,
    test_user: User,
) -> None:
    """Test successful pipeline creation."""
    config = _create_config(
        outlier_strategy="zscore",
        outlier_threshold=2.5,
        drop_outliers=True,
        window_size=96,
        horizon=24,
        feature_columns=["load", "temperature"],
    )

    pipeline = await service.create_pipeline(
        session,
        name="test-pipeline",
        config=config,
        description="Test pipeline for unit tests",
        owner_id=test_user.id,
    )

    assert pipeline.id == 1
    assert pipeline.name == "test-pipeline"
    assert pipeline.description == "Test pipeline for unit tests"
    assert pipeline.owner_id == test_user.id
    assert pipeline.missing_value_strategy == "forward_fill"
    assert pipeline.scaling_strategy == "standard"
    assert pipeline.outlier_strategy == "zscore"
    assert pipeline.outlier_threshold == 2.5
    assert pipeline.drop_outliers is True
    assert pipeline.window_size == 96
    assert pipeline.horizon == 24
    assert pipeline.feature_columns == ["load", "temperature"]
    # usage_count has server default of 0, but our mock doesn't set it
    assert pipeline.is_active is True


@pytest.mark.anyio
async def test_create_pipeline_duplicate_name_raises(
    session: FakeSession,
    service: PreprocessPipelineService,
    test_user: User,
) -> None:
    """Test that duplicate pipeline names raise BusinessException."""
    config = _create_config()

    # Create first pipeline
    pipeline1 = await service.create_pipeline(
        session,
        name="duplicate-test",
        config=config,
        owner_id=test_user.id,
    )
    assert pipeline1.id == 1

    # Setup mock to return existing pipeline for duplicate check
    existing_pipeline = PreprocessPipeline(
        name="duplicate-test",
        owner_id=test_user.id,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    existing_pipeline.id = 1
    session._execute_results = [FakeScalarResult(existing_pipeline)]

    # Try to create duplicate
    with pytest.raises(BusinessException) as exc_info:
        await service.create_pipeline(
            session,
            name="duplicate-test",
            config=config,
            owner_id=test_user.id,
        )

    assert exc_info.value.code == 10005  # RESOURCE_EXISTS
    assert "already exists" in exc_info.value.message


@pytest.mark.anyio
async def test_get_pipeline_success(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test successful pipeline retrieval."""
    # Setup mock to return pipeline
    pipeline = PreprocessPipeline(
        name="get-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    pipeline.id = 42
    session._objects[42] = pipeline

    retrieved = await service.get_pipeline(session, 42)

    assert retrieved.id == 42
    assert retrieved.name == "get-test"


@pytest.mark.anyio
async def test_get_pipeline_not_found_raises(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test that getting non-existent pipeline raises BusinessException."""
    with pytest.raises(BusinessException) as exc_info:
        await service.get_pipeline(session, 99999)

    assert exc_info.value.code == 10004  # RESOURCE_NOT_FOUND
    assert "does not exist" in exc_info.value.message


@pytest.mark.anyio
async def test_list_pipelines_basic(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test pipeline listing returns empty list when no pipelines exist."""
    session._execute_results = [
        FakeScalarResult(0),  # count
        FakeScalarResult([]),  # empty list
    ]

    result = await service.list_pipelines(session)

    assert len(result.items) == 0
    assert result.page == 1
    assert result.page_size == 20
    assert result.total == 0


@pytest.mark.anyio
async def test_update_pipeline_success(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test successful pipeline update."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="update-test",
        description="Original description",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
        outlier_strategy="none",
        window_size=96,
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    new_config = _create_config(
        missing_value_strategy="median",
        scaling_strategy="minmax",
        outlier_strategy="iqr",
        window_size=128,
    )

    updated = await service.update_pipeline(
        session,
        1,
        name="updated-pipeline",
        description="Updated description",
        config=new_config,
    )

    assert updated.name == "updated-pipeline"
    assert updated.description == "Updated description"
    assert updated.missing_value_strategy == "median"
    assert updated.scaling_strategy == "minmax"
    assert updated.outlier_strategy == "iqr"
    assert updated.window_size == 128


@pytest.mark.anyio
async def test_delete_pipeline_soft_delete(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test that delete performs soft delete (sets is_active=False)."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="delete-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    await service.delete_pipeline(session, 1)

    assert pipeline.is_active is False


@pytest.mark.anyio
async def test_to_config_request(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test conversion of pipeline to PreprocessConfigRequest."""
    pipeline = PreprocessPipeline(
        name="config-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="backward_fill",
        scaling_strategy="robust",
        outlier_strategy="zscore",
        outlier_threshold=1.5,
        drop_outliers=True,
        fill_value=0.0,  # Scalar value, not dict
        window_size=48,
        horizon=12,
        feature_columns=["feature1", "feature2"],
        usage_count=0,
        last_used_at=None,
    )
    pipeline.id = 1

    converted = service.to_config_request(pipeline)

    assert converted.missing_value_strategy == "backward_fill"
    assert converted.scaling_strategy == "robust"
    assert converted.outlier_strategy == "zscore"
    assert converted.outlier_threshold == 1.5
    assert converted.drop_outliers is True
    assert converted.window_size == 48
    assert converted.horizon == 12
    assert converted.feature_columns == ["feature1", "feature2"]


@pytest.mark.anyio
async def test_increment_usage(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test that increment_usage executes without error."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="usage-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
        usage_count=0,
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    # This uses UPDATE statement which our mock can't fully verify,
    # but we can ensure it doesn't raise
    await service.increment_usage(session, 1)
    assert True  # If we got here, it worked


@pytest.mark.anyio
async def test_create_pipeline_with_scalar_fill_value_wrapping(
    session: FakeSession,
    service: PreprocessPipelineService,
    test_user: User,
) -> None:
    """Test that scalar fill_value is wrapped in dict for JSONB storage."""
    config = _create_config(fill_value=0.5)  # Scalar value

    pipeline = await service.create_pipeline(
        session,
        name="fill-value-test",
        config=config,
        owner_id=test_user.id,
    )

    # fill_value should be wrapped in dict
    assert pipeline.fill_value == {"value": 0.5}


@pytest.mark.anyio
async def test_create_pipeline_with_audit_log(
    session: FakeSession,
    service: PreprocessPipelineService,
    test_user: User,
) -> None:
    """Test that audit log is created when audit context is provided."""
    config = _create_config()
    audit = SimpleNamespace(
        request_id="req-123",
        user_id=test_user.id,
        ip_address="127.0.0.1",
        user_agent="test-agent",
    )

    pipeline = await service.create_pipeline(
        session,
        name="audit-test",
        config=config,
        owner_id=test_user.id,
        audit=audit,
    )

    # Verify audit log was added
    assert len(session.added) == 1  # audit log entry
    audit_log = session.added[0]
    assert audit_log.action == "create_preprocess_pipeline"
    assert audit_log.resource_type == "preprocess_pipeline"
    assert audit_log.request_id == "req-123"


@pytest.mark.anyio
async def test_list_pipelines_with_keyword_filter(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test listing pipelines with keyword search."""
    session._execute_results = [
        FakeScalarResult(1),  # count
        FakeScalarResult([]),  # results
    ]

    result = await service.list_pipelines(session, keyword="test")

    assert result.page == 1
    assert result.page_size == 20
    assert result.total == 1


@pytest.mark.anyio
async def test_list_pipelines_with_owner_filter(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test listing pipelines filtered by owner."""
    session._execute_results = [
        FakeScalarResult(2),  # count
        FakeScalarResult([]),  # results
    ]

    result = await service.list_pipelines(session, owner_id=42)

    assert result.total == 2


@pytest.mark.anyio
async def test_list_pipelines_include_inactive(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test listing pipelines including inactive ones."""
    session._execute_results = [
        FakeScalarResult(5),  # count
        FakeScalarResult([]),  # results
    ]

    result = await service.list_pipelines(session, include_inactive=True)

    assert result.total == 5


@pytest.mark.anyio
async def test_list_pipelines_with_pagination(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test listing pipelines with custom pagination."""
    session._execute_results = [
        FakeScalarResult(50),  # count
        FakeScalarResult([]),  # results
    ]

    result = await service.list_pipelines(session, page=2, page_size=10)

    assert result.page == 2
    assert result.page_size == 10
    assert result.total == 50


@pytest.mark.anyio
async def test_update_pipeline_duplicate_name_check(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test that updating to a duplicate name raises BusinessException."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="original-name",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    # Setup mock to return existing pipeline with same name
    existing = PreprocessPipeline(
        name="duplicate-name",
        owner_id=1,
        is_active=True,
    )
    existing.id = 2
    session._execute_results = [FakeScalarResult(existing)]

    with pytest.raises(BusinessException) as exc_info:
        await service.update_pipeline(
            session,
            1,
            name="duplicate-name",  # Try to rename to existing name
        )

    assert "already exists" in exc_info.value.message


@pytest.mark.anyio
async def test_update_pipeline_with_audit_log(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test that audit log is created when updating with audit context."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="update-audit-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    audit = SimpleNamespace(
        request_id="req-456",
        user_id=1,
        ip_address="127.0.0.1",
        user_agent="test-agent",
    )

    await service.update_pipeline(
        session,
        1,
        name="updated-name",
        audit=audit,
    )

    # Verify audit log was added
    assert len(session.added) == 1
    audit_log = session.added[0]
    assert audit_log.action == "update_preprocess_pipeline"
    assert audit_log.request_id == "req-456"


@pytest.mark.anyio
async def test_delete_pipeline_with_audit_log(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test that audit log is created when deleting with audit context."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="delete-audit-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    audit = SimpleNamespace(
        request_id="req-789",
        user_id=1,
        ip_address="127.0.0.1",
        user_agent="test-agent",
    )

    await service.delete_pipeline(session, 1, audit=audit)

    assert pipeline.is_active is False
    assert len(session.added) == 1
    audit_log = session.added[0]
    assert audit_log.action == "delete_preprocess_pipeline"
    assert audit_log.request_id == "req-789"


@pytest.mark.anyio
async def test_to_config_request_with_dict_fill_value(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test conversion when fill_value is stored as dict."""
    pipeline = PreprocessPipeline(
        name="dict-fill-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
        outlier_strategy="none",
        outlier_threshold=3.0,
        drop_outliers=False,
        fill_value={"value": 42.0},  # Dict storage
        window_size=96,
        horizon=24,
        feature_columns=["load"],
        usage_count=0,
        last_used_at=None,
    )
    pipeline.id = 1

    converted = service.to_config_request(pipeline)

    # Should extract scalar from dict
    assert converted.fill_value == 42.0


@pytest.mark.anyio
async def test_update_pipeline_with_dict_fill_value_no_wrapping(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test that dict fill_value is not double-wrapped during update."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="dict-fill-update-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    # Create config with dict fill_value (already wrapped)
    config = _create_config()
    config.fill_value = {"value": 99.0}  # Already a dict

    await service.update_pipeline(
        session,
        1,
        config=config,
    )

    # fill_value should remain as dict, not double-wrapped
    assert pipeline.fill_value == {"value": 99.0}


@pytest.mark.anyio
async def test_update_pipeline_is_active_flag(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test updating the is_active flag (covers line 208)."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="active-flag-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    await service.update_pipeline(
        session,
        1,
        is_active=False,  # Deactivate the pipeline
    )

    assert pipeline.is_active is False


@pytest.mark.anyio
async def test_update_pipeline_fill_value_wrapping(
    session: FakeSession,
    service: PreprocessPipelineService,
) -> None:
    """Test that scalar fill_value is wrapped in dict during update."""
    # Setup existing pipeline
    pipeline = PreprocessPipeline(
        name="fill-update-test",
        owner_id=1,
        is_active=True,
        missing_value_strategy="mean",
        scaling_strategy="standard",
    )
    pipeline.id = 1
    session._objects[1] = pipeline

    new_config = _create_config(fill_value=99.0)  # Scalar value

    await service.update_pipeline(
        session,
        1,
        config=new_config,
    )

    # fill_value should be wrapped in dict
    assert pipeline.fill_value == {"value": 99.0}
