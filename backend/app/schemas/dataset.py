from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


DatasetVersionStatus = Literal["uploaded", "processing", "ready", "failed", "archived"]
TaskStatus = Literal[
    "created",
    "queued",
    "running",
    "succeeded",
    "failed",
    "cancel_requested",
    "cancelled",
]


class DatasetUploadMetadata(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    time_column: str = Field(min_length=1, max_length=128)
    target_columns: list[str] = Field(min_length=1)
    frequency: str = Field(min_length=1, max_length=32)


class DatasetCreate(DatasetUploadMetadata):
    """Backward-compatible alias for legacy JSON dataset creation payload."""


class DatasetListItem(BaseModel):
    id: int
    name: str
    description: str | None = None
    status: str
    owner_id: int | None = None
    current_version_id: int | None = None
    created_at: datetime
    updated_at: datetime


class DatasetRead(DatasetListItem):
    versions: list["DatasetVersionRead"] = Field(default_factory=list)


class DatasetVersionRead(BaseModel):
    id: int
    dataset_id: int
    version_no: int
    source_type: str
    raw_file_uri: str | None = None
    processed_file_uri: str | None = None
    time_column: str
    target_columns: list[str]
    feature_columns: list[str] | None = None
    frequency: str | None = None
    row_count: int | None = None
    status: DatasetVersionStatus | str
    schema_snapshot: dict[str, Any] = Field(default_factory=dict)
    preprocess_snapshot: dict[str, Any] | None = None
    created_by: int | None = None
    created_at: datetime
    updated_at: datetime


class DatasetUploadResponse(BaseModel):
    dataset_id: int
    dataset_version_id: int
    preprocess_task_id: int | None = None
    status: DatasetVersionStatus | str


class DatasetPreviewResponse(BaseModel):
    dataset_id: int
    dataset_version_id: int
    columns: list[str]
    rows: list[dict[str, Any]]
    preview_count: int
    row_count: int


class PreprocessConfigRequest(BaseModel):
    missing_value_strategy: Literal[
        "drop", "mean", "median", "mode", "forward_fill", "backward_fill", "constant"
    ] = "forward_fill"
    scaling_strategy: Literal["none", "standard", "minmax", "robust"] = "standard"
    window_size: int | None = Field(default=None, ge=1)
    horizon: int | None = Field(default=None, ge=1)
    feature_columns: list[str] = Field(default_factory=list)
    outlier_strategy: Literal["none", "zscore", "iqr"] = "none"
    outlier_threshold: float = Field(default=3.0, gt=0)
    drop_outliers: bool = False
    fill_value: float | int | str | None = None


class PreprocessTaskResponse(BaseModel):
    task_id: int
    job_type: Literal["preprocess"] = "preprocess"
    status: TaskStatus | str


class DatasetQualityReportResponse(BaseModel):
    dataset_version_id: int
    report: dict[str, Any]
    generated_at: datetime | None = None


class DataQualityReportCreate(BaseModel):
    """Schema for creating a data quality report."""

    report_type: Literal["completeness", "uniqueness", "freshness", "accuracy"]
    overall_score: float | None = Field(default=None, ge=0, le=1)
    metrics: dict[str, Any]
    issues: dict[str, Any] | None = None
    recommendations: dict[str, Any] | None = None
    row_count: int | None = None
    analyzed_columns: list[str] | None = None


class DataQualityReportRead(BaseModel):
    """Schema for reading a data quality report."""

    id: int
    dataset_version_id: int
    report_type: str
    overall_score: float | None
    metrics: dict[str, Any]
    issues: dict[str, Any] | None = None
    recommendations: dict[str, Any] | None = None
    row_count: int | None = None
    analyzed_columns: list[str] | None = None
    created_at: datetime


class DataQualityReportListResponse(BaseModel):
    """Schema for listing data quality reports."""

    reports: list[DataQualityReportRead]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int
