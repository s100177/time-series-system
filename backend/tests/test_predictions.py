from __future__ import annotations

import httpx
import pytest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_async_session
from app.error_handlers import BusinessException
from app.main import app
from app.models.model_version import ModelVersion
from app.models.prediction_job import PredictionJob
from app.models.task_run import TaskRun
from app.schemas.auth import UserClaims
from app.schemas.prediction import PredictionJobCreateRequest
from app.services.prediction_service import PredictionService, AuditContext


@pytest.mark.anyio
async def test_realtime_prediction_rejects_missing_model_with_real_service(client: httpx.AsyncClient) -> None:
    class _SessionGetOnly:
        async def get(self, model, key):
            if model is ModelVersion:
                return None
            return None

    async def override_user() -> UserClaims:
        return UserClaims(sub="qa@example.com", uid=101, email="qa@example.com", role="admin")

    async def override_session():
        yield _SessionGetOnly()

    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_async_session] = override_session
    try:
        realtime = await client.post(
            "/api/v1/predictions/realtime",
            headers={"Authorization": "Bearer test-token"},
            json={
                "model_version_id": 8,
                "series": [
                    {"timestamp": "2026-03-10T00:00:00Z", "values": {"load": 231.5}},
                    {"timestamp": "2026-03-10T01:00:00Z", "values": {"load": 228.9}},
                ],
                "predict_config": {"horizon": 2},
            },
        )
        assert realtime.status_code == 404
        realtime_payload = realtime.json()
        assert realtime_payload["code"] == 10004
        assert "model version 8 does not exist" in realtime_payload["message"]
        assert realtime_payload["data"] is None
        assert realtime_payload["request_id"]
    finally:
        app.dependency_overrides.clear()


class FakePredictionResult:
    def __init__(self, prediction_points, summary_metrics=None, warnings=None):
        self.prediction_points = prediction_points
        self.summary_metrics = summary_metrics or {}
        self.warnings = warnings or []


class FakeAdapter:
    @staticmethod
    def predict(model_type, model_ref, input_data, predict_config):
        return FakePredictionResult(
            prediction_points=[{"ts": "2026-03-10T02:00:00Z", "value": 12.5}],
            summary_metrics={"mae": 0.5, "rmse": 0.7},
        )


class GuardedSession:
    def __init__(self):
        self.added = []
        self.committed = False
        self.flushed = False

    async def get(self, model, key):
        if model is ModelVersion:
            mv = MagicMock(spec=ModelVersion)
            mv.id = 1
            mv.status = "ready"
            mv.model_type = "autoformer"
            mv.model_file_uri = "s3://models/autoformer/v1.pt"
            mv.config_snapshot_uri = "s3://configs/autoformer/v1.json"
            return mv
        if model is PredictionJob:
            pj = MagicMock(spec=PredictionJob)
            pj.id = key
            pj.model_version_id = 1
            pj.dataset_version_id = 2
            pj.task_run_id = 1
            pj.status = "succeeded"
            pj.input_file_uri = None
            pj.result_file_uri = "s3://results/1.json"
            pj.predict_config = {"horizon": 2}
            pj.result_summary = {"summary_metrics": {"mae": 0.5}}
            pj.created_at = datetime.now(UTC)
            pj.started_at = datetime.now(UTC)
            pj.finished_at = datetime.now(UTC)
            return pj
        return None

    async def execute(self, stmt):
        result = MagicMock()
        result.scalar_one.return_value = 150
        result.scalars.return_value.all.return_value = []
        return result

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        self.flushed = True
        for obj in self.added:
            if hasattr(obj, "id"):
                obj.id = 1

    async def commit(self):
        self.committed = True


@pytest.mark.anyio
async def test_prediction_service_get_prediction_job_success() -> None:
    service = PredictionService()

    class SuccessSession:
        async def execute(self, stmt):
            result = MagicMock()
            job = MagicMock()
            job.id = 1
            job.model_version_id = 1
            job.dataset_version_id = 2
            job.task_run_id = 1
            job.status = "succeeded"
            job.input_file_uri = None
            job.result_file_uri = "s3://results/1.json"
            job.predict_config = {"horizon": 2}
            job.result_summary = {"summary_metrics": {"mae": 0.5}}
            job.created_at = datetime.now(UTC)
            job.started_at = datetime.now(UTC)
            job.finished_at = datetime.now(UTC)

            tr = MagicMock()
            tr.progress = 100.0
            tr.queue_name = "prediction"
            tr.retry_count = 0
            tr.error_code = None
            tr.error_message = None
            job.task_run = tr

            result.scalar_one_or_none.return_value = job
            return result

    session = SuccessSession()
    result = await service.get_prediction_job(job_id=1, session=session)

    assert result.id == 1
    assert result.model_version_id == 1
    assert result.dataset_version_id == 2
    assert result.status == "succeeded"
    assert result.result_file_uri == "s3://results/1.json"


@pytest.mark.anyio
async def test_prediction_service_get_prediction_job_not_found() -> None:
    service = PredictionService()

    class NotFoundSession:
        async def execute(self, stmt):
            result = MagicMock()
            result.scalar_one_or_none.return_value = None
            return result

    with pytest.raises(BusinessException) as exc_info:
        await service.get_prediction_job(job_id=999, session=NotFoundSession())

    assert exc_info.value.code == 10004
    assert "prediction job 999 does not exist" in exc_info.value.message


@pytest.mark.anyio
async def test_prediction_service_get_prediction_job_results_success() -> None:
    service = PredictionService()
    session = GuardedSession()

    result = await service.get_prediction_job_results(job_id=1, session=session)

    assert result.prediction_job_id == 1
    assert result.status == "succeeded"
    assert result.result_file_uri == "s3://results/1.json"
    assert result.summary_metrics == {"mae": 0.5}
    assert result.total_points == 150
    assert isinstance(result.sample_points, list)


@pytest.mark.anyio
async def test_prediction_service_get_prediction_job_results_not_found() -> None:
    service = PredictionService()

    class NotFoundSession:
        async def get(self, model, key):
            return None

    with pytest.raises(BusinessException) as exc_info:
        await service.get_prediction_job_results(job_id=999, session=NotFoundSession())

    assert exc_info.value.code == 10004
    assert "prediction job 999 does not exist" in exc_info.value.message


@pytest.mark.anyio
async def test_prediction_service_create_job_celery_dispatch_failure() -> None:
    service = PredictionService()

    class FailureSession:
        def __init__(self):
            self.added = []
            self.committed = False

        async def get(self, model, key):
            if model is ModelVersion:
                mv = MagicMock()
                mv.id = 1
                mv.status = "ready"
                return mv
            if model is PredictionJob:
                return None
            dv = MagicMock()
            dv.id = 2
            dv.status = "ready"
            return dv

        def add(self, obj):
            self.added.append(obj)

        async def flush(self):
            for obj in self.added:
                if hasattr(obj, "id") and obj.id is None:
                    obj.id = 1

        async def commit(self):
            self.committed = True

    session = FailureSession()

    payload = PredictionJobCreateRequest(
        model_version_id=1,
        dataset_version_id=2,
        predict_config={"horizon": 2},
    )

    audit = AuditContext(
        request_id="test-req-1",
        user_id=101,
        ip_address="127.0.0.1",
        user_agent="test-agent",
    )

    async def mock_apply_async(**kwargs):
        raise Exception("Redis connection failed")

    with patch.object(service, "_append_audit_log"):
        with patch("app.tasks.batch_predict") as mock_batch:
            mock_batch.apply_async = mock_apply_async

            with pytest.raises(BusinessException) as exc_info:
                await service.create_prediction_job(payload, session=session, audit=audit)

            assert exc_info.value.code == 90001
            assert "failed to dispatch prediction task" in exc_info.value.message

            assert session.committed is True
            task_run = next((item for item in session.added if isinstance(item, TaskRun)), None)
            if task_run:
                assert task_run.status == "failed"


@pytest.mark.anyio
async def test_prediction_service_list_prediction_jobs_with_status_filter() -> None:
    service = PredictionService()
    session = GuardedSession()

    result = await service.list_prediction_jobs(page=1, page_size=20, status="succeeded", session=session)

    assert result.page == 1
    assert result.page_size == 20
    assert result.total == 150
    assert isinstance(result.items, list)


@pytest.mark.anyio
async def test_prediction_service_list_prediction_jobs_standalone_session() -> None:
    service = PredictionService()

    async def mock_execute(stmt):
        result = MagicMock()
        result.scalar_one.return_value = 0
        result.scalars.return_value.all.return_value = []
        return result

    async_session = AsyncMock(spec=AsyncSession)
    async_session.execute = mock_execute
    async_session.__aenter__.return_value = async_session

    with patch("app.services.prediction_service.AsyncSessionLocal", return_value=async_session):
        result = await service.list_prediction_jobs(page=1, page_size=20, status=None)
        assert result.page == 1
        assert result.page_size == 20
        assert result.total == 0


@pytest.mark.anyio
async def test_prediction_service_get_prediction_job_standalone_session() -> None:
    service = PredictionService()

    async def mock_execute(stmt):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        return result

    async_session = AsyncMock(spec=AsyncSession)
    async_session.execute = mock_execute
    async_session.__aenter__.return_value = async_session

    with patch("app.services.prediction_service.AsyncSessionLocal", return_value=async_session):
        with pytest.raises(BusinessException) as exc_info:
            await service.get_prediction_job(job_id=1)

        assert exc_info.value.code == 10004


@pytest.mark.anyio
async def test_prediction_service_get_prediction_job_results_standalone_session() -> None:
    service = PredictionService()

    async def mock_get(model, key):
        return None

    async_session = AsyncMock(spec=AsyncSession)
    async_session.get = mock_get
    async_session.__aenter__.return_value = async_session

    with patch("app.services.prediction_service.AsyncSessionLocal", return_value=async_session):
        with pytest.raises(BusinessException) as exc_info:
            await service.get_prediction_job_results(job_id=1)

        assert exc_info.value.code == 10004
