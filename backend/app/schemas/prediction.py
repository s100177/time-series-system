from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class RealtimeSeriesPoint(BaseModel):
    ts: datetime
    values: dict[str, float] = Field(default_factory=dict)


class RealtimePredictRequest(BaseModel):
    model_version_id: int = Field(gt=0)
    series: list[RealtimeSeriesPoint] = Field(min_length=1)
    predict_config: dict[str, Any] = Field(default_factory=dict)


class RealtimePredictionPoint(BaseModel):
    ts: datetime
    value: float


class RealtimePredictResponse(BaseModel):
    model_version_id: int
    prediction_points: list[RealtimePredictionPoint] = Field(default_factory=list)
    summary_metrics: dict[str, float | int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class PredictionJobCreateRequest(BaseModel):
    model_version_id: int = Field(gt=0)
    dataset_version_id: int | None = Field(default=None, gt=0)
    input_file_uri: str | None = Field(default=None, min_length=1, max_length=512)
    predict_config: dict[str, Any] = Field(default_factory=dict)
    output_format: Literal["csv"] = "csv"

    @model_validator(mode="after")
    def validate_input_source(self) -> "PredictionJobCreateRequest":
        if self.dataset_version_id is None and self.input_file_uri is None:
            raise ValueError("dataset_version_id or input_file_uri is required")
        return self


class PredictionJobCreateResponse(BaseModel):
    prediction_job_id: int
    task_id: int
    status: str


class PredictionJobListItem(BaseModel):
    id: int
    model_version_id: int
    dataset_version_id: int | None = None
    task_run_id: int
    status: str
    input_file_uri: str | None = None
    result_file_uri: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class PredictionJobDetail(PredictionJobListItem):
    predict_config: dict[str, Any] = Field(default_factory=dict)
    result_summary: dict[str, Any] = Field(default_factory=dict)
    progress: float = 0.0
    queue_name: str | None = None
    retry_count: int = 0
    error_code: str | None = None
    error_message: str | None = None


class PredictionResultSamplePoint(BaseModel):
    ts: datetime
    series_key: str
    value: float


class PredictionJobResultSummary(BaseModel):
    prediction_job_id: int
    status: str
    result_file_uri: str | None = None
    summary_metrics: dict[str, Any] = Field(default_factory=dict)
    total_points: int = 0
    sample_points: list[PredictionResultSamplePoint] = Field(default_factory=list)


# Backward-compatible aliases.
PredictRequest = RealtimePredictRequest
PredictionPoint = RealtimeSeriesPoint
