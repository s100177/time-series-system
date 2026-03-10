from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_async_session
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse, PaginatedResponse
from app.schemas.dataset import (
    DatasetListItem,
    DatasetPreviewResponse,
    DatasetRead,
    DatasetUploadMetadata,
    DatasetUploadResponse,
    PreprocessConfigRequest,
)
from app.services.dataset_service import AuditContext, DatasetService


router = APIRouter(dependencies=[Depends(get_current_user)])
service = DatasetService()


def _extract_ip(request: Request) -> str | None:
    if request.client and request.client.host:
        return request.client.host
    return None


def _parse_target_columns(raw: str) -> list[str]:
    value = raw.strip()
    if not value:
        return []
    if value.startswith("["):
        parsed = json.loads(value)
        if not isinstance(parsed, list):
            raise ValueError("target_columns must be an array")
        return [str(item).strip() for item in parsed if str(item).strip()]
    return [item.strip() for item in value.split(",") if item.strip()]


@router.post(
    "/upload",
    response_model=AppResponse[DatasetUploadResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(...),
    description: str | None = Form(default=None),
    time_column: str = Form(...),
    target_columns: str = Form(..., description="JSON array string or comma-separated values"),
    frequency: str = Form(...),
    claims: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[DatasetUploadResponse]:
    metadata = DatasetUploadMetadata(
        name=name,
        description=description,
        time_column=time_column,
        target_columns=_parse_target_columns(target_columns),
        frequency=frequency,
    )
    audit = AuditContext(
        request_id=request.state.request_id,
        user_id=claims.uid,
        ip_address=_extract_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    version = await service.create_dataset_with_file(session, file=file, metadata=metadata, audit=audit)
    await service.trigger_preprocess(
        session,
        version_id=version.id,
        config=PreprocessConfigRequest(),
        audit=audit,
    )
    return AppResponse(
        data=DatasetUploadResponse(
            dataset_id=version.dataset_id,
            dataset_version_id=version.id,
            status=version.status,
        ),
        request_id=request.state.request_id,
    )


@router.get("", response_model=AppResponse[PaginatedResponse[DatasetListItem]])
async def list_datasets(
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
) -> AppResponse[PaginatedResponse[DatasetListItem]]:
    data = await service.list_datasets(
        session,
        page=page,
        page_size=page_size,
        keyword=keyword,
        status=status_filter,
    )
    data.request_id = request.state.request_id
    return AppResponse(data=data, request_id=request.state.request_id)


@router.get("/{dataset_id}", response_model=AppResponse[DatasetRead])
async def get_dataset(
    dataset_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> AppResponse[DatasetRead]:
    data = await service.get_dataset(session, dataset_id)
    return AppResponse(data=data, request_id=request.state.request_id)


@router.get("/{dataset_id}/preview", response_model=AppResponse[DatasetPreviewResponse])
async def get_dataset_preview(
    dataset_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    rows: int = Query(default=100, ge=1, le=1000),
) -> AppResponse[DatasetPreviewResponse]:
    data = await service.get_preview(session, dataset_id, rows=rows)
    return AppResponse(data=data, request_id=request.state.request_id)
