from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.error_handlers import BusinessException, ERROR_CODES
from app.models.audit_log import AuditLog
from app.models.dataset_version import DatasetVersion
from app.models.model_version import ModelVersion
from app.models.prediction_job import PredictionJob
from app.models.task_run import TaskRun
from app.models.time_series import PredictionPoint as PredictionPointModel
from app.schemas.common import PaginatedResponse
from app.schemas.prediction import (
    PredictionJobCreateRequest,
    PredictionJobCreateResponse,
    PredictionJobDetail,
    PredictionJobListItem,
    PredictionJobResultSummary,
    PredictionResultSamplePoint,
    RealtimePredictRequest,
    RealtimePredictResponse,
    RealtimePredictionPoint,
)


settings = get_settings()
ALLOWED_PREDICTION_JOB_STATUSES = frozenset(
    {"created", "queued", "running", "succeeded", "failed", "cancel_requested", "cancelled"}
)


def _get_tslib_adapter():
    from algorithm.tslib_adapter import TSLibAdapter

    return TSLibAdapter


@dataclass(slots=True)
class AuditContext:
    request_id: str
    user_id: int | None
    ip_address: str | None
    user_agent: str | None


class PredictionService:
    async def realtime_predict(
        self,
        model_version_id: int,
        series: list[dict[str, Any]],
        predict_config: dict[str, Any],
        *,
        session: AsyncSession | None = None,
        audit: AuditContext | None = None,
    ) -> RealtimePredictResponse:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.realtime_predict(
                    model_version_id=model_version_id,
                    series=series,
                    predict_config=predict_config,
                    session=standalone_session,
                    audit=audit,
                )

        model_version = await session.get(ModelVersion, model_version_id)
        if model_version is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"model version {model_version_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )
        if model_version.status != "ready":
            raise BusinessException(
                code=ERROR_CODES["MODEL_VERSION_NOT_READY"].code,
                message=ERROR_CODES["MODEL_VERSION_NOT_READY"].message,
                status_code=ERROR_CODES["MODEL_VERSION_NOT_READY"].http_status,
                details={"model_version_id": model_version_id},
            )

        model_ref = {
            "model_file_uri": model_version.model_file_uri,
            "config_snapshot_uri": model_version.config_snapshot_uri,
        }
        if not model_version.model_file_uri:
            raise BusinessException(
                code=ERROR_CODES["MODEL_VERSION_NOT_READY"].code,
                message="model version artifact is missing",
                status_code=ERROR_CODES["MODEL_VERSION_NOT_READY"].http_status,
                details={"model_version_id": model_version_id},
            )

        normalized_series = self._normalize_series(series)

        try:
            result = _get_tslib_adapter().predict(
                model_type=model_version.model_type,
                model_ref=model_ref,
                input_data=normalized_series,
                predict_config=predict_config,
            )
        except ValueError as exc:
            message = str(exc)
            if "input_data requires at least" in message:
                raise BusinessException(
                    code=ERROR_CODES["INVALID_PREDICTION_INPUT_LENGTH"].code,
                    message=ERROR_CODES["INVALID_PREDICTION_INPUT_LENGTH"].message,
                    status_code=ERROR_CODES["INVALID_PREDICTION_INPUT_LENGTH"].http_status,
                    details={"reason": message},
                ) from exc
            raise BusinessException(
                code=ERROR_CODES["VALIDATION_ERROR"].code,
                message=message,
                status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            ) from exc

        points = [
            RealtimePredictionPoint(timestamp=self._parse_ts(item["ts"]), value=float(item["value"]))
            for item in result.prediction_points
        ]

        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="realtime_predict",
                resource_type="model_version",
                resource_id=str(model_version_id),
                details={
                    "model_version_id": model_version_id,
                    "input_count": len(normalized_series),
                    "output_count": len(points),
                },
            )
            await session.commit()

        return RealtimePredictResponse(
            model_version_id=model_version_id,
            prediction_points=points,
            summary_metrics=result.summary_metrics,
            warnings=result.warnings,
        )

    async def create_prediction_job(
        self,
        payload: PredictionJobCreateRequest,
        *,
        session: AsyncSession | None = None,
        audit: AuditContext | None = None,
    ) -> PredictionJobCreateResponse:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.create_prediction_job(payload, session=standalone_session, audit=audit)

        model_version = await session.get(ModelVersion, payload.model_version_id)
        if model_version is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"model version {payload.model_version_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )
        if model_version.status != "ready":
            raise BusinessException(
                code=ERROR_CODES["MODEL_VERSION_NOT_READY"].code,
                message=ERROR_CODES["MODEL_VERSION_NOT_READY"].message,
                status_code=ERROR_CODES["MODEL_VERSION_NOT_READY"].http_status,
                details={"model_version_id": payload.model_version_id},
            )

        if payload.dataset_version_id is not None:
            dataset_version = await session.get(DatasetVersion, payload.dataset_version_id)
            if dataset_version is None:
                raise BusinessException(
                    code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                    message=f"dataset version {payload.dataset_version_id} does not exist",
                    status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
                )
            if dataset_version.status != "ready":
                raise BusinessException(
                    code=ERROR_CODES["DATASET_VERSION_NOT_READY"].code,
                    message=ERROR_CODES["DATASET_VERSION_NOT_READY"].message,
                    status_code=ERROR_CODES["DATASET_VERSION_NOT_READY"].http_status,
                    details={"dataset_version_id": payload.dataset_version_id},
                )

        now = datetime.now(UTC)
        task_run = TaskRun(
            task_type="prediction",
            business_type="prediction_job",
            queue_name=settings.celery_prediction_queue,
            status="created",
            progress=0.0,
            input_snapshot=payload.model_dump(),
            requested_by=audit.user_id if audit else None,
            created_at=now,
        )
        session.add(task_run)
        await session.flush()

        job = PredictionJob(
            model_version_id=payload.model_version_id,
            dataset_version_id=payload.dataset_version_id,
            task_run_id=task_run.id,
            input_file_uri=payload.input_file_uri,
            predict_config=payload.predict_config,
            status="created",
            created_at=now,
        )
        session.add(job)
        await session.flush()

        task_run.business_id = job.id

        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="create_prediction_job",
                resource_type="prediction_job",
                resource_id=str(job.id),
                details={
                    "prediction_job_id": job.id,
                    "model_version_id": payload.model_version_id,
                    "dataset_version_id": payload.dataset_version_id,
                },
            )

        await session.commit()

        try:
            from app.tasks import batch_predict

            async_result = batch_predict.apply_async(
                kwargs={"prediction_job_id": job.id},
                queue=settings.celery_prediction_queue,
            )
            task_run.celery_task_id = async_result.id
            task_run.status = "queued"
            job.status = "queued"
            await session.commit()
        except Exception as exc:
            task_run.status = "failed"
            task_run.error_code = str(ERROR_CODES["INTERNAL_ERROR"].code)
            task_run.error_message = str(exc)
            task_run.finished_at = datetime.now(UTC)
            job.status = "failed"
            job.finished_at = task_run.finished_at
            await session.commit()
            raise BusinessException(
                code=ERROR_CODES["INTERNAL_ERROR"].code,
                message="failed to dispatch prediction task",
                status_code=ERROR_CODES["INTERNAL_ERROR"].http_status,
            ) from exc

        return PredictionJobCreateResponse(
            prediction_job_id=job.id,
            task_id=task_run.id,
            status=job.status,
        )

    async def list_prediction_jobs(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None,
        session: AsyncSession | None = None,
    ) -> PaginatedResponse[PredictionJobListItem]:
        self._validate_prediction_job_status(status)
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.list_prediction_jobs(
                    page=page,
                    page_size=page_size,
                    status=status,
                    session=standalone_session,
                )

        base_stmt: Select[tuple[PredictionJob]] = select(PredictionJob)
        count_stmt = select(func.count(PredictionJob.id))
        if status:
            base_stmt = base_stmt.where(PredictionJob.status == status)
            count_stmt = count_stmt.where(PredictionJob.status == status)

        total = (await session.execute(count_stmt)).scalar_one()
        offset = (page - 1) * page_size
        rows = await session.execute(base_stmt.order_by(PredictionJob.created_at.desc()).offset(offset).limit(page_size))
        items = [self._to_prediction_job_item(item) for item in rows.scalars().all()]
        return PaginatedResponse[PredictionJobListItem](
            items=items,
            page=page,
            page_size=page_size,
            total=total,
        )

    async def get_prediction_job(
        self,
        job_id: int,
        *,
        session: AsyncSession | None = None,
    ) -> PredictionJobDetail:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.get_prediction_job(job_id, session=standalone_session)

        row = await session.execute(
            select(PredictionJob)
            .options(selectinload(PredictionJob.task_run))
            .where(PredictionJob.id == job_id)
        )
        job = row.scalar_one_or_none()
        if job is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"prediction job {job_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        task_run = job.task_run
        return PredictionJobDetail(
            **self._to_prediction_job_item(job).model_dump(),
            predict_config=job.predict_config or {},
            result_summary=job.result_summary or {},
            progress=task_run.progress if task_run else 0.0,
            queue_name=task_run.queue_name if task_run else None,
            retry_count=task_run.retry_count if task_run else 0,
            error_code=task_run.error_code if task_run else None,
            error_message=task_run.error_message if task_run else None,
        )

    async def get_prediction_job_results(
        self,
        job_id: int,
        *,
        session: AsyncSession | None = None,
    ) -> PredictionJobResultSummary:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.get_prediction_job_results(job_id, session=standalone_session)

        job = await session.get(PredictionJob, job_id)
        if job is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"prediction job {job_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        total_stmt = select(func.count()).where(PredictionPointModel.prediction_job_id == job_id)
        total_points = int((await session.execute(total_stmt)).scalar_one())

        sample_rows = await session.execute(
            select(PredictionPointModel)
            .where(PredictionPointModel.prediction_job_id == job_id)
            .order_by(PredictionPointModel.ts.asc())
            .limit(100)
        )

        samples = [
            PredictionResultSamplePoint(
                timestamp=item.ts,
                series_key=item.series_key,
                value=item.predicted_value,
            )
            for item in sample_rows.scalars().all()
        ]

        summary = job.result_summary or {}
        metrics = summary.get("summary_metrics") if isinstance(summary, dict) else {}
        if not isinstance(metrics, dict):
            metrics = {}

        return PredictionJobResultSummary(
            prediction_job_id=job.id,
            status=job.status,
            result_file_uri=job.result_file_uri,
            summary_metrics=metrics,
            total_points=total_points,
            sample_points=samples,
        )

    @staticmethod
    def _to_prediction_job_item(job: PredictionJob) -> PredictionJobListItem:
        return PredictionJobListItem(
            id=job.id,
            model_version_id=job.model_version_id,
            dataset_version_id=job.dataset_version_id,
            task_run_id=job.task_run_id,
            status=job.status,
            input_file_uri=job.input_file_uri,
            result_file_uri=job.result_file_uri,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )

    @staticmethod
    def _parse_ts(value: str) -> datetime:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    @staticmethod
    def _normalize_series(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for point in series:
            ts_value = point.get("timestamp") or point.get("ts")
            if ts_value is None:
                raise BusinessException(
                    code=ERROR_CODES["VALIDATION_ERROR"].code,
                    message="timestamp is required for each series point",
                    status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
                )
            normalized.append({"ts": ts_value, "values": point.get("values") or {}})
        return normalized

    @staticmethod
    def _validate_prediction_job_status(status: str | None) -> None:
        if status is None:
            return
        if status in ALLOWED_PREDICTION_JOB_STATUSES:
            return

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="status must be one of created/queued/running/succeeded/failed/cancel_requested/cancelled",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            details={
                "field": "status",
                "allowed_values": sorted(ALLOWED_PREDICTION_JOB_STATUSES),
                "actual_value": status,
            },
        )

    @staticmethod
    def _append_audit_log(
        session: AsyncSession,
        *,
        audit: AuditContext,
        action: str,
        resource_type: str,
        resource_id: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        safe_details = None
        if details is not None:
            safe_details = json.loads(json.dumps(details, default=str))
        session.add(
            AuditLog(
                user_id=audit.user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                request_id=audit.request_id,
                ip_address=audit.ip_address,
                user_agent=audit.user_agent,
                details=safe_details,
            )
        )
