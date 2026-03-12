from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.error_handlers import BusinessException, ERROR_CODES
from app.models.audit_log import AuditLog
from app.models.prediction_job import PredictionJob
from app.models.preprocess_job import PreprocessJob
from app.models.task_log import TaskLog
from app.models.task_run import TaskRun
from app.models.training_job import TrainingJob
from app.schemas.common import PaginatedResponse
from app.schemas.task import TaskActionResponse, TaskDetail, TaskListItem, TaskLogItem


settings = get_settings()
CANCELABLE = {"created", "queued", "running"}
ALREADY_CANCELLED = {"cancel_requested", "cancelled"}
RETRYABLE = {"failed", "cancelled"}
ALLOWED_TASK_TYPES = frozenset({"preprocess", "training", "prediction"})
ALLOWED_TASK_STATUSES = frozenset(
    {"created", "queued", "running", "succeeded", "failed", "cancel_requested", "cancelled"}
)


@dataclass(slots=True)
class AuditContext:
    request_id: str
    user_id: int | None
    ip_address: str | None
    user_agent: str | None


class TaskService:
    async def list_tasks(
        self,
        *,
        page: int,
        page_size: int,
        task_type: str | None,
        status: str | None,
        session: AsyncSession | None = None,
    ) -> PaginatedResponse[TaskListItem]:
        self._validate_task_type(task_type)
        self._validate_task_status(status)
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.list_tasks(
                    page=page,
                    page_size=page_size,
                    task_type=task_type,
                    status=status,
                    session=standalone_session,
                )

        base_stmt: Select[tuple[TaskRun]] = select(TaskRun)
        count_stmt = select(func.count(TaskRun.id))
        if task_type:
            base_stmt = base_stmt.where(TaskRun.task_type == task_type)
            count_stmt = count_stmt.where(TaskRun.task_type == task_type)
        if status:
            base_stmt = base_stmt.where(TaskRun.status == status)
            count_stmt = count_stmt.where(TaskRun.status == status)

        total = int((await session.execute(count_stmt)).scalar_one())
        offset = (page - 1) * page_size
        rows = await session.execute(base_stmt.order_by(TaskRun.created_at.desc()).offset(offset).limit(page_size))
        items = [self._to_task_item(item) for item in rows.scalars().all()]
        return PaginatedResponse[TaskListItem](items=items, page=page, page_size=page_size, total=total)

    async def get_task(self, task_id: int, *, session: AsyncSession | None = None) -> TaskDetail:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.get_task(task_id, session=standalone_session)

        task = await session.get(TaskRun, task_id)
        if task is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"task {task_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        item = self._to_task_item(task)
        return TaskDetail(
            **item.model_dump(),
            celery_task_id=task.celery_task_id,
            worker_name=task.worker_name,
            error_code=task.error_code,
            error_message=task.error_message,
            input_snapshot=task.input_snapshot,
            result_snapshot=task.result_snapshot,
        )

    async def get_task_logs(
        self,
        task_id: int,
        *,
        page: int,
        page_size: int,
        session: AsyncSession | None = None,
    ) -> PaginatedResponse[TaskLogItem]:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.get_task_logs(
                    task_id,
                    page=page,
                    page_size=page_size,
                    session=standalone_session,
                )

        task = await session.get(TaskRun, task_id)
        if task is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"task {task_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        count_stmt = select(func.count(TaskLog.id)).where(TaskLog.task_run_id == task_id)
        total = int((await session.execute(count_stmt)).scalar_one())
        offset = (page - 1) * page_size
        rows = await session.execute(
            select(TaskLog)
            .where(TaskLog.task_run_id == task_id)
            .order_by(TaskLog.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = [
            TaskLogItem(
                id=item.id,
                task_run_id=item.task_run_id,
                level=item.level,
                message=item.message,
                details=item.details,
                created_at=item.created_at,
            )
            for item in rows.scalars().all()
        ]
        return PaginatedResponse[TaskLogItem](items=items, page=page, page_size=page_size, total=total)

    async def cancel_task(
        self,
        task_id: int,
        *,
        session: AsyncSession | None = None,
        audit: AuditContext | None = None,
    ) -> TaskActionResponse:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.cancel_task(task_id, session=standalone_session, audit=audit)

        task = await session.get(TaskRun, task_id)
        if task is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"task {task_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        if task.status in ALREADY_CANCELLED:
            if audit is not None:
                self._append_audit_log(
                    session,
                    audit=audit,
                    action="cancel_task",
                    resource_type="task_run",
                    resource_id=str(task.id),
                    details={
                        "task_id": task.id,
                        "task_type": task.task_type,
                        "idempotent": True,
                        "status": task.status,
                    },
                )
                await session.commit()

            return TaskActionResponse(
                task_id=task.id,
                status=task.status,
                message="task already in cancel flow",
            )

        if task.status not in CANCELABLE:
            raise BusinessException(
                code=ERROR_CODES["VALIDATION_ERROR"].code,
                message=f"task {task_id} in status {task.status} cannot be cancelled",
                status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            )

        prev_status = task.status
        next_status = "cancelled" if task.status == "created" else "cancel_requested"
        task.status = next_status
        if next_status == "cancelled":
            task.finished_at = datetime.now(UTC)
        self._append_task_log(
            session,
            task_run_id=task.id,
            level="info",
            message="task cancel requested",
            details={"from_status": prev_status, "to_status": next_status},
        )
        await self._update_business_status(session, task=task, status=next_status)

        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="cancel_task",
                resource_type="task_run",
                resource_id=str(task.id),
                details={
                    "task_id": task.id,
                    "task_type": task.task_type,
                    "idempotent": False,
                    "from_status": prev_status,
                    "to_status": next_status,
                },
            )

        await session.commit()

        if task.celery_task_id:
            from app.celery_app import celery_app

            celery_app.control.revoke(task.celery_task_id, terminate=prev_status == "running")

        return TaskActionResponse(task_id=task.id, status=task.status)

    async def retry_task(
        self,
        task_id: int,
        *,
        session: AsyncSession | None = None,
        audit: AuditContext | None = None,
    ) -> TaskActionResponse:
        if session is None:
            async with AsyncSessionLocal() as standalone_session:
                return await self.retry_task(task_id, session=standalone_session, audit=audit)

        old_task = await session.get(TaskRun, task_id)
        if old_task is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"task {task_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        if old_task.status not in RETRYABLE:
            raise BusinessException(
                code=ERROR_CODES["VALIDATION_ERROR"].code,
                message=f"task {task_id} in status {old_task.status} cannot be retried",
                status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            )

        if old_task.task_type == "preprocess":
            new_task = await self._retry_preprocess(session, old_task)
        elif old_task.task_type == "training":
            new_task = await self._retry_training(session, old_task)
        elif old_task.task_type == "prediction":
            new_task = await self._retry_prediction(session, old_task)
        else:
            raise BusinessException(
                code=ERROR_CODES["VALIDATION_ERROR"].code,
                message=f"unsupported task_type for retry: {old_task.task_type}",
                status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            )

        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="retry_task",
                resource_type="task_run",
                resource_id=str(old_task.id),
                details={"task_id": old_task.id, "new_task_id": new_task.id, "task_type": old_task.task_type},
            )

        await session.commit()
        return TaskActionResponse(task_id=new_task.id, status=new_task.status, message=f"retried from {task_id}")

    async def _retry_preprocess(self, session: AsyncSession, old_task: TaskRun) -> TaskRun:
        preprocess_job = (
            await session.execute(select(PreprocessJob).where(PreprocessJob.task_run_id == old_task.id))
        ).scalar_one_or_none()
        if preprocess_job is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"preprocess job for task {old_task.id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        new_task = TaskRun(
            task_type="preprocess",
            business_type="preprocess_job",
            queue_name=settings.celery_preprocess_queue,
            status="created",
            progress=0.0,
            input_snapshot=old_task.input_snapshot,
            retry_count=old_task.retry_count + 1,
            requested_by=old_task.requested_by,
        )
        session.add(new_task)
        await session.flush()

        new_job = PreprocessJob(
            dataset_version_id=preprocess_job.dataset_version_id,
            task_run_id=new_task.id,
            config_snapshot=preprocess_job.config_snapshot,
            status="created",
        )
        session.add(new_job)
        await session.flush()

        new_task.business_id = new_job.id
        await session.commit()

        from app.tasks import preprocess_dataset

        try:
            async_result = preprocess_dataset.apply_async(
                kwargs={
                    "task_run_id": new_task.id,
                    "dataset_version_id": preprocess_job.dataset_version_id,
                    "preprocess_job_id": new_job.id,
                    "preprocessing_config": preprocess_job.config_snapshot,
                },
                queue=settings.celery_preprocess_queue,
            )
        except Exception as exc:
            new_task.status = "failed"
            new_task.error_code = str(ERROR_CODES["INTERNAL_ERROR"].code)
            new_task.error_message = str(exc)
            new_task.finished_at = datetime.now(UTC)
            new_job.status = "failed"
            new_job.finished_at = new_task.finished_at
            await session.commit()
            raise BusinessException(
                code=ERROR_CODES["INTERNAL_ERROR"].code,
                message="failed to dispatch preprocess retry task",
                status_code=ERROR_CODES["INTERNAL_ERROR"].http_status,
            ) from exc
        new_task.celery_task_id = async_result.id
        new_task.status = "queued"
        new_job.status = "queued"
        self._append_task_log(
            session,
            task_run_id=new_task.id,
            level="info",
            message="task retried from failed/cancelled task",
            details={"source_task_id": old_task.id},
        )
        return new_task

    async def _retry_training(self, session: AsyncSession, old_task: TaskRun) -> TaskRun:
        training_job = (
            await session.execute(select(TrainingJob).where(TrainingJob.task_run_id == old_task.id))
        ).scalar_one_or_none()
        if training_job is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"training job for task {old_task.id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        new_task = TaskRun(
            task_type="training",
            business_type="training_job",
            queue_name=settings.celery_training_queue,
            status="created",
            progress=0.0,
            input_snapshot=old_task.input_snapshot,
            retry_count=old_task.retry_count + 1,
            requested_by=old_task.requested_by,
        )
        session.add(new_task)
        await session.flush()

        new_job = TrainingJob(
            dataset_version_id=training_job.dataset_version_id,
            task_run_id=new_task.id,
            model_type=training_job.model_type,
            train_config=training_job.train_config,
            runtime_config=training_job.runtime_config,
            status="created",
        )
        session.add(new_job)
        await session.flush()

        new_task.business_id = new_job.id
        await session.commit()

        from app.tasks import train_model

        try:
            async_result = train_model.apply_async(
                kwargs={"training_job_id": new_job.id},
                queue=settings.celery_training_queue,
            )
        except Exception as exc:
            new_task.status = "failed"
            new_task.error_code = str(ERROR_CODES["INTERNAL_ERROR"].code)
            new_task.error_message = str(exc)
            new_task.finished_at = datetime.now(UTC)
            new_job.status = "failed"
            new_job.finished_at = new_task.finished_at
            await session.commit()
            raise BusinessException(
                code=ERROR_CODES["INTERNAL_ERROR"].code,
                message="failed to dispatch training retry task",
                status_code=ERROR_CODES["INTERNAL_ERROR"].http_status,
            ) from exc
        new_task.celery_task_id = async_result.id
        new_task.status = "queued"
        new_job.status = "queued"
        self._append_task_log(
            session,
            task_run_id=new_task.id,
            level="info",
            message="task retried from failed/cancelled task",
            details={"source_task_id": old_task.id},
        )
        return new_task

    async def _retry_prediction(self, session: AsyncSession, old_task: TaskRun) -> TaskRun:
        prediction_job = (
            await session.execute(select(PredictionJob).where(PredictionJob.task_run_id == old_task.id))
        ).scalar_one_or_none()
        if prediction_job is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"prediction job for task {old_task.id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        new_task = TaskRun(
            task_type="prediction",
            business_type="prediction_job",
            queue_name=settings.celery_prediction_queue,
            status="created",
            progress=0.0,
            input_snapshot=old_task.input_snapshot,
            retry_count=old_task.retry_count + 1,
            requested_by=old_task.requested_by,
        )
        session.add(new_task)
        await session.flush()

        new_job = PredictionJob(
            model_version_id=prediction_job.model_version_id,
            dataset_version_id=prediction_job.dataset_version_id,
            task_run_id=new_task.id,
            input_file_uri=prediction_job.input_file_uri,
            predict_config=prediction_job.predict_config,
            status="created",
        )
        session.add(new_job)
        await session.flush()

        new_task.business_id = new_job.id
        await session.commit()

        from app.tasks import batch_predict

        try:
            async_result = batch_predict.apply_async(
                kwargs={"prediction_job_id": new_job.id},
                queue=settings.celery_prediction_queue,
            )
        except Exception as exc:
            new_task.status = "failed"
            new_task.error_code = str(ERROR_CODES["INTERNAL_ERROR"].code)
            new_task.error_message = str(exc)
            new_task.finished_at = datetime.now(UTC)
            new_job.status = "failed"
            new_job.finished_at = new_task.finished_at
            await session.commit()
            raise BusinessException(
                code=ERROR_CODES["INTERNAL_ERROR"].code,
                message="failed to dispatch prediction retry task",
                status_code=ERROR_CODES["INTERNAL_ERROR"].http_status,
            ) from exc
        new_task.celery_task_id = async_result.id
        new_task.status = "queued"
        new_job.status = "queued"
        self._append_task_log(
            session,
            task_run_id=new_task.id,
            level="info",
            message="task retried from failed/cancelled task",
            details={"source_task_id": old_task.id},
        )
        return new_task

    @staticmethod
    async def _update_business_status(session: AsyncSession, *, task: TaskRun, status: str) -> None:
        if task.task_type == "preprocess":
            target = None
            if task.business_id is not None:
                target = await session.get(PreprocessJob, task.business_id)
            # Backward compatibility: older preprocess tasks stored dataset_version_id
            # in business_id, so we fallback to lookup by task_run_id.
            if target is None:
                target = (
                    await session.execute(
                        select(PreprocessJob).where(PreprocessJob.task_run_id == task.id).limit(1)
                    )
                ).scalar_one_or_none()
            if target is not None:
                target.status = status
                if status == "cancelled":
                    target.finished_at = datetime.now(UTC)
        elif task.task_type == "training":
            target = await session.get(TrainingJob, task.business_id)
            if target is not None:
                target.status = status
                if status == "cancelled":
                    target.finished_at = datetime.now(UTC)
        elif task.task_type == "prediction":
            target = await session.get(PredictionJob, task.business_id)
            if target is not None:
                target.status = status
                if status == "cancelled":
                    target.finished_at = datetime.now(UTC)

    @staticmethod
    def _append_task_log(
        session: AsyncSession,
        *,
        task_run_id: int,
        level: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        session.add(
            TaskLog(
                task_run_id=task_run_id,
                level=level,
                message=message,
                details=details,
            )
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

    @staticmethod
    def _validate_task_type(task_type: str | None) -> None:
        if task_type is None:
            return
        if task_type in ALLOWED_TASK_TYPES:
            return

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="task_type must be one of preprocess/training/prediction",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            details={
                "field": "task_type",
                "allowed_values": sorted(ALLOWED_TASK_TYPES),
                "actual_value": task_type,
            },
        )

    @staticmethod
    def _validate_task_status(status: str | None) -> None:
        if status is None:
            return
        if status in ALLOWED_TASK_STATUSES:
            return

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="status must be one of created/queued/running/succeeded/failed/cancel_requested/cancelled",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            details={
                "field": "status",
                "allowed_values": sorted(ALLOWED_TASK_STATUSES),
                "actual_value": status,
            },
        )

    @staticmethod
    def _to_task_item(item: TaskRun) -> TaskListItem:
        return TaskListItem(
            task_id=item.id,
            task_type=item.task_type,
            business_type=item.business_type,
            business_id=item.business_id,
            status=item.status,
            progress=item.progress,
            queue_name=item.queue_name,
            retry_count=item.retry_count,
            created_at=item.created_at,
            started_at=item.started_at,
            finished_at=item.finished_at,
        )
