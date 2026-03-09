from fastapi import APIRouter, Request

from app.schemas.common import AppResponse
from app.schemas.prediction import RealtimePredictionRequest, RealtimePredictionResponse
from app.services.prediction_service import PredictionService


router = APIRouter()
service = PredictionService()


@router.post("/realtime", response_model=AppResponse[RealtimePredictionResponse])
async def realtime_prediction(
    request: Request, payload: RealtimePredictionRequest
) -> AppResponse[RealtimePredictionResponse]:
    data = await service.realtime_predict(payload)
    return AppResponse(data=data, request_id=request.state.request_id)
