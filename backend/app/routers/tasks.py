from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_async_session
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse, PaginatedResponse
from app.schemas.task import TaskActionResponse, TaskDetail, TaskListItem, TaskLogItem
from app.services.task_service import AuditContext, TaskService


router = APIRouter(dependencies=[Depends(get_current_user)])
service = TaskService()


def _extract_ip(request: Request) -> str | None:
    if request.client and request.client.host:
        return request.client.host
    return None


@router.get("", response_model=AppResponse[PaginatedResponse[TaskListItem]])
async def list_tasks(
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    task_type: Literal["preprocess", "training", "prediction"] | None = Query(default=None),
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
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AppResponse[PaginatedResponse[TaskListItem]]:
    data = await service.list_tasks(
        page=page,
        page_size=page_size,
        task_type=task_type,
        status=status_filter,
        session=session,
    )
    data.request_id = request.state.request_id
    return AppResponse(data=data, request_id=request.state.request_id)


@router.get("/{task_id}", response_model=AppResponse[TaskDetail])
async def get_task(
    task_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[TaskDetail]:
    data = await service.get_task(task_id, session=session)
    return AppResponse(data=data, request_id=request.state.request_id)


@router.get("/{task_id}/logs", response_model=AppResponse[PaginatedResponse[TaskLogItem]])
async def get_task_logs(
    task_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
) -> AppResponse[PaginatedResponse[TaskLogItem]]:
    data = await service.get_task_logs(task_id, page=page, page_size=page_size, session=session)
    data.request_id = request.state.request_id
    return AppResponse(data=data, request_id=request.state.request_id)


@router.post("/{task_id}/cancel", response_model=AppResponse[TaskActionResponse])
async def cancel_task(
    task_id: int,
    request: Request,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[TaskActionResponse]:
    audit = AuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    data = await service.cancel_task(task_id, session=session, audit=audit)
    return AppResponse(data=data, request_id=request.state.request_id)


@router.post("/{task_id}/retry", response_model=AppResponse[TaskActionResponse])
async def retry_task(
    task_id: int,
    request: Request,
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[TaskActionResponse]:
    audit = AuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    data = await service.retry_task(task_id, session=session, audit=audit)
    return AppResponse(data=data, request_id=request.state.request_id)
