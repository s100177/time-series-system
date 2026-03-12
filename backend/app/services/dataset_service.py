from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import UploadFile
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.error_handlers import BusinessException, ERROR_CODES
from app.models.audit_log import AuditLog
from app.models.data_quality_report import DataQualityReport
from app.models.dataset import Dataset
from app.models.dataset_version import DatasetVersion
from app.models.preprocess_job import PreprocessJob
from app.models.task_run import TaskRun
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import (
    DataQualityReportCreate,
    DataQualityReportListResponse,
    DataQualityReportRead,
    DatasetListItem,
    DatasetPreviewResponse,
    DatasetQualityReportResponse,
    DatasetRead,
    DatasetUploadMetadata,
    DatasetVersionRead,
    PreprocessConfigRequest,
    PreprocessTaskResponse,
)


settings = get_settings()
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}
MAX_UPLOAD_BYTES = 1024 * 1024 * 1024  # 1GB
ALLOWED_REPORT_TYPES = frozenset({"completeness", "uniqueness", "freshness", "accuracy"})
ALLOWED_DATASET_VERSION_STATUSES = frozenset({"uploaded", "processing", "ready", "failed", "archived"})


@dataclass(slots=True)
class AuditContext:
    request_id: str
    user_id: int | None
    ip_address: str | None
    user_agent: str | None


class DatasetService:
    async def create_dataset_with_file(
        self,
        session: AsyncSession,
        *,
        file: UploadFile,
        metadata: DatasetUploadMetadata,
        audit: AuditContext | None = None,
    ) -> DatasetVersion:
        filename = Path(file.filename or "").name
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise BusinessException(
                code=ERROR_CODES["VALIDATION_ERROR"].code,
                message="only .csv/.xlsx/.xls files are supported",
                status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            )

        dataset = Dataset(
            name=metadata.name,
            description=metadata.description,
            owner_id=audit.user_id if audit else None,
            status="active",
        )
        session.add(dataset)
        await session.flush()

        version = DatasetVersion(
            dataset_id=dataset.id,
            version_no=1,
            source_type="upload",
            time_column=metadata.time_column,
            target_columns=metadata.target_columns,
            frequency=metadata.frequency,
            status="uploaded",
            schema_snapshot={
                "filename": filename,
                "content_type": file.content_type,
            },
            created_by=audit.user_id if audit else None,
        )
        session.add(version)
        await session.flush()

        output_dir = settings.raw_data_root / str(dataset.id) / str(version.version_no)
        output_dir.mkdir(parents=True, exist_ok=True)
        raw_file_path = output_dir / filename
        size = await self._save_upload_file(file=file, output_path=raw_file_path)

        version.raw_file_uri = str(raw_file_path)
        version.schema_snapshot = {
            **(version.schema_snapshot or {}),
            "size_bytes": size,
            "time_column": metadata.time_column,
            "target_columns": metadata.target_columns,
            "frequency": metadata.frequency,
        }
        dataset.current_version_id = version.id

        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="upload_dataset",
                resource_type="dataset_version",
                resource_id=str(version.id),
                details={
                    "dataset_id": dataset.id,
                    "dataset_version_id": version.id,
                    "name": metadata.name,
                    "file_name": filename,
                    "size_bytes": size,
                },
            )

        await session.commit()
        await session.refresh(version)
        return version

    async def list_datasets(
        self,
        session: AsyncSession,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        status: str | None = None,
    ) -> PaginatedResponse[DatasetListItem]:
        self._validate_dataset_status(status)
        base_stmt: Select[tuple[Dataset]] = select(Dataset).options(selectinload(Dataset.current_version))
        count_stmt = select(func.count(Dataset.id))

        if status:
            base_stmt = base_stmt.join(DatasetVersion, Dataset.current_version_id == DatasetVersion.id)
            count_stmt = count_stmt.join(DatasetVersion, Dataset.current_version_id == DatasetVersion.id)

        filters = []
        if keyword:
            pattern = f"%{keyword.strip()}%"
            filters.append(or_(Dataset.name.ilike(pattern), Dataset.description.ilike(pattern)))
        if status:
            filters.append(DatasetVersion.status == status)
        if filters:
            base_stmt = base_stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        total = (await session.execute(count_stmt)).scalar_one()
        offset = (page - 1) * page_size
        rows = await session.execute(
            base_stmt.order_by(Dataset.created_at.desc()).offset(offset).limit(page_size)
        )
        items = [self._to_dataset_list_item(item) for item in rows.scalars().all()]
        return PaginatedResponse[DatasetListItem](items=items, page=page, page_size=page_size, total=total)

    async def get_dataset(self, session: AsyncSession | int, dataset_id: int | None = None) -> DatasetRead | None:
        # Backward-compatible call style: get_dataset(dataset_id)
        if isinstance(session, int) and dataset_id is None:
            lookup_id = session
            async with AsyncSessionLocal() as standalone_session:
                try:
                    return await self.get_dataset(standalone_session, lookup_id)
                except BusinessException:
                    return None

        if dataset_id is None:
            raise ValueError("dataset_id is required")
        assert not isinstance(session, int)
        row = await session.execute(
            select(Dataset)
            .options(selectinload(Dataset.versions))
            .where(Dataset.id == dataset_id)
        )
        dataset = row.scalar_one_or_none()
        if dataset is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"dataset {dataset_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        versions = sorted(dataset.versions, key=lambda item: item.version_no, reverse=True)
        return DatasetRead(
            id=dataset.id,
            name=dataset.name,
            description=dataset.description,
            status=dataset.status,
            owner_id=dataset.owner_id,
            current_version_id=dataset.current_version_id,
            created_at=dataset.created_at,
            updated_at=dataset.updated_at,
            versions=[self._to_dataset_version_read(item) for item in versions],
        )

    async def get_preview(
        self,
        session: AsyncSession,
        dataset_id: int,
        *,
        rows: int = 100,
    ) -> DatasetPreviewResponse:
        row = await session.execute(
            select(Dataset)
            .options(selectinload(Dataset.current_version), selectinload(Dataset.versions))
            .where(Dataset.id == dataset_id)
        )
        dataset = row.scalar_one_or_none()
        if dataset is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"dataset {dataset_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )
        version = dataset.current_version
        if version is None and dataset.versions:
            version = max(dataset.versions, key=lambda item: item.version_no)
        if version is None or not version.raw_file_uri:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message="dataset file does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
                details={"dataset_id": dataset_id},
            )

        frame = self._read_frame(Path(version.raw_file_uri))
        preview = frame.head(rows).copy()
        preview = preview.where(pd.notnull(preview), None)
        records = preview.to_dict(orient="records")
        return DatasetPreviewResponse(
            dataset_id=dataset.id,
            dataset_version_id=version.id,
            columns=frame.columns.tolist(),
            rows=records,
            preview_count=len(records),
            row_count=int(len(frame)),
        )

    async def get_dataset_version(self, session: AsyncSession, version_id: int) -> DatasetVersionRead:
        version = await session.get(DatasetVersion, version_id)
        if version is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"dataset version {version_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )
        return self._to_dataset_version_read(version)

    async def trigger_preprocess(
        self,
        session: AsyncSession,
        *,
        version_id: int,
        config: PreprocessConfigRequest,
        audit: AuditContext | None = None,
    ) -> PreprocessTaskResponse:
        version = await session.get(DatasetVersion, version_id)
        if version is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"dataset version {version_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        active_statuses = ("created", "queued", "running", "cancel_requested")
        active_task_stmt = (
            select(TaskRun.id)
            .join(PreprocessJob, PreprocessJob.task_run_id == TaskRun.id)
            .where(
                PreprocessJob.dataset_version_id == version_id,
                TaskRun.status.in_(active_statuses),
            )
            .limit(1)
        )
        active_task_run_id = (await session.execute(active_task_stmt)).scalar_one_or_none()
        if active_task_run_id is not None:
            raise BusinessException(
                code=ERROR_CODES["PREPROCESS_TASK_ACTIVE"].code,
                message=ERROR_CODES["PREPROCESS_TASK_ACTIVE"].message,
                status_code=ERROR_CODES["PREPROCESS_TASK_ACTIVE"].http_status,
                details={
                    "dataset_version_id": version_id,
                    "active_task_run_id": int(active_task_run_id),
                    "active_statuses": list(active_statuses),
                },
            )

        task_run = TaskRun(
            task_type="preprocess",
            business_type="preprocess_job",
            business_id=None,
            queue_name=settings.celery_preprocess_queue,
            status="created",
            progress=0.0,
            input_snapshot=config.model_dump(),
            requested_by=audit.user_id if audit else None,
        )
        session.add(task_run)
        await session.flush()

        preprocess_job = PreprocessJob(
            dataset_version_id=version_id,
            task_run_id=task_run.id,
            config_snapshot=config.model_dump(),
            status="created",
        )
        session.add(preprocess_job)
        await session.flush()
        task_run.business_id = preprocess_job.id

        version.status = "processing"
        version.preprocess_snapshot = config.model_dump()

        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="create_preprocess_task",
                resource_type="dataset_version",
                resource_id=str(version_id),
                details={
                    "dataset_version_id": version_id,
                    "task_run_id": task_run.id,
                    "config": config.model_dump(),
                },
            )

        await session.commit()

        try:
            from app.tasks import preprocess_dataset

            async_result = preprocess_dataset.apply_async(
                kwargs={
                    "task_run_id": task_run.id,
                    "dataset_version_id": version_id,
                    "preprocess_job_id": preprocess_job.id,
                    "preprocessing_config": config.model_dump(),
                },
                queue=settings.celery_preprocess_queue,
            )
            task_run.celery_task_id = async_result.id
            task_run.status = "queued"
            preprocess_job.status = "queued"
            await session.commit()
        except Exception as exc:
            task_run.status = "failed"
            task_run.error_code = "90001"
            task_run.error_message = str(exc)
            preprocess_job.status = "failed"
            version.status = "failed"
            await session.commit()
            raise

        return PreprocessTaskResponse(task_id=task_run.id, status=task_run.status)

    async def get_quality_report(
        self,
        session: AsyncSession,
        *,
        version_id: int,
    ) -> DatasetQualityReportResponse:
        """Get quality report for a dataset version.

        First tries to get from DataQualityReport table (new), falls back to
        PreprocessJob.output_summary (legacy) for backward compatibility.

        Args:
            session: Database session
            version_id: Dataset version ID

        Returns:
            DatasetQualityReportResponse

        Raises:
            BusinessException: If no quality report found
        """
        version = await session.get(DatasetVersion, version_id)
        if version is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"dataset version {version_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        # Try new DataQualityReport table first
        row = await session.execute(
            select(DataQualityReport)
            .where(DataQualityReport.dataset_version_id == version_id)
            .order_by(DataQualityReport.created_at.desc())
            .limit(1)
        )
        report = row.scalar_one_or_none()

        if report is not None:
            # Return from new table
            return DatasetQualityReportResponse(
                dataset_version_id=version_id,
                report=report.metrics,
                generated_at=report.created_at,
            )

        # Fallback to legacy PreprocessJob.output_summary
        row = await session.execute(
            select(PreprocessJob)
            .where(PreprocessJob.dataset_version_id == version_id)
            .order_by(PreprocessJob.created_at.desc())
            .limit(1)
        )
        job = row.scalar_one_or_none()
        if job is None or job.output_summary is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"quality report for dataset version {version_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
            )

        return DatasetQualityReportResponse(
            dataset_version_id=version_id,
            report=job.output_summary,
            generated_at=job.finished_at,
        )

    # DataQualityReport CRUD operations

    async def list_quality_reports(
        self,
        dataset_version_id: int,
        page: int = 1,
        page_size: int = 20,
        report_type: str | None = None,
        session: AsyncSession | None = None,
    ) -> DataQualityReportListResponse:
        """List data quality reports with optional filters.

        Args:
            dataset_version_id: Dataset version ID to filter by
            page: Page number, starting from 1
            page_size: Number of rows per page
            report_type: Optional report type filter (completeness/uniqueness/freshness/accuracy)
            session: Optional database session

        Returns:
            DataQualityReportListResponse with filtered reports
        """
        self._validate_report_type(report_type)
        close_session = False
        if session is None:
            session = AsyncSessionLocal()
            close_session = True

        try:
            stmt = select(DataQualityReport).where(
                DataQualityReport.dataset_version_id == dataset_version_id
            )

            if report_type:
                stmt = stmt.where(DataQualityReport.report_type == report_type)

            stmt = (
                stmt.order_by(DataQualityReport.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )

            result = await session.execute(stmt)
            reports = result.scalars().all()

            # Get total count
            count_stmt = select(func.count(DataQualityReport.id)).where(
                DataQualityReport.dataset_version_id == dataset_version_id
            )
            if report_type:
                count_stmt = count_stmt.where(DataQualityReport.report_type == report_type)

            total_result = await session.execute(count_stmt)
            total = total_result.scalar_one()

            return DataQualityReportListResponse(
                reports=[self._to_quality_report_read(r) for r in reports],
                page=page,
                page_size=page_size,
                total=total,
            )
        finally:
            if close_session:
                await session.close()

    async def get_quality_report_by_id(
        self,
        report_id: int,
        session: AsyncSession | None = None,
    ) -> DataQualityReportRead | None:
        """Get a single data quality report by ID.

        Args:
            report_id: Report ID
            session: Optional database session

        Returns:
            DataQualityReportRead or None if not found
        """
        close_session = False
        if session is None:
            session = AsyncSessionLocal()
            close_session = True

        try:
            report = await session.get(DataQualityReport, report_id)
            if report is None:
                return None
            return self._to_quality_report_read(report)
        finally:
            if close_session:
                await session.close()

    async def create_quality_report(
        self,
        dataset_version_id: int,
        report_type: str,
        metrics: dict,
        overall_score: float | None = None,
        issues: dict | None = None,
        recommendations: dict | None = None,
        row_count: int | None = None,
        analyzed_columns: list[str] | None = None,
        audit: AuditContext | None = None,
        session: AsyncSession | None = None,
    ) -> DataQualityReportRead:
        """Create a new data quality report.

        Args:
            dataset_version_id: Dataset version ID
            report_type: Report type (completeness/uniqueness/freshness/accuracy)
            metrics: Detailed quality metrics dict
            overall_score: Optional overall quality score (0-1)
            issues: Optional detected issues dict
            recommendations: Optional suggested fixes dict
            row_count: Optional total rows analyzed
            analyzed_columns: Optional columns included in analysis
            session: Optional database session

        Returns:
            DataQualityReportRead for the created report

        Raises:
            BusinessException: If dataset version not found
        """
        self._validate_report_type(report_type)
        close_session = False
        if session is None:
            session = AsyncSessionLocal()
            close_session = True

        try:
            # Verify dataset version exists
            version = await session.get(DatasetVersion, dataset_version_id)
            if version is None:
                raise BusinessException(
                    code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                    message=f"dataset version {dataset_version_id} does not exist",
                    status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
                )

            report = DataQualityReport(
                dataset_version_id=dataset_version_id,
                report_type=report_type,
                overall_score=overall_score,
                metrics=metrics,
                issues=issues,
                recommendations=recommendations,
                row_count=row_count,
                analyzed_columns=analyzed_columns,
            )
            session.add(report)
            await session.flush()
            if audit is not None:
                self._append_audit_log(
                    session,
                    audit=audit,
                    action="create_data_quality_report",
                    resource_type="dataset_version",
                    resource_id=str(dataset_version_id),
                    details={
                        "dataset_version_id": dataset_version_id,
                        "report_type": report_type,
                        "row_count": row_count,
                    },
                )
            await session.commit()
            await session.refresh(report)

            return self._to_quality_report_read(report)
        finally:
            if close_session:
                await session.close()

    @staticmethod
    def _to_quality_report_read(report: DataQualityReport) -> DataQualityReportRead:
        """Convert DataQualityReport model to DataQualityReportRead schema."""
        return DataQualityReportRead(
            id=report.id,
            dataset_version_id=report.dataset_version_id,
            report_type=report.report_type,
            overall_score=report.overall_score,
            metrics=report.metrics,
            issues=report.issues,
            recommendations=report.recommendations,
            row_count=report.row_count,
            analyzed_columns=report.analyzed_columns,
            created_at=report.created_at,
        )

    @staticmethod
    async def _save_upload_file(file: UploadFile, output_path: Path) -> int:
        written = 0
        with output_path.open("wb") as target:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > MAX_UPLOAD_BYTES:
                    target.close()
                    output_path.unlink(missing_ok=True)
                    raise BusinessException(
                        code=ERROR_CODES["VALIDATION_ERROR"].code,
                        message="file size exceeds 1GB limit",
                        status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
                    )
                target.write(chunk)
        await file.seek(0)
        return written

    @staticmethod
    def _read_frame(path: Path) -> pd.DataFrame:
        suffix = path.suffix.lower()
        try:
            if suffix == ".csv":
                return pd.read_csv(path)
            if suffix in {".xlsx", ".xls"}:
                return pd.read_excel(path)
        except Exception as exc:
            raise BusinessException(
                code=ERROR_CODES["INTERNAL_ERROR"].code,
                message=f"failed to parse dataset file: {path.name}",
                status_code=ERROR_CODES["INTERNAL_ERROR"].http_status,
            ) from exc

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="unsupported dataset file extension",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
        )

    @staticmethod
    def _append_audit_log(
        session: AsyncSession,
        *,
        audit: AuditContext,
        action: str,
        resource_type: str,
        resource_id: str | None,
        details: dict[str, Any] | None,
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
    def _validate_report_type(report_type: str | None) -> None:
        if report_type is None:
            return
        if report_type in ALLOWED_REPORT_TYPES:
            return

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="report_type must be one of completeness/uniqueness/freshness/accuracy",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            details={
                "field": "report_type",
                "allowed_values": sorted(ALLOWED_REPORT_TYPES),
                "actual_value": report_type,
            },
        )

    @staticmethod
    def _validate_dataset_status(status: str | None) -> None:
        if status is None:
            return
        if status in ALLOWED_DATASET_VERSION_STATUSES:
            return

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="status must be one of uploaded/processing/ready/failed/archived",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            details={
                "field": "status",
                "allowed_values": sorted(ALLOWED_DATASET_VERSION_STATUSES),
                "actual_value": status,
            },
        )

    @staticmethod
    def _to_dataset_list_item(dataset: Dataset) -> DatasetListItem:
        current_version = getattr(dataset, "current_version", None)
        status = current_version.status if current_version is not None else dataset.status
        return DatasetListItem(
            id=dataset.id,
            name=dataset.name,
            description=dataset.description,
            status=status,
            owner_id=dataset.owner_id,
            current_version_id=dataset.current_version_id,
            created_at=dataset.created_at,
            updated_at=dataset.updated_at,
        )

    def _to_dataset_version_read(self, version: DatasetVersion) -> DatasetVersionRead:
        return DatasetVersionRead(
            id=version.id,
            dataset_id=version.dataset_id,
            version_no=version.version_no,
            source_type=version.source_type,
            raw_file_uri=version.raw_file_uri,
            processed_file_uri=version.processed_file_uri,
            time_column=version.time_column,
            target_columns=list(version.target_columns),
            feature_columns=list(version.feature_columns) if version.feature_columns else None,
            frequency=version.frequency,
            row_count=version.row_count,
            status=version.status,
            schema_snapshot=version.schema_snapshot or {},
            preprocess_snapshot=version.preprocess_snapshot,
            created_by=version.created_by,
            created_at=version.created_at,
            updated_at=version.updated_at,
        )
