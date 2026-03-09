from app.schemas.prediction import PredictionPoint, RealtimePredictionRequest, RealtimePredictionResponse


class PredictionService:
    async def realtime_predict(
        self, payload: RealtimePredictionRequest
    ) -> RealtimePredictionResponse:
        horizon = int(payload.predict_config.get("horizon", 1))
        predictions: list[PredictionPoint] = payload.series[-horizon:] if len(payload.series) >= horizon else payload.series
        return RealtimePredictionResponse(
            model_version_id=payload.model_version_id,
            horizon=horizon,
            predictions=predictions,
        )
