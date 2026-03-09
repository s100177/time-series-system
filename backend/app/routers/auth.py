from fastapi import APIRouter, Request

from app.auth import create_access_token
from app.schemas.auth import TokenResponse
from app.schemas.common import AppResponse


router = APIRouter()


@router.post("/token", response_model=AppResponse[TokenResponse])
async def create_token(request: Request) -> AppResponse[TokenResponse]:
    token = create_access_token("api-user")
    return AppResponse(
        data=TokenResponse(access_token=token),
        request_id=request.state.request_id,
    )
