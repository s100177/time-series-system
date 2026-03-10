from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_async_session
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse, PaginatedResponse
from app.schemas.model import (
    ModelCatalogItem,
    ModelVersionDetail,
    ModelVersionListItem,
    TrainingJobCreateRequest,
    TrainingJobCreateResponse,
    TrainingJobDetail,
    TrainingJobListItem,
)
from app.services.training_service import AuditContext, TrainingService


training_jobs_router = APIRouter(dependencies=[Depends(get_current_user)])
models_router = APIRouter(dependencies=[Depends(get_current_user)])
model_versions_router = APIRouter(dependencies=[Depends(get_current_user)])
service = TrainingService()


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
    status_filter: str | None = Query(default=None, alias="status"),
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
    status_filter: str | None = Query(default=None, alias="status"),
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

