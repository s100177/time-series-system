from fastapi import APIRouter, Request

from app.schemas.common import AppResponse
from app.schemas.model import ModelCatalogItem
from app.services.model_service import ModelService


router = APIRouter()
service = ModelService()


@router.get("", response_model=AppResponse[list[ModelCatalogItem]])
async def list_models(request: Request) -> AppResponse[list[ModelCatalogItem]]:
    data = await service.list_supported_models()
    return AppResponse(data=data, request_id=request.state.request_id)
