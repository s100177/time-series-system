from __future__ import annotations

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
from app.models.task_run import TaskRun
from app.models.training_job import TrainingJob
from app.schemas.common import PaginatedResponse
from app.schemas.model import (
    ModelCatalogItem,
    ModelVersionDetail,
    ModelVersionListItem,
    TrainingJobCreateRequest,
    TrainingJobCreateResponse,
    TrainingJobDetail,
    TrainingJobListItem,
)
from app.services.model_service import ModelService


settings = get_settings()
ALLOWED_TRAINING_JOB_STATUSES = frozenset(
    {"created", "queued", "running", "succeeded", "failed", "cancel_requested", "cancelled"}
)
ALLOWED_MODEL_VERSION_STATUSES = frozenset({"draft", "training", "ready", "deprecated", "archived"})


@dataclass(slots=True)
class AuditContext:
    request_id: str
    user_id: int | None
    ip_address: str | None
    user_agent: str | None


class TrainingService:
    def __init__(self) -> None:
        self.model_service = ModelService()

    async def create_training_job(
        self,
        payload: TrainingJobCreateRequest,
        *,
        session: AsyncSession | None = None,
        audit: AuditContext | None = None,
    ) -> TrainingJobCreateResponse:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.create_training_job(payload, session=standalone_session, audit=audit)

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

        supported_types = {item.model_type for item in await self.model_service.list_supported_models()}
        if payload.model_type not in supported_types:
            raise BusinessException(
                code=ERROR_CODES["VALIDATION_ERROR"].code,
                message=f"unsupported model_type: {payload.model_type}",
                status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            )

        now = datetime.now(UTC)
        task_run = TaskRun(
            task_type="training",
            business_type="training_job",
            queue_name=settings.celery_training_queue,
            status="created",
            progress=0.0,
            input_snapshot=payload.model_dump(),
            requested_by=audit.user_id if audit else None,
            created_at=now,
        )
        session.add(task_run)
        await session.flush()

        job = TrainingJob(
            dataset_version_id=payload.dataset_version_id,
            task_run_id=task_run.id,
            model_type=payload.model_type,
            train_config=payload.train_config,
            runtime_config=payload.runtime_config or None,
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
                action="create_training_job",
                resource_type="training_job",
                resource_id=str(job.id),
                details={"training_job_id": job.id, "dataset_version_id": payload.dataset_version_id},
            )
        await session.commit()

        try:
            from app.tasks import train_model

            async_result = train_model.apply_async(
                kwargs={"training_job_id": job.id},
                queue=settings.celery_training_queue,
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
                message="failed to dispatch training task",
                status_code=ERROR_CODES["INTERNAL_ERROR"].http_status,
            ) from exc

        return TrainingJobCreateResponse(
            training_job_id=job.id,
            task_id=task_run.id,
            status=job.status,
        )

    async def get_training_job(
        self,
        job_id: int,
        *,
        session: AsyncSession | None = None,
    ) -> TrainingJobDetail:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.get_training_job(job_id, session=standalone_session)

        row = await session.execute(
            select(TrainingJob)
            .options(
                selectinload(TrainingJob.task_run),
                selectinload(TrainingJob.best_model_version),
            )
            .where(TrainingJob.id == job_id)
        )
        job = row.scalar_one_or_none()
        if job is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"training job {job_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )
        return self._to_training_job_detail(job)

    async def list_training_jobs(
        self,
        page: int,
        page_size: int,
        status: str | None,
        *,
        session: AsyncSession | None = None,
    ) -> PaginatedResponse[TrainingJobListItem]:
        self._validate_training_job_status(status)
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.list_training_jobs(
                    page=page,
                    page_size=page_size,
                    status=status,
                    session=standalone_session,
                )

        base_stmt: Select[tuple[TrainingJob]] = select(TrainingJob).options(selectinload(TrainingJob.task_run))
        count_stmt = select(func.count(TrainingJob.id))
        if status:
            base_stmt = base_stmt.where(TrainingJob.status == status)
            count_stmt = count_stmt.where(TrainingJob.status == status)

        total = (await session.execute(count_stmt)).scalar_one()
        offset = (page - 1) * page_size
        rows = await session.execute(base_stmt.order_by(TrainingJob.created_at.desc()).offset(offset).limit(page_size))
        items = [self._to_training_job_item(job) for job in rows.scalars().all()]
        return PaginatedResponse[TrainingJobListItem](
            items=items,
            page=page,
            page_size=page_size,
            total=total,
        )

    async def list_model_versions(
        self,
        page: int,
        page_size: int,
        model_type: str | None,
        status: str | None,
        *,
        session: AsyncSession | None = None,
    ) -> PaginatedResponse[ModelVersionListItem]:
        self._validate_model_version_status(status)
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.list_model_versions(
                    page=page,
                    page_size=page_size,
                    model_type=model_type,
                    status=status,
                    session=standalone_session,
                )

        base_stmt: Select[tuple[ModelVersion]] = select(ModelVersion)
        count_stmt = select(func.count(ModelVersion.id))
        if model_type:
            base_stmt = base_stmt.where(ModelVersion.model_type == model_type)
            count_stmt = count_stmt.where(ModelVersion.model_type == model_type)
        if status:
            base_stmt = base_stmt.where(ModelVersion.status == status)
            count_stmt = count_stmt.where(ModelVersion.status == status)

        total = (await session.execute(count_stmt)).scalar_one()
        offset = (page - 1) * page_size
        rows = await session.execute(base_stmt.order_by(ModelVersion.created_at.desc()).offset(offset).limit(page_size))
        items = [self._to_model_version_item(item) for item in rows.scalars().all()]
        return PaginatedResponse[ModelVersionListItem](
            items=items,
            page=page,
            page_size=page_size,
            total=total,
        )

    async def get_model_version(
        self,
        version_id: int,
        *,
        session: AsyncSession | None = None,
    ) -> ModelVersionDetail:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.get_model_version(version_id, session=standalone_session)

        model_version = await session.get(ModelVersion, version_id)
        if model_version is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"model version {version_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )
        return ModelVersionDetail(
            id=model_version.id,
            training_job_id=model_version.training_job_id,
            model_name=model_version.model_name,
            model_type=model_version.model_type,
            version_no=model_version.version_no,
            status=model_version.status,
            model_file_uri=model_version.model_file_uri,
            config_snapshot_uri=model_version.config_snapshot_uri,
            framework=model_version.framework,
            framework_version=model_version.framework_version,
            train_metrics_snapshot=model_version.train_metrics_snapshot,
            created_at=model_version.created_at,
            updated_at=model_version.updated_at,
        )

    async def list_supported_models(self) -> list[ModelCatalogItem]:
        return await self.model_service.list_supported_models()

    @staticmethod
    def _validate_training_job_status(status: str | None) -> None:
        if status is None:
            return
        if status in ALLOWED_TRAINING_JOB_STATUSES:
            return

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="status must be one of created/queued/running/succeeded/failed/cancel_requested/cancelled",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            details={
                "field": "status",
                "allowed_values": sorted(ALLOWED_TRAINING_JOB_STATUSES),
                "actual_value": status,
            },
        )

    @staticmethod
    def _validate_model_version_status(status: str | None) -> None:
        if status is None:
            return
        if status in ALLOWED_MODEL_VERSION_STATUSES:
            return

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="status must be one of draft/training/ready/deprecated/archived",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            details={
                "field": "status",
                "allowed_values": sorted(ALLOWED_MODEL_VERSION_STATUSES),
                "actual_value": status,
            },
        )

    @staticmethod
    def _to_training_job_item(job: TrainingJob) -> TrainingJobListItem:
        return TrainingJobListItem(
            id=job.id,
            dataset_version_id=job.dataset_version_id,
            task_run_id=job.task_run_id,
            model_type=job.model_type,
            status=job.status,
            train_config=job.train_config or {},
            runtime_config=job.runtime_config,
            best_model_version_id=job.best_model_version_id,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )

    def _to_training_job_detail(self, job: TrainingJob) -> TrainingJobDetail:
        metrics = None
        loss_curve_path = None
        if job.best_model_version is not None:
            metrics = job.best_model_version.train_metrics_snapshot
            if isinstance(metrics, dict):
                loss_curve_path = metrics.get("loss_curve_path")

        task_run = job.task_run
        return TrainingJobDetail(
            **self._to_training_job_item(job).model_dump(),
            progress=task_run.progress if task_run else 0.0,
            queue_name=task_run.queue_name if task_run else None,
            retry_count=task_run.retry_count if task_run else 0,
            error_code=task_run.error_code if task_run else None,
            error_message=task_run.error_message if task_run else None,
            train_metrics=metrics,
            loss_curve_path=loss_curve_path,
        )

    @staticmethod
    def _to_model_version_item(model_version: ModelVersion) -> ModelVersionListItem:
        return ModelVersionListItem(
            id=model_version.id,
            training_job_id=model_version.training_job_id,
            model_name=model_version.model_name,
            model_type=model_version.model_type,
            version_no=model_version.version_no,
            status=model_version.status,
            model_file_uri=model_version.model_file_uri,
            config_snapshot_uri=model_version.config_snapshot_uri,
            framework=model_version.framework,
            framework_version=model_version.framework_version,
            created_at=model_version.created_at,
            updated_at=model_version.updated_at,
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
        session.add(
            AuditLog(
                user_id=audit.user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                request_id=audit.request_id,
                ip_address=audit.ip_address,
                user_agent=audit.user_agent,
                details=details or {},
            )
        )
