from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_async_session
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse, PaginatedResponse
from app.schemas.model import (
    ModelCatalogItem,
    ModelMetricCreate,
    ModelMetricListResponse,
    ModelMetricRead,
    ModelVersionCompareRequest,
    ModelVersionCompareResponse,
    ModelVersionDetail,
    ModelVersionListItem,
    TrainingJobCreateRequest,
    TrainingJobCreateResponse,
    TrainingJobDetail,
    TrainingJobListItem,
)
from app.services.model_service import AuditContext as ModelAuditContext, ModelService
from app.services.training_service import AuditContext, TrainingService


training_jobs_router = APIRouter(dependencies=[Depends(get_current_user)])
models_router = APIRouter(dependencies=[Depends(get_current_user)])
model_versions_router = APIRouter(dependencies=[Depends(get_current_user)])
service = TrainingService()
model_service = ModelService()


def _extract_ip(request: Request) -> str | None:
    if request.client and request.client.host:
        return request.client.host
    return None


@training_jobs_router.post(
    "",
    response_model=AppResponse[TrainingJobCreateResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_training_job(
    request: Request,
    payload: TrainingJobCreateRequest,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[TrainingJobCreateResponse]:
    audit = AuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    data = await service.create_training_job(payload, session=session, audit=audit)
    return AppResponse(data=data, request_id=request.state.request_id)


@training_jobs_router.get("", response_model=AppResponse[PaginatedResponse[TrainingJobListItem]])
async def list_training_jobs(
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: Literal[
        "created",
        "queued",
        "running",
        "succeeded",
        "failed",
        "cancel_requested",
        "cancelled",
    ]
    | None = Query(default=None, alias="status"),
) -> AppResponse[PaginatedResponse[TrainingJobListItem]]:
    data = await service.list_training_jobs(
        page=page,
        page_size=page_size,
        status=status_filter,
        session=session,
    )
    data.request_id = request.state.request_id
    return AppResponse(data=data, request_id=request.state.request_id)


@training_jobs_router.get("/{job_id}", response_model=AppResponse[TrainingJobDetail])
async def get_training_job(
    job_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[TrainingJobDetail]:
    data = await service.get_training_job(job_id, session=session)
    return AppResponse(data=data, request_id=request.state.request_id)


@models_router.get("", response_model=AppResponse[list[ModelCatalogItem]])
async def list_supported_models(
    request: Request,
    _: UserClaims = Depends(get_current_user),
) -> AppResponse[list[ModelCatalogItem]]:
    data = await service.list_supported_models()
    return AppResponse(data=data, request_id=request.state.request_id)


@model_versions_router.get("", response_model=AppResponse[PaginatedResponse[ModelVersionListItem]])
async def list_model_versions(
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    model_type: str | None = Query(default=None),
    status_filter: Literal["draft", "training", "ready", "deprecated", "archived"] | None = Query(
        default=None, alias="status"
    ),
) -> AppResponse[PaginatedResponse[ModelVersionListItem]]:
    data = await service.list_model_versions(
        page=page,
        page_size=page_size,
        model_type=model_type,
        status=status_filter,
        session=session,
    )
    data.request_id = request.state.request_id
    return AppResponse(data=data, request_id=request.state.request_id)


@model_versions_router.get("/{version_id}", response_model=AppResponse[ModelVersionDetail])
async def get_model_version(
    version_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[ModelVersionDetail]:
    data = await service.get_model_version(version_id, session=session)
    return AppResponse(data=data, request_id=request.state.request_id)


# Model Metrics Endpoints


@model_versions_router.get(
    "/{version_id}/metrics",
    response_model=AppResponse[ModelMetricListResponse],
)
async def list_model_metrics(
    version_id: int,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    metric_name: str | None = Query(default=None),
    split_type: Literal["train", "val", "test"] | None = Query(default=None),
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[ModelMetricListResponse]:
    """List metrics for a model version with optional filters."""
    data = await model_service.list_metrics(
        model_version_id=version_id,
        page=page,
        page_size=page_size,
        metric_name=metric_name,
        split_type=split_type,
        session=session,
    )
    return AppResponse(data=data, request_id=request.state.request_id)


@model_versions_router.post(
    "/{version_id}/metrics",
    response_model=AppResponse[ModelMetricRead],
    status_code=status.HTTP_201_CREATED,
)
async def create_model_metric(
    version_id: int,
    payload: ModelMetricCreate,
    request: Request,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[ModelMetricRead]:
    """Create a new metric for a model version."""
    audit = ModelAuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    data = await model_service.create_metric(
        model_version_id=version_id,
        metric_name=payload.metric_name,
        metric_value=payload.metric_value,
        split_type=payload.split_type,
        epoch=payload.epoch,
        labels=payload.labels,
        audit=audit,
        session=session,
    )
    return AppResponse(data=data, request_id=request.state.request_id)


@model_versions_router.post(
    "/{version_id}/metrics/bulk",
    response_model=AppResponse[ModelMetricListResponse],
    status_code=status.HTTP_201_CREATED,
)
async def bulk_create_model_metrics(
    version_id: int,
    payload: Annotated[list[ModelMetricCreate], Body(min_length=1, max_length=100)],
    request: Request,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[ModelMetricListResponse]:
    """Bulk create metrics for a model version (e.g., training history)."""
    audit = ModelAuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    data = await model_service.bulk_create_metrics(
        model_version_id=version_id,
        metrics=payload,
        audit=audit,
        session=session,
    )
    return AppResponse(data=data, request_id=request.state.request_id)


@model_versions_router.post(
    "/compare",
    response_model=AppResponse[ModelVersionCompareResponse],
)
async def compare_model_versions(
    request: Request,
    payload: ModelVersionCompareRequest,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[ModelVersionCompareResponse]:
    """Compare multiple model versions by their evaluation metrics.

    Compares metrics across multiple model versions and ranks them.
    Default ranking uses MSE (lower is better), falls back to MAE/MAPE.
    """
    data = await model_service.compare_model_versions(payload, session=session)
    return AppResponse(data=data, request_id=request.state.request_id)
