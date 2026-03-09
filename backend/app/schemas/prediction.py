from datetime import datetime

from pydantic import BaseModel, Field


class PredictionPoint(BaseModel):
    ts: datetime
    values: dict[str, float]


class PredictRequest(BaseModel):
    model_id: int = Field(gt=0)
    dataset_id: int | None = Field(default=None, gt=0)
    series: list[PredictionPoint] = Field(min_length=1)
    predict_config: dict[str, int | float | str] = Field(default_factory=dict)


class PredictAcceptedData(BaseModel):
    task_id: str = Field(min_length=1)
    status: str = Field(min_length=1)
    model_id: int


class TrainRequest(BaseModel):
    model_id: int = Field(gt=0)
    dataset_id: int = Field(gt=0)
    train_config: dict[str, int | float | str] = Field(default_factory=dict)


class TrainAcceptedData(BaseModel):
    task_id: str = Field(min_length=1)
    status: str = Field(min_length=1)
    model_id: int
    dataset_id: int
