from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pandas as pd


SourceType = Literal["csv", "excel", "database", "api"]
MissingStrategy = Literal["drop", "mean", "median", "mode", "forward_fill", "backward_fill", "constant"]
OutlierStrategy = Literal["none", "zscore", "iqr"]
NormalizationStrategy = Literal["none", "standard", "minmax", "robust"]


@dataclass(slots=True)
class APIPaginationConfig:
    page_param: str = "page"
    page_size_param: str = "page_size"
    start_page: int = 1
    page_size: int = 1000
    max_pages: int = 100
    results_path: tuple[str, ...] = ("data",)


@dataclass(slots=True)
class DataSourceConfig:
    source_type: SourceType
    path: Path | None = None
    url: str | None = None
    connection_uri: str | None = None
    query: str | None = None
    table_name: str | None = None
    request_method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    request_timeout: int = 30
    sheet_name: str | int = 0
    chunk_size: int | None = None
    pagination: APIPaginationConfig | None = None
    json_normalize_record_path: str | None = None
    dtype: dict[str, Any] | None = None


@dataclass(slots=True)
class PreprocessingConfig:
    missing_strategy: MissingStrategy = "mean"
    fill_value: Any | None = None
    outlier_strategy: OutlierStrategy = "none"
    outlier_threshold: float = 3.0
    normalization: NormalizationStrategy = "standard"
    feature_columns: list[str] | None = None
    drop_outliers: bool = False


@dataclass(slots=True)
class FeatureEngineeringConfig:
    time_column: str
    lag_features: dict[str, list[int]] = field(default_factory=dict)
    rolling_windows: dict[str, list[int]] = field(default_factory=dict)
    statistics_columns: list[str] = field(default_factory=list)
    datetime_format: str | None = None
    include_calendar_features: bool = True
    drop_na_from_features: bool = False


@dataclass(slots=True)
class CachePayload:
    key: str
    ttl_seconds: int | None = None


@dataclass(slots=True)
class PipelineResult:
    frame: pd.DataFrame
    cache_key: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
