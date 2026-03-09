from datetime import UTC, datetime

from fastapi import APIRouter, Request

from app.schemas.common import AppResponse


router = APIRouter()


@router.get("/healthz", response_model=AppResponse[dict[str, str]])
async def healthz(request: Request) -> AppResponse[dict[str, str]]:
    return AppResponse(
        data={
            "status": "ok",
            "timestamp": datetime.now(UTC).isoformat(),
        },
        request_id=request.state.request_id,
    )


@router.get("/readyz", response_model=AppResponse[dict[str, str]])
async def readyz(request: Request) -> AppResponse[dict[str, str]]:
    return AppResponse(
        data={"status": "ready"},
        request_id=request.state.request_id,
    )
