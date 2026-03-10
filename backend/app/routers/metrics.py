from fastapi import APIRouter, Depends, Request

from app.auth import get_current_user
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse


router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/summary", response_model=AppResponse[dict[str, int | float]])
async def metrics_summary(
    request: Request,
    _: UserClaims = Depends(get_current_user),
) -> AppResponse[dict[str, int | float]]:
    return AppResponse(
        data={
            "task_failed_rate": 0.0,
            "queued_tasks": 0,
            "active_workers": 0,
        },
        request_id=request.state.request_id,
    )
