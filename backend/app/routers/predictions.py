from fastapi import APIRouter, Depends, Request, status

from app.auth import get_current_user
from app.schemas.auth import UserClaims
from app.schemas.common import AppResponse
from app.schemas.prediction import PredictAcceptedData, PredictRequest
from app.services.prediction_service import PredictionService


router = APIRouter(dependencies=[Depends(get_current_user)])
service = PredictionService()


@router.post("", response_model=AppResponse[PredictAcceptedData], status_code=status.HTTP_202_ACCEPTED)
async def predict(
    request: Request,
    payload: PredictRequest,
    _: UserClaims = Depends(get_current_user),
) -> AppResponse[PredictAcceptedData]:
    data = await service.submit_prediction(payload)
    return AppResponse(data=data, request_id=request.state.request_id)
