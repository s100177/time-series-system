"""Model service for managing models and metrics."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.error_handlers import BusinessException, ERROR_CODES
from app.models.audit_log import AuditLog
from app.models.model_metric import ModelMetric
from app.models.model_version import ModelVersion
from app.schemas.model import (
    ModelCatalogItem,
    ModelCreate,
    ModelMetricCreate,
    ModelMetricListResponse,
    ModelMetricRead,
    ModelRead,
    ModelVersionCompareRequest,
    ModelVersionCompareResponse,
    ModelVersionCompareItem,
    ModelComparisonBestModel,
    ModelComparisonSummary,
)
from app.services.store import InMemoryStore


ALLOWED_SPLIT_TYPES = frozenset({"train", "val", "test"})


@dataclass(slots=True)
class AuditContext:
    request_id: str
    user_id: int | None
    ip_address: str | None
    user_agent: str | None


class ModelService:
    """Service for managing models and model metrics."""

    async def list_supported_models(self) -> list[ModelCatalogItem]:
        return [
            ModelCatalogItem(
                model_type="informer",
                name="Informer",
                description="Long-sequence time-series forecasting baseline.",
                default_train_config={
                    "seq_len": 96,
                    "label_len": 48,
                    "pred_len": 24,
                    "batch_size": 32,
                    "epochs": 20,
                    "learning_rate": 0.0001,
                },
            ),
            ModelCatalogItem(
                model_type="autoformer",
                name="Autoformer",
                description="Decomposition-based forecasting model.",
                default_train_config={
                    "seq_len": 96,
                    "label_len": 48,
                    "pred_len": 24,
                    "batch_size": 32,
                    "epochs": 20,
                    "learning_rate": 0.0001,
                },
            ),
            ModelCatalogItem(
                model_type="transformer",
                name="Transformer",
                description="Vanilla Transformer baseline for forecasting.",
                default_train_config={
                    "seq_len": 96,
                    "label_len": 48,
                    "pred_len": 24,
                    "batch_size": 32,
                    "epochs": 20,
                    "learning_rate": 0.0001,
                },
            ),
        ]

    async def list_models(self) -> list[ModelRead]:
        return await InMemoryStore.list_models()

    async def create_model(self, payload: ModelCreate) -> ModelRead:
        supported = {item.model_type for item in await self.list_supported_models()}
        if payload.model_type not in supported:
            raise ValueError(f"unsupported model_type: {payload.model_type}")

        model = ModelRead(
            id=0,
            model_name=payload.model_name,
            model_type=payload.model_type,
            version_no=payload.version_no,
            status="registered",
            train_config=payload.train_config,
            created_at=InMemoryStore.now(),
        )
        return await InMemoryStore.add_model(model)

    async def get_model(self, model_id: int) -> ModelRead | None:
        return await InMemoryStore.get_model(model_id)

    # ModelMetric CRUD operations

    async def list_metrics(
        self,
        model_version_id: int,
        page: int = 1,
        page_size: int = 20,
        metric_name: str | None = None,
        split_type: str | None = None,
        session: AsyncSession | None = None,
    ) -> ModelMetricListResponse:
        """List model metrics with optional filters.

        Args:
            model_version_id: Model version ID to filter by
            page: Page number, starting from 1
            page_size: Number of rows per page
            metric_name: Optional metric name filter (e.g., "mse", "mae")
            split_type: Optional split type filter (train/val/test)
            session: Optional database session

        Returns:
            ModelMetricListResponse with filtered metrics
        """
        self._validate_split_type(split_type)
        close_session = False
        if session is None:
            session = AsyncSessionLocal()
            close_session = True

        try:
            stmt = select(ModelMetric).where(ModelMetric.model_version_id == model_version_id)

            if metric_name:
                stmt = stmt.where(ModelMetric.metric_name == metric_name)
            if split_type:
                stmt = stmt.where(ModelMetric.split_type == split_type)

            stmt = (
                stmt.order_by(ModelMetric.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )

            result = await session.execute(stmt)
            metrics = result.scalars().all()

            # Get total count
            count_stmt = select(func.count(ModelMetric.id)).where(
                ModelMetric.model_version_id == model_version_id
            )
            if metric_name:
                count_stmt = count_stmt.where(ModelMetric.metric_name == metric_name)
            if split_type:
                count_stmt = count_stmt.where(ModelMetric.split_type == split_type)

            total_result = await session.execute(count_stmt)
            total = total_result.scalar_one()

            return ModelMetricListResponse(
                metrics=[self._to_metric_read(m) for m in metrics],
                page=page,
                page_size=page_size,
                total=total,
            )
        finally:
            if close_session:
                await session.close()

    async def get_metric(
        self,
        metric_id: int,
        session: AsyncSession | None = None,
    ) -> ModelMetricRead | None:
        """Get a single model metric by ID.

        Args:
            metric_id: Metric ID
            session: Optional database session

        Returns:
            ModelMetricRead or None if not found
        """
        close_session = False
        if session is None:
            session = AsyncSessionLocal()
            close_session = True

        try:
            metric = await session.get(ModelMetric, metric_id)
            if metric is None:
                return None
            return self._to_metric_read(metric)
        finally:
            if close_session:
                await session.close()

    async def create_metric(
        self,
        model_version_id: int,
        metric_name: str,
        metric_value: float,
        split_type: str | None = None,
        epoch: int | None = None,
        labels: dict | None = None,
        audit: AuditContext | None = None,
        session: AsyncSession | None = None,
    ) -> ModelMetricRead:
        """Create a new model metric.

        Args:
            model_version_id: Model version ID
            metric_name: Metric name (e.g., "mse", "mae")
            metric_value: Metric value
            split_type: Optional split type (train/val/test)
            epoch: Optional epoch number
            labels: Optional additional labels/tags
            session: Optional database session

        Returns:
            ModelMetricRead for the created metric

        Raises:
            BusinessException: If model version not found
        """
        self._validate_split_type(split_type)
        close_session = False
        if session is None:
            session = AsyncSessionLocal()
            close_session = True

        try:
            # Verify model version exists
            model_version = await session.get(ModelVersion, model_version_id)
            if model_version is None:
                raise BusinessException(
                    code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                    message=f"model version {model_version_id} does not exist",
                    status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
                )

            metric = ModelMetric(
                model_version_id=model_version_id,
                metric_name=metric_name,
                metric_value=metric_value,
                split_type=split_type,
                epoch=epoch,
                labels=labels,
            )
            session.add(metric)
            await session.flush()
            if audit is not None:
                self._append_audit_log(
                    session,
                    audit=audit,
                    action="create_model_metric",
                    resource_type="model_version",
                    resource_id=str(model_version_id),
                    details={
                        "model_version_id": model_version_id,
                        "metric_name": metric_name,
                        "split_type": split_type,
                        "epoch": epoch,
                    },
                )
            await session.commit()
            await session.refresh(metric)

            return self._to_metric_read(metric)
        finally:
            if close_session:
                await session.close()

    async def bulk_create_metrics(
        self,
        model_version_id: int,
        metrics: list[ModelMetricCreate],
        audit: AuditContext | None = None,
        session: AsyncSession | None = None,
    ) -> ModelMetricListResponse:
        """Bulk create model metrics.

        Useful for recording training history with multiple metrics per epoch.

        Args:
            model_version_id: Model version ID
            metrics: List of ModelMetricCreate payloads
            session: Optional database session

        Returns:
            ModelMetricListResponse containing created metrics and total

        Raises:
            BusinessException: If model version not found
        """
        for index, metric in enumerate(metrics):
            self._validate_split_type(metric.split_type, index=index)

        close_session = False
        if session is None:
            session = AsyncSessionLocal()
            close_session = True

        try:
            if len(metrics) == 0 or len(metrics) > 100:
                raise BusinessException(
                    code=ERROR_CODES["VALIDATION_ERROR"].code,
                    message="bulk metrics payload size must be between 1 and 100",
                    status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
                    details={"min_items": 1, "max_items": 100, "actual_items": len(metrics)},
                )

            # Verify model version exists
            model_version = await session.get(ModelVersion, model_version_id)
            if model_version is None:
                raise BusinessException(
                    code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                    message=f"model version {model_version_id} does not exist",
                    status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
                )

            created_metrics = []
            for m in metrics:
                metric = ModelMetric(
                    model_version_id=model_version_id,
                    metric_name=m.metric_name,
                    metric_value=m.metric_value,
                    split_type=m.split_type,
                    epoch=m.epoch,
                    labels=m.labels,
                )
                session.add(metric)
                created_metrics.append(metric)

            await session.flush()
            if audit is not None:
                self._append_audit_log(
                    session,
                    audit=audit,
                    action="bulk_create_model_metrics",
                    resource_type="model_version",
                    resource_id=str(model_version_id),
                    details={
                        "model_version_id": model_version_id,
                        "metrics_count": len(metrics),
                    },
                )
            await session.commit()
            for m in created_metrics:
                await session.refresh(m)

            metric_reads = [self._to_metric_read(m) for m in created_metrics]
            return ModelMetricListResponse(
                metrics=metric_reads,
                page=1,
                page_size=len(metric_reads),
                total=len(metric_reads),
            )
        finally:
            if close_session:
                await session.close()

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

    async def compare_model_versions(
        self,
        payload: ModelVersionCompareRequest,
        session: AsyncSession | None = None,
    ) -> ModelVersionCompareResponse:
        """Compare multiple model versions by their metrics.

        Args:
            payload: Comparison request with model version IDs and optional filters
            session: Optional database session

        Returns:
            ModelVersionCompareResponse with ranked models and best model identification

        Raises:
            BusinessException: If model versions not found or not ready
        """
        close_session = False
        if session is None:
            session = AsyncSessionLocal()
            close_session = True

        try:
            model_version_ids = payload.model_version_ids

            # Fetch all model versions
            stmt = select(ModelVersion).where(ModelVersion.id.in_(model_version_ids))
            result = await session.execute(stmt)
            versions = result.scalars().all()

            # Validate all versions exist
            found_ids = {v.id for v in versions}
            missing_ids = set(model_version_ids) - found_ids
            if missing_ids:
                raise BusinessException(
                    code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                    message=f"model versions not found: {sorted(missing_ids)}",
                    status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
                    details={"missing_ids": sorted(missing_ids)},
                )

            # Validate all versions are ready
            not_ready = [v for v in versions if v.status != "ready"]
            if not_ready:
                raise BusinessException(
                    code=ERROR_CODES["MODEL_VERSION_NOT_READY"].code,
                    message=f"model versions not ready: {[v.id for v in not_ready]}",
                    status_code=ERROR_CODES["MODEL_VERSION_NOT_READY"].http_status,
                    details={"not_ready_ids": [v.id for v in not_ready]},
                )

            # Fetch metrics for all versions
            metric_stmt = (
                select(ModelMetric)
                .where(
                    ModelMetric.model_version_id.in_(model_version_ids),
                    ModelMetric.split_type == payload.split_type,
                )
                .order_by(ModelMetric.created_at.desc())
            )
            if payload.metric_names:
                metric_stmt = metric_stmt.where(ModelMetric.metric_name.in_(payload.metric_names))

            metric_result = await session.execute(metric_stmt)
            all_metrics = metric_result.scalars().all()

            # Group metrics by model version
            metrics_by_version: dict[int, list[ModelMetric]] = {}
            for m in all_metrics:
                if m.model_version_id not in metrics_by_version:
                    metrics_by_version[m.model_version_id] = []
                metrics_by_version[m.model_version_id].append(m)

            # Build comparison items
            comparison_items: list[ModelVersionCompareItem] = []
            for v in versions:
                version_metrics = metrics_by_version.get(v.id, [])
                # Get latest metric for each metric_name (already ordered by created_at desc)
                latest_metrics: dict[str, ModelMetric] = {}
                for m in version_metrics:
                    if m.metric_name not in latest_metrics:
                        latest_metrics[m.metric_name] = m

                # Build metrics dict
                target_metrics = payload.metric_names or list(latest_metrics.keys())
                metrics_dict: dict[str, float | None] = {}
                for name in target_metrics:
                    metrics_dict[name] = latest_metrics.get(name, {}).metric_value if name in latest_metrics else None

                comparison_items.append(
                    ModelVersionCompareItem(
                        model_version_id=v.id,
                        model_name=v.model_name,
                        model_type=v.model_type,
                        version_no=v.version_no,
                        metrics=metrics_dict,
                    )
                )

            # Determine primary metric for ranking (prefer MSE, then MAE, then first available)
            primary_metric = None
            for candidate in ["MSE", "MAE", "MAPE"]:
                if payload.metric_names is None or candidate in payload.metric_names:
                    if any(item.metrics.get(candidate) is not None for item in comparison_items):
                        primary_metric = candidate
                        break

            if primary_metric is None and comparison_items and comparison_items[0].metrics:
                primary_metric = next(iter(comparison_items[0].metrics.keys()))

            # Rank models (lower is better for error metrics)
            def get_ranking_value(item: ModelVersionCompareItem) -> float:
                val = item.metrics.get(primary_metric)
                return val if val is not None else float("inf")

            sorted_items = sorted(comparison_items, key=get_ranking_value)
            for rank, item in enumerate(sorted_items, start=1):
                item.rank = rank

            # Identify best model
            best_item = sorted_items[0] if sorted_items else None
            best_model = None
            if best_item and best_item.metrics.get(primary_metric) is not None:
                best_model = ModelComparisonBestModel(
                    model_version_id=best_item.model_version_id,
                    model_name=best_item.model_name,
                    primary_metric=primary_metric,
                    primary_value=best_item.metrics[primary_metric],
                )

            return ModelVersionCompareResponse(
                models=sorted_items,
                best_model=best_model,
                comparison_summary=ModelComparisonSummary(
                    metric_count=len(target_metrics),
                    model_count=len(versions),
                    split_type=payload.split_type,
                    primary_metric=primary_metric or "N/A",
                ),
            )
        finally:
            if close_session:
                await session.close()

    @staticmethod
    def _validate_split_type(split_type: str | None, *, index: int | None = None) -> None:
        if split_type is None:
            return
        if split_type in ALLOWED_SPLIT_TYPES:
            return

        details: dict[str, Any] = {
            "field": "split_type",
            "allowed_values": sorted(ALLOWED_SPLIT_TYPES),
            "actual_value": split_type,
        }
        if index is not None:
            details["index"] = index

        raise BusinessException(
            code=ERROR_CODES["VALIDATION_ERROR"].code,
            message="split_type must be one of train/val/test",
            status_code=ERROR_CODES["VALIDATION_ERROR"].http_status,
            details=details,
        )

    @staticmethod
    def _to_metric_read(metric: ModelMetric) -> ModelMetricRead:
        """Convert ModelMetric model to ModelMetricRead schema."""
        return ModelMetricRead(
            id=metric.id,
            model_version_id=metric.model_version_id,
            metric_name=metric.metric_name,
            metric_value=metric.metric_value,
            split_type=metric.split_type,
            epoch=metric.epoch,
            labels=metric.labels,
            created_at=metric.created_at,
        )
