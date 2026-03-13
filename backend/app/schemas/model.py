from datetime import datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, Field, computed_field


class ModelCatalogItem(BaseModel):
    model_type: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str
    default_train_config: dict[str, int | float | str]


class ModelCreate(BaseModel):
    """Legacy model creation payload kept for backward compatibility."""

    model_name: str = Field(min_length=1, max_length=255)
    model_type: str = Field(min_length=1, max_length=64)
    version_no: str = Field(min_length=1, max_length=32)
    train_config: dict[str, int | float | str] = Field(default_factory=dict)


class ModelRead(BaseModel):
    """Legacy model read schema kept for backward compatibility."""

    id: int
    model_name: str
    model_type: str
    version_no: str
    status: str
    train_config: dict[str, int | float | str]
    created_at: datetime


class TrainingJobCreateRequest(BaseModel):
    dataset_version_id: int = Field(gt=0)
    model_type: Literal["informer", "autoformer", "transformer"]
    train_config: dict[str, Any] = Field(default_factory=dict)
    runtime_config: dict[str, Any] = Field(default_factory=dict)


class TrainingJobCreateResponse(BaseModel):
    training_job_id: int
    task_id: int
    status: str


class TrainingJobListItem(BaseModel):
    id: int
    dataset_version_id: int
    task_id: int = Field(validation_alias=AliasChoices("task_id", "task_run_id"))
    model_type: str
    status: str
    train_config: dict[str, Any] = Field(default_factory=dict)
    runtime_config: dict[str, Any] | None = None
    best_model_version_id: int | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @computed_field(return_type=int)
    @property
    def task_run_id(self) -> int:
        # Backward-compatible alias kept for callers still using task_run_id.
        return self.task_id


class TrainingJobDetail(TrainingJobListItem):
    progress: float = 0.0
    queue_name: str | None = None
    retry_count: int = 0
    error_code: str | None = None
    error_message: str | None = None
    train_metrics: dict[str, Any] | None = None
    loss_curve_path: str | None = None


class ModelVersionListItem(BaseModel):
    id: int
    training_job_id: int | None = None
    model_name: str
    model_type: str
    version_no: str
    status: str
    model_file_uri: str | None = None
    config_snapshot_uri: str | None = None
    framework: str | None = None
    framework_version: str | None = None
    created_at: datetime
    updated_at: datetime


class ModelVersionDetail(ModelVersionListItem):
    train_metrics_snapshot: dict[str, Any] | None = None


class ModelMetricCreate(BaseModel):
    """Schema for creating a model metric."""

    metric_name: str = Field(min_length=1, max_length=64)
    metric_value: float = Field(...)
    split_type: Literal["train", "val", "test"] | None = None
    epoch: int | None = Field(default=None, ge=0)
    labels: dict[str, Any] | None = None


class ModelMetricRead(BaseModel):
    """Schema for reading a model metric."""

    id: int
    model_version_id: int
    metric_name: str
    metric_value: float
    split_type: str | None = None
    epoch: int | None = None
    labels: dict[str, Any] | None = None
    created_at: datetime


class ModelMetricListResponse(BaseModel):
    """Schema for listing model metrics."""

    metrics: list[ModelMetricRead]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int


class ModelVersionCompareItem(BaseModel):
    """Single model version in comparison result."""

    model_version_id: int
    model_name: str
    model_type: str
    version_no: str
    metrics: dict[str, float | None]
    rank: int | None = None


class ModelComparisonBestModel(BaseModel):
    """Best model in comparison."""

    model_version_id: int
    model_name: str
    primary_metric: str
    primary_value: float


class ModelComparisonSummary(BaseModel):
    """Comparison summary metadata."""

    metric_count: int
    model_count: int
    split_type: str
    primary_metric: str


class ModelVersionCompareRequest(BaseModel):
    """Request schema for model version comparison."""

    model_version_ids: list[int] = Field(min_length=2, max_length=10)
    metric_names: list[str] | None = None
    split_type: Literal["train", "val", "test"] = "test"


class ModelVersionCompareResponse(BaseModel):
    """Response schema for model version comparison."""

    models: list[ModelVersionCompareItem]
    best_model: ModelComparisonBestModel
    comparison_summary: ModelComparisonSummary
