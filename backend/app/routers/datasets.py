from __future__ import annotations

import json
from typing import Literal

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
from app.services.pipeline_service import PreprocessPipelineService


router = APIRouter(dependencies=[Depends(get_current_user)])
service = DatasetService()


def _extract_ip(request: Request) -> str | None:
    if request.client and request.client.host:
        return request.client.host
    return None


def _parse_target_columns(raw_values: list[str]) -> list[str]:
    values = [item.strip() for item in raw_values if item and item.strip()]
    if not values:
        return []

    # Backward compatibility: accept a single JSON array or CSV text field.
    if len(values) == 1:
        value = values[0]
        if value.startswith("["):
            parsed = json.loads(value)
            if not isinstance(parsed, list):
                raise ValueError("target_columns must be an array")
            return [str(item).strip() for item in parsed if str(item).strip()]
        if "," in value:
            return [item.strip() for item in value.split(",") if item.strip()]

    # Preferred contract: repeated multipart fields, one value per target column.
    return values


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
    target_columns: list[str] = Form(
        ...,
        description="Repeated field values, or a single JSON array/comma-separated string",
    ),
    frequency: str = Form(...),
    pipeline_id: int | None = Form(
        default=None,
        description="ID of a preprocess pipeline to reuse configuration from",
    ),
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

    # Determine preprocessing configuration
    if pipeline_id is not None:
        pipeline_service = PreprocessPipelineService()
        pipeline = await pipeline_service.get_pipeline(session, pipeline_id)
        config = pipeline_service.to_config_request(pipeline)
        await pipeline_service.increment_usage(session, pipeline_id)
    else:
        config = PreprocessConfigRequest()

    version = await service.create_dataset_with_file(session, file=file, metadata=metadata, audit=audit)
    preprocess_task = await service.trigger_preprocess(
        session,
        version_id=version.id,
        config=config,
        audit=audit,
    )
    return AppResponse(
        data=DatasetUploadResponse(
            dataset_id=version.dataset_id,
            dataset_version_id=version.id,
            preprocess_task_id=preprocess_task.task_id,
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
    status_filter: Literal["uploaded", "processing", "ready", "failed", "archived"] | None = Query(
        default=None, alias="status"
    ),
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
