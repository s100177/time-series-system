from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_async_session
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse
from app.schemas.dataset import (
    DatasetQualityReportResponse,
    DatasetVersionRead,
    PreprocessConfigRequest,
    PreprocessTaskResponse,
)
from app.services.dataset_service import AuditContext, DatasetService


router = APIRouter(dependencies=[Depends(get_current_user)])
service = DatasetService()


def _extract_ip(request: Request) -> str | None:
    if request.client and request.client.host:
        return request.client.host
    return None


@router.get("/{version_id}", response_model=AppResponse[DatasetVersionRead])
async def get_dataset_version(
    version_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[DatasetVersionRead]:
    data = await service.get_dataset_version(session, version_id)
    return AppResponse(data=data, request_id=request.state.request_id)


@router.post(
    "/{version_id}/preprocess",
    response_model=AppResponse[PreprocessTaskResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_dataset_preprocess(
    version_id: int,
    payload: PreprocessConfigRequest,
    request: Request,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[PreprocessTaskResponse]:
    audit = AuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    data = await service.trigger_preprocess(session, version_id=version_id, config=payload, audit=audit)
    return AppResponse(data=data, request_id=request.state.request_id)


@router.get("/{version_id}/quality-report", response_model=AppResponse[DatasetQualityReportResponse])
async def get_quality_report(
    version_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[DatasetQualityReportResponse]:
    data = await service.get_quality_report(session, version_id=version_id)
    return AppResponse(data=data, request_id=request.state.request_id)
