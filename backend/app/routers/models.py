from fastapi import APIRouter, Depends, Request, status

from app.auth import get_current_user
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse
from app.schemas.model import ModelCatalogItem, ModelCreate, ModelRead
from app.services.model_service import ModelService


router = APIRouter(dependencies=[Depends(get_current_user)])
service = ModelService()


@router.get("", response_model=AppResponse[list[ModelRead]])
async def list_models(
    request: Request, _: UserClaims = Depends(get_current_user)
) -> AppResponse[list[ModelRead]]:
    data = await service.list_models()
    return AppResponse(data=data, request_id=request.state.request_id)


@router.get("/catalog", response_model=AppResponse[list[ModelCatalogItem]])
async def list_model_catalog(
    request: Request, _: UserClaims = Depends(get_current_user)
) -> AppResponse[list[ModelCatalogItem]]:
    data = await service.list_supported_models()
    return AppResponse(data=data, request_id=request.state.request_id)


@router.post("", response_model=AppResponse[ModelRead], status_code=status.HTTP_201_CREATED)
async def create_model(
    request: Request,
    payload: ModelCreate,
    _: UserClaims = Depends(get_current_user),
) -> AppResponse[ModelRead]:
    data = await service.create_model(payload)
    return AppResponse(data=data, request_id=request.state.request_id)
