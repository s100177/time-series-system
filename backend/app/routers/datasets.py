from fastapi import APIRouter, Depends, Query, Request, status

from app.auth import get_current_user
from app.schemas.common import AppResponse, PaginatedResponse
from app.schemas.dataset import DatasetCreate, DatasetRead
from app.schemas.auth import UserClaims
from app.services.dataset_service import DatasetService


router = APIRouter(dependencies=[Depends(get_current_user)])
service = DatasetService()


@router.get("", response_model=AppResponse[PaginatedResponse[DatasetRead]])
async def list_datasets(
    request: Request,
    _: UserClaims = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AppResponse[PaginatedResponse[DatasetRead]]:
    data = await service.list_datasets(page=page, page_size=page_size)
    return AppResponse(data=data, request_id=request.state.request_id)


@router.post("", response_model=AppResponse[DatasetRead], status_code=status.HTTP_201_CREATED)
async def create_dataset(
    request: Request,
    payload: DatasetCreate,
    _: UserClaims = Depends(get_current_user),
) -> AppResponse[DatasetRead]:
    data = await service.create_dataset(payload)
    return AppResponse(data=data, request_id=request.state.request_id)
