from fastapi import APIRouter, Depends, Query, Request

from app.auth import get_current_user
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse


router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("", response_model=AppResponse[dict[str, int | list[object]]])
async def list_prediction_jobs(
    request: Request,
    _: UserClaims = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AppResponse[dict[str, int | list[object]]]:
    return AppResponse(
        data={"items": [], "page": page, "page_size": page_size, "total": 0},
        request_id=request.state.request_id,
    )


@router.get("/{job_id}", response_model=AppResponse[dict[str, str]])
async def get_prediction_job(
    job_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
) -> AppResponse[dict[str, str]]:
    return AppResponse(
        data={"prediction_job_id": str(job_id), "status": "not_implemented"},
        request_id=request.state.request_id,
    )


@router.get("/{job_id}/results", response_model=AppResponse[dict[str, str]])
async def get_prediction_job_results(
    job_id: int,
    request: Request,
    _: UserClaims = Depends(get_current_user),
) -> AppResponse[dict[str, str]]:
    return AppResponse(
        data={"prediction_job_id": str(job_id), "summary": "not_implemented"},
        request_id=request.state.request_id,
    )
