"""Model service for managing models and metrics."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.error_handlers import BusinessException, ERROR_CODES
from app.models.model_metric import ModelMetric
from app.models.model_version import ModelVersion
from app.schemas.model import (
    ModelCatalogItem,
    ModelCreate,
    ModelMetricCreate,
    ModelMetricListResponse,
    ModelMetricRead,
    ModelRead,
)
from app.services.store import InMemoryStore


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
        metric_name: str | None = None,
        split_type: str | None = None,
        session: AsyncSession | None = None,
    ) -> ModelMetricListResponse:
        """List model metrics with optional filters.

        Args:
            model_version_id: Model version ID to filter by
            metric_name: Optional metric name filter (e.g., "mse", "mae")
            split_type: Optional split type filter (train/val/test)
            session: Optional database session

        Returns:
            ModelMetricListResponse with filtered metrics
        """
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

            stmt = stmt.order_by(ModelMetric.created_at.desc())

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
            await session.refresh(metric)

            return self._to_metric_read(metric)
        finally:
            if close_session:
                await session.close()

    async def bulk_create_metrics(
        self,
        model_version_id: int,
        metrics: list[ModelMetricCreate],
        session: AsyncSession | None = None,
    ) -> list[ModelMetricRead]:
        """Bulk create model metrics.

        Useful for recording training history with multiple metrics per epoch.

        Args:
            model_version_id: Model version ID
            metrics: List of ModelMetricCreate payloads
            session: Optional database session

        Returns:
            List of ModelMetricRead for created metrics

        Raises:
            BusinessException: If model version not found
        """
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
            for m in created_metrics:
                await session.refresh(m)

            return [self._to_metric_read(m) for m in created_metrics]
        finally:
            if close_session:
                await session.close()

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
