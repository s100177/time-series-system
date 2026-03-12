from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_async_session
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse, PaginatedResponse
from app.schemas.prediction import (
    PredictionJobCreateRequest,
    PredictionJobCreateResponse,
    PredictionJobDetail,
    PredictionJobListItem,
    PredictionJobResultSummary,
    RealtimePredictRequest,
    RealtimePredictResponse,
)
from app.services.prediction_service import AuditContext, PredictionService


predictions_router = APIRouter(dependencies=[Depends(get_current_user)])
prediction_jobs_router = APIRouter(dependencies=[Depends(get_current_user)])
service = PredictionService()


def _extract_ip(request: Request) -> str | None:
    if request.client and request.client.host:
        return request.client.host
    return None


@predictions_router.post(
    "/realtime",
    response_model=AppResponse[RealtimePredictResponse],
    status_code=status.HTTP_200_OK,
)
async def realtime_predict(
    request: Request,
    payload: RealtimePredictRequest,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[RealtimePredictResponse]:
    audit = AuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    data = await service.realtime_predict(
        model_version_id=payload.model_version_id,
        series=[item.model_dump(mode="json") for item in payload.series],
        predict_config=payload.predict_config,
        session=session,
        audit=audit,
    )
    return AppResponse(data=data, request_id=request.state.request_id)


@prediction_jobs_router.post(
    "",
    response_model=AppResponse[PredictionJobCreateResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_prediction_job(
    request: Request,
    payload: PredictionJobCreateRequest,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[PredictionJobCreateResponse]:
    audit = AuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    data = await service.create_prediction_job(payload, session=session, audit=audit)
    return AppResponse(data=data, request_id=request.state.request_id)


@prediction_jobs_router.get("", response_model=AppResponse[PaginatedResponse[PredictionJobListItem]])
async def list_prediction_jobs(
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
) -> AppResponse[PaginatedResponse[PredictionJobListItem]]:
    data = await service.list_prediction_jobs(page=page, page_size=page_size, status=status_filter, session=session)
    data.request_id = request.state.request_id
    return AppResponse(data=data, request_id=request.state.request_id)


@prediction_jobs_router.get("/{job_id}", response_model=AppResponse[PredictionJobDetail])
async def get_prediction_job(
    job_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[PredictionJobDetail]:
    data = await service.get_prediction_job(job_id, session=session)
    return AppResponse(data=data, request_id=request.state.request_id)


@prediction_jobs_router.get("/{job_id}/results", response_model=AppResponse[PredictionJobResultSummary])
async def get_prediction_job_results(
    job_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[PredictionJobResultSummary]:
    data = await service.get_prediction_job_results(job_id, session=session)
    return AppResponse(data=data, request_id=request.state.request_id)
