from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.error_handlers import BusinessException, ERROR_CODES
from app.models.audit_log import AuditLog
from app.models.preprocess_pipeline import PreprocessPipeline
from app.models.users import User
from app.schemas.dataset import PreprocessConfigRequest
from app.schemas.pipeline import (
    PreprocessPipelineListItem,
    PreprocessPipelineListResponse,
    PreprocessPipelineRead,
)


class PreprocessPipelineService:
    """Service for managing preprocess pipelines."""

    async def create_pipeline(
        self,
        session: AsyncSession,
        *,
        name: str,
        config: PreprocessConfigRequest,
        description: str | None = None,
        owner_id: int | None = None,
        audit: Any | None = None,
    ) -> PreprocessPipeline:
        """Create a new preprocess pipeline."""
        # Check for duplicate name within active pipelines
        stmt = select(PreprocessPipeline).where(
            PreprocessPipeline.name == name,
            PreprocessPipeline.is_active == True,
            PreprocessPipeline.owner_id == owner_id,
        )
        existing = (await session.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_ALREADY_EXISTS"].code,
                message=f"pipeline with name '{name}' already exists",
                status_code=ERROR_CODES["RESOURCE_ALREADY_EXISTS"].http_status,
                details={"name": name, "owner_id": owner_id},
            )

        # Wrap scalar fill_value in dict for consistent JSONB storage
        fill_value = config.fill_value
        if fill_value is not None and not isinstance(fill_value, dict):
            fill_value = {"value": fill_value}
        
        pipeline = PreprocessPipeline(
            name=name,
            description=description,
            owner_id=owner_id,
            missing_value_strategy=config.missing_value_strategy,
            scaling_strategy=config.scaling_strategy,
            outlier_strategy=config.outlier_strategy,
            outlier_threshold=float(config.outlier_threshold),
            drop_outliers=config.drop_outliers,
            fill_value=fill_value,
            window_size=config.window_size,
            horizon=config.horizon,
            feature_columns=config.feature_columns if config.feature_columns else None,
        )
        session.add(pipeline)
        await session.flush()

        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="create_preprocess_pipeline",
                resource_type="preprocess_pipeline",
                resource_id=str(pipeline.id),
                details={
                    "pipeline_id": pipeline.id,
                    "name": name,
                    "config": config.model_dump(),
                },
            )

        return pipeline

    async def get_pipeline(
        self,
        session: AsyncSession,
        pipeline_id: int,
    ) -> PreprocessPipeline:
        """Get a pipeline by ID."""
        pipeline = await session.get(PreprocessPipeline, pipeline_id)
        if pipeline is None:
            raise BusinessException(
                code=ERROR_CODES["RESOURCE_NOT_FOUND"].code,
                message=f"preprocess pipeline {pipeline_id} does not exist",
                status_code=ERROR_CODES["RESOURCE_NOT_FOUND"].http_status,
                details={"pipeline_id": pipeline_id},
            )
        return pipeline

    async def list_pipelines(
        self,
        session: AsyncSession,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        owner_id: int | None = None,
        include_inactive: bool = False,
    ) -> PreprocessPipelineListResponse:
        """List pipelines with pagination and filtering."""
        # Build base query
        stmt = select(PreprocessPipeline)
        
        # Apply filters
        where_clauses = []
        if owner_id is not None:
            where_clauses.append(PreprocessPipeline.owner_id == owner_id)
        if not include_inactive:
            where_clauses.append(PreprocessPipeline.is_active == True)
        if keyword is not None:
            keyword_filter = f"%{keyword}%"
            where_clauses.append(
                or_(
                    PreprocessPipeline.name.ilike(keyword_filter),
                    PreprocessPipeline.description.ilike(keyword_filter),
                )
            )
        
        if where_clauses:
            stmt = stmt.where(*where_clauses)
        
        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await session.execute(count_stmt)).scalar_one()
        
        # Apply pagination
        stmt = stmt.order_by(PreprocessPipeline.usage_count.desc(), PreprocessPipeline.created_at.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        
        # Execute
        result = await session.execute(stmt)
        pipelines = result.scalars().all()
        
        # Build response
        items = [
            PreprocessPipelineListItem(
                id=p.id,
                name=p.name,
                description=p.description,
                owner_id=p.owner_id,
                usage_count=p.usage_count,
                last_used_at=p.last_used_at,
                is_active=p.is_active,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
            for p in pipelines
        ]
        
        return PreprocessPipelineListResponse(
            items=items,
            page=page,
            page_size=page_size,
            total=total,
        )

    async def update_pipeline(
        self,
        session: AsyncSession,
        pipeline_id: int,
        *,
        name: str | None = None,
        description: str | None = None,
        config: PreprocessConfigRequest | None = None,
        is_active: bool | None = None,
        audit: Any | None = None,
    ) -> PreprocessPipeline:
        """Update a pipeline."""
        pipeline = await self.get_pipeline(session, pipeline_id)
        
        update_data: dict[str, Any] = {}
        if name is not None:
            # Check for duplicate name
            if name != pipeline.name:
                duplicate_stmt = select(PreprocessPipeline).where(
                    PreprocessPipeline.name == name,
                    PreprocessPipeline.is_active == True,
                    PreprocessPipeline.owner_id == pipeline.owner_id,
                    PreprocessPipeline.id != pipeline_id,
                )
                duplicate = (await session.execute(duplicate_stmt)).scalar_one_or_none()
                if duplicate is not None:
                    raise BusinessException(
                        code=ERROR_CODES["RESOURCE_ALREADY_EXISTS"].code,
                        message=f"pipeline with name '{name}' already exists",
                        status_code=ERROR_CODES["RESOURCE_ALREADY_EXISTS"].http_status,
                        details={"name": name},
                    )
            update_data["name"] = name
        
        if description is not None:
            update_data["description"] = description
        
        if is_active is not None:
            update_data["is_active"] = is_active
        
        if config is not None:
            # Wrap scalar fill_value in dict for consistent JSONB storage
            fill_value = config.fill_value
            if fill_value is not None and not isinstance(fill_value, dict):
                fill_value = {"value": fill_value}
            
            update_data.update({
                "missing_value_strategy": config.missing_value_strategy,
                "scaling_strategy": config.scaling_strategy,
                "outlier_strategy": config.outlier_strategy,
                "outlier_threshold": float(config.outlier_threshold),
                "drop_outliers": config.drop_outliers,
                "fill_value": fill_value,
                "window_size": config.window_size,
                "horizon": config.horizon,
                "feature_columns": config.feature_columns if config.feature_columns else None,
            })
        
        # Apply updates
        for key, value in update_data.items():
            setattr(pipeline, key, value)
        
        await session.flush()
        
        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="update_preprocess_pipeline",
                resource_type="preprocess_pipeline",
                resource_id=str(pipeline_id),
                details={
                    "pipeline_id": pipeline_id,
                    "updates": update_data,
                },
            )
        
        return pipeline

    async def delete_pipeline(
        self,
        session: AsyncSession,
        pipeline_id: int,
        *,
        audit: Any | None = None,
    ) -> None:
        """Delete a pipeline (soft delete by setting is_active=False)."""
        pipeline = await self.get_pipeline(session, pipeline_id)
        pipeline.is_active = False
        await session.flush()
        
        if audit is not None:
            self._append_audit_log(
                session,
                audit=audit,
                action="delete_preprocess_pipeline",
                resource_type="preprocess_pipeline",
                resource_id=str(pipeline_id),
                details={"pipeline_id": pipeline_id},
            )

    async def increment_usage(
        self,
        session: AsyncSession,
        pipeline_id: int,
    ) -> None:
        """Increment pipeline usage count and update last_used_at."""
        from sqlalchemy import update
        from datetime import datetime, timezone
        
        stmt = update(PreprocessPipeline).where(
            PreprocessPipeline.id == pipeline_id
        ).values(
            usage_count=PreprocessPipeline.usage_count + 1,
            last_used_at=datetime.now(timezone.utc),
        )
        await session.execute(stmt)

    def to_config_request(self, pipeline: PreprocessPipeline) -> PreprocessConfigRequest:
        """Convert a pipeline to a PreprocessConfigRequest."""
        # Extract scalar fill_value from dict storage if needed
        fill_value = pipeline.fill_value
        if isinstance(fill_value, dict) and "value" in fill_value:
            fill_value = fill_value["value"]
        
        return PreprocessConfigRequest(
            missing_value_strategy=pipeline.missing_value_strategy,
            scaling_strategy=pipeline.scaling_strategy,
            outlier_strategy=pipeline.outlier_strategy,
            outlier_threshold=pipeline.outlier_threshold,
            drop_outliers=pipeline.drop_outliers,
            fill_value=fill_value,
            window_size=pipeline.window_size,
            horizon=pipeline.horizon,
            feature_columns=pipeline.feature_columns or [],
        )

    def _append_audit_log(
        self,
        session: AsyncSession,
        *,
        audit: Any,
        action: str,
        resource_type: str,
        resource_id: str,
        details: dict[str, Any],
    ) -> None:
        """Append an audit log entry."""
        audit_log = AuditLog(
            request_id=audit.request_id,
            user_id=audit.user_id,
            ip_address=audit.ip_address,
            user_agent=audit.user_agent,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
        )
        session.add(audit_log)
