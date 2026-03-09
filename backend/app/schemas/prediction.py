from datetime import datetime

from pydantic import BaseModel, Field


class PredictionPoint(BaseModel):
    ts: datetime
    values: dict[str, float]


class RealtimePredictionRequest(BaseModel):
    model_version_id: int = Field(gt=0)
    series: list[PredictionPoint] = Field(min_length=1)
    predict_config: dict[str, int | float | str] = Field(default_factory=dict)


class RealtimePredictionResponse(BaseModel):
    model_version_id: int
    horizon: int
    predictions: list[PredictionPoint]
