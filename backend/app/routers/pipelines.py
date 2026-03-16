from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db_session
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse
from app.schemas.pipeline import (
    PreprocessPipelineCreate,
    PreprocessPipelineListResponse,
    PreprocessPipelineRead,
    PreprocessPipelineUpdate,
)
from app.services.pipeline_service import PreprocessPipelineService


def get_pipeline_service() -> PreprocessPipelineService:
    return PreprocessPipelineService()


@dataclass(slots=True)
class AuditContext:
    request_id: str
    user_id: int | None
    ip_address: str | None
    user_agent: str | None


def _extract_fill_value(raw_value: dict | float | int | str | None) -> float | int | str | None:
    """Extract scalar fill_value from dict storage if needed."""
    if isinstance(raw_value, dict) and "value" in raw_value:
        return raw_value["value"]
    return raw_value


def _build_audit_context(request: Request, claims: UserClaims) -> AuditContext:
    return AuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("User-Agent"),
    )


router = APIRouter(tags=["preprocess-pipelines"], dependencies=[Depends(get_current_user)])


@router.post("", status_code=201)
async def create_pipeline(
    request: Request,
    payload: PreprocessPipelineCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    service: Annotated[PreprocessPipelineService, Depends(get_pipeline_service)],
    claims: UserClaims = Depends(get_current_user),
) -> AppResponse[PreprocessPipelineRead]:
    """Create a new preprocess pipeline."""
    audit = _build_audit_context(request, claims)
    pipeline = await service.create_pipeline(
        session,
        name=payload.name,
        config=payload,
        description=payload.description,
        owner_id=audit.user_id,
        audit=audit,
    )
    await session.commit()
    
    return AppResponse(
        data=PreprocessPipelineRead(
            id=pipeline.id,
            name=pipeline.name,
            description=pipeline.description,
            owner_id=pipeline.owner_id,
            missing_value_strategy=pipeline.missing_value_strategy,
            scaling_strategy=pipeline.scaling_strategy,
            outlier_strategy=pipeline.outlier_strategy,
            outlier_threshold=float(pipeline.outlier_threshold),
            drop_outliers=pipeline.drop_outliers,
            fill_value=_extract_fill_value(pipeline.fill_value),
            window_size=pipeline.window_size,
            horizon=pipeline.horizon,
            feature_columns=pipeline.feature_columns,
            usage_count=pipeline.usage_count,
            last_used_at=pipeline.last_used_at,
            is_active=pipeline.is_active,
            created_at=pipeline.created_at,
            updated_at=pipeline.updated_at,
        ),
        request_id=request.state.request_id,
    )


@router.get("")
async def list_pipelines(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    service: Annotated[PreprocessPipelineService, Depends(get_pipeline_service)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    keyword: Annotated[str | None, Query()] = None,
    owner_id: Annotated[int | None, Query()] = None,
    include_inactive: Annotated[bool, Query()] = False,
) -> AppResponse[PreprocessPipelineListResponse]:
    """List preprocess pipelines with pagination and filtering."""
    result = await service.list_pipelines(
        session,
        page=page,
        page_size=page_size,
        keyword=keyword,
        owner_id=owner_id,
        include_inactive=include_inactive,
    )
    return AppResponse(data=result, request_id=request.state.request_id)


@router.get("/{pipeline_id}")
async def get_pipeline(
    request: Request,
    pipeline_id: int,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    service: Annotated[PreprocessPipelineService, Depends(get_pipeline_service)],
) -> AppResponse[PreprocessPipelineRead]:
    """Get a preprocess pipeline by ID."""
    pipeline = await service.get_pipeline(session, pipeline_id)
    return AppResponse(
        data=PreprocessPipelineRead(
            id=pipeline.id,
            name=pipeline.name,
            description=pipeline.description,
            owner_id=pipeline.owner_id,
            missing_value_strategy=pipeline.missing_value_strategy,
            scaling_strategy=pipeline.scaling_strategy,
            outlier_strategy=pipeline.outlier_strategy,
            outlier_threshold=float(pipeline.outlier_threshold),
            drop_outliers=pipeline.drop_outliers,
            fill_value=_extract_fill_value(pipeline.fill_value),
            window_size=pipeline.window_size,
            horizon=pipeline.horizon,
            feature_columns=pipeline.feature_columns,
            usage_count=pipeline.usage_count,
            last_used_at=pipeline.last_used_at,
            is_active=pipeline.is_active,
            created_at=pipeline.created_at,
            updated_at=pipeline.updated_at,
        ),
        request_id=request.state.request_id,
    )


@router.put("/{pipeline_id}")
async def update_pipeline(
    request: Request,
    pipeline_id: int,
    payload: PreprocessPipelineUpdate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    service: Annotated[PreprocessPipelineService, Depends(get_pipeline_service)],
    claims: UserClaims = Depends(get_current_user),
) -> AppResponse[PreprocessPipelineRead]:
    """Update a preprocess pipeline."""
    audit = _build_audit_context(request, claims)
    pipeline = await service.update_pipeline(
        session,
        pipeline_id,
        name=payload.name,
        description=payload.description,
        config=payload if any([
            payload.missing_value_strategy is not None,
            payload.scaling_strategy is not None,
            payload.outlier_strategy is not None,
            payload.outlier_threshold is not None,
            payload.drop_outliers is not None,
            payload.fill_value is not None,
            payload.window_size is not None,
            payload.horizon is not None,
            payload.feature_columns is not None,
        ]) else None,
        is_active=payload.is_active,
        audit=audit,
    )
    await session.commit()
    
    return AppResponse(
        data=PreprocessPipelineRead(
            id=pipeline.id,
            name=pipeline.name,
            description=pipeline.description,
            owner_id=pipeline.owner_id,
            missing_value_strategy=pipeline.missing_value_strategy,
            scaling_strategy=pipeline.scaling_strategy,
            outlier_strategy=pipeline.outlier_strategy,
            outlier_threshold=float(pipeline.outlier_threshold),
            drop_outliers=pipeline.drop_outliers,
            fill_value=_extract_fill_value(pipeline.fill_value),
            window_size=pipeline.window_size,
            horizon=pipeline.horizon,
            feature_columns=pipeline.feature_columns,
            usage_count=pipeline.usage_count,
            last_used_at=pipeline.last_used_at,
            is_active=pipeline.is_active,
            created_at=pipeline.created_at,
            updated_at=pipeline.updated_at,
        ),
        request_id=request.state.request_id,
    )


@router.delete("/{pipeline_id}", status_code=204)
async def delete_pipeline(
    request: Request,
    pipeline_id: int,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    service: Annotated[PreprocessPipelineService, Depends(get_pipeline_service)],
    claims: UserClaims = Depends(get_current_user),
) -> None:
    """Delete a preprocess pipeline (soft delete)."""
    audit = _build_audit_context(request, claims)
    await service.delete_pipeline(session, pipeline_id, audit=audit)
    await session.commit()
