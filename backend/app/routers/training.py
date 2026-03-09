from fastapi import APIRouter, Depends, Request, status

from app.auth import get_current_user
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse
from app.schemas.prediction import TrainAcceptedData, TrainRequest
from app.services.training_service import TrainingService


router = APIRouter(dependencies=[Depends(get_current_user)])
service = TrainingService()


@router.post("", response_model=AppResponse[TrainAcceptedData], status_code=status.HTTP_202_ACCEPTED)
async def train(
    request: Request,
    payload: TrainRequest,
    _: UserClaims = Depends(get_current_user),
) -> AppResponse[TrainAcceptedData]:
    data = await service.submit_training(payload)
    return AppResponse(data=data, request_id=request.state.request_id)
