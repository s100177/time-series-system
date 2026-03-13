from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class PreprocessPipelineCreate(BaseModel):
    """Schema for creating a preprocess pipeline."""

    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    missing_value_strategy: Literal[
        "drop",
        "mean",
        "median",
        "mode",
        "forward_fill",
        "backward_fill",
        "constant",
    ] = "forward_fill"
    scaling_strategy: Literal["none", "standard", "minmax", "robust"] = "standard"
    outlier_strategy: Literal["none", "zscore", "iqr"] = "none"
    outlier_threshold: float = Field(default=3.0, gt=0)
    drop_outliers: bool = False
    fill_value: float | int | str | None = None
    window_size: int | None = Field(default=None, ge=1)
    horizon: int | None = Field(default=None, ge=1)
    feature_columns: list[str] = Field(default_factory=list)


class PreprocessPipelineUpdate(BaseModel):
    """Schema for updating a preprocess pipeline."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    missing_value_strategy: Literal[
        "drop",
        "mean",
        "median",
        "mode",
        "forward_fill",
        "backward_fill",
        "constant",
    ] | None = None
    scaling_strategy: Literal["none", "standard", "minmax", "robust"] | None = None
    outlier_strategy: Literal["none", "zscore", "iqr"] | None = None
    outlier_threshold: float | None = Field(default=None, gt=0)
    drop_outliers: bool | None = None
    fill_value: float | int | str | None = None
    window_size: int | None = Field(default=None, ge=1)
    horizon: int | None = Field(default=None, ge=1)
    feature_columns: list[str] | None = None
    is_active: bool | None = None


class PreprocessPipelineRead(BaseModel):
    """Schema for reading a preprocess pipeline."""

    id: int
    name: str
    description: str | None = None
    owner_id: int | None = None
    missing_value_strategy: str
    scaling_strategy: str
    outlier_strategy: str
    outlier_threshold: float
    drop_outliers: bool
    fill_value: float | int | str | None = None
    window_size: int | None = None
    horizon: int | None = None
    feature_columns: list[str] | None = None
    usage_count: int
    last_used_at: datetime | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PreprocessPipelineListItem(BaseModel):
    """Schema for pipeline list items."""

    id: int
    name: str
    description: str | None = None
    owner_id: int | None = None
    usage_count: int
    last_used_at: datetime | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PreprocessPipelineListResponse(BaseModel):
    """Paginated response for pipeline list."""

    items: list[PreprocessPipelineListItem]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)
