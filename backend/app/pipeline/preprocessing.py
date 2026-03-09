from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from app.pipeline.exceptions import DataValidationError
from app.pipeline.types import PreprocessingConfig

try:
    from sklearn.preprocessing import MinMaxScaler, RobustScaler, StandardScaler
except ModuleNotFoundError:  # pragma: no cover - exercised when optional deps are absent
    StandardScaler = MinMaxScaler = RobustScaler = None  # type: ignore[assignment]


@dataclass(slots=True)
class FittedPreprocessingState:
    fill_values: dict[str, Any]
    numeric_columns: list[str]
    scaler: Any | None = None


class _FallbackStandardScaler:
    def fit(self, values: np.ndarray) -> "_FallbackStandardScaler":
        self.mean_ = values.mean(axis=0)
        self.scale_ = values.std(axis=0, ddof=0)
        self.scale_[self.scale_ == 0] = 1.0
        return self

    def transform(self, values: np.ndarray) -> np.ndarray:
        return (values - self.mean_) / self.scale_


class _FallbackMinMaxScaler:
    def fit(self, values: np.ndarray) -> "_FallbackMinMaxScaler":
        self.min_ = values.min(axis=0)
        self.max_ = values.max(axis=0)
        self.range_ = self.max_ - self.min_
        self.range_[self.range_ == 0] = 1.0
        return self

    def transform(self, values: np.ndarray) -> np.ndarray:
        return (values - self.min_) / self.range_


class _FallbackRobustScaler:
    def fit(self, values: np.ndarray) -> "_FallbackRobustScaler":
        self.center_ = np.median(values, axis=0)
        q1 = np.quantile(values, 0.25, axis=0)
        q3 = np.quantile(values, 0.75, axis=0)
        self.scale_ = q3 - q1
        self.scale_[self.scale_ == 0] = 1.0
        return self

    def transform(self, values: np.ndarray) -> np.ndarray:
        return (values - self.center_) / self.scale_


class DataPreprocessor:
    def fit(self, frame: pd.DataFrame, config: PreprocessingConfig) -> FittedPreprocessingState:
        working_frame = frame.copy()
        numeric_columns = self._resolve_feature_columns(working_frame, config.feature_columns)
        if not numeric_columns:
            return FittedPreprocessingState(fill_values={}, numeric_columns=[], scaler=None)

        fill_values = self._build_fill_values(working_frame, numeric_columns, config)
        working_frame.loc[:, numeric_columns] = working_frame.loc[:, numeric_columns].fillna(fill_values)
        scaler = self._fit_scaler(working_frame, numeric_columns, config)
        return FittedPreprocessingState(
            fill_values=fill_values,
            numeric_columns=numeric_columns,
            scaler=scaler,
        )

    def transform(
        self,
        frame: pd.DataFrame,
        config: PreprocessingConfig,
        state: FittedPreprocessingState | None = None,
    ) -> pd.DataFrame:
        transformed = frame.copy()
        state = state or self.fit(transformed, config)

        if not state.numeric_columns:
            return transformed

        transformed = self._handle_missing_values(transformed, state, config)
        transformed = self._handle_outliers(transformed, state.numeric_columns, config)
        transformed = self._normalize(transformed, state, config)
        return transformed.reset_index(drop=True)

    def fit_transform(self, frame: pd.DataFrame, config: PreprocessingConfig) -> tuple[pd.DataFrame, FittedPreprocessingState]:
        state = self.fit(frame, config)
        return self.transform(frame=frame, config=config, state=state), state

    def _build_fill_values(
        self,
        frame: pd.DataFrame,
        numeric_columns: list[str],
        config: PreprocessingConfig,
    ) -> dict[str, Any]:
        if config.missing_strategy == "constant":
            return {column: config.fill_value for column in numeric_columns}
        if config.missing_strategy == "mean":
            return frame[numeric_columns].mean(numeric_only=True).to_dict()
        if config.missing_strategy == "median":
            return frame[numeric_columns].median(numeric_only=True).to_dict()
        if config.missing_strategy == "mode":
            modes = frame[numeric_columns].mode(dropna=True)
            return {} if modes.empty else modes.iloc[0].to_dict()
        return {}

    def _handle_missing_values(
        self,
        frame: pd.DataFrame,
        state: FittedPreprocessingState,
        config: PreprocessingConfig,
    ) -> pd.DataFrame:
        if config.missing_strategy == "drop":
            return frame.dropna().copy()
        if config.missing_strategy == "forward_fill":
            frame.loc[:, state.numeric_columns] = frame.loc[:, state.numeric_columns].ffill()
            return frame
        if config.missing_strategy == "backward_fill":
            frame.loc[:, state.numeric_columns] = frame.loc[:, state.numeric_columns].bfill()
            return frame

        frame.loc[:, state.numeric_columns] = frame.loc[:, state.numeric_columns].fillna(state.fill_values)
        return frame

    def _handle_outliers(
        self,
        frame: pd.DataFrame,
        numeric_columns: list[str],
        config: PreprocessingConfig,
    ) -> pd.DataFrame:
        if config.outlier_strategy == "none" or not numeric_columns:
            return frame

        if config.outlier_strategy == "zscore":
            means = frame[numeric_columns].mean()
            stds = frame[numeric_columns].std(ddof=0).replace(0, 1)
            z_scores = ((frame[numeric_columns] - means) / stds).abs()
            mask = (z_scores <= config.outlier_threshold).all(axis=1)
        elif config.outlier_strategy == "iqr":
            q1 = frame[numeric_columns].quantile(0.25)
            q3 = frame[numeric_columns].quantile(0.75)
            iqr = (q3 - q1).replace(0, 1)
            lower = q1 - config.outlier_threshold * iqr
            upper = q3 + config.outlier_threshold * iqr
            mask = frame[numeric_columns].ge(lower).all(axis=1) & frame[numeric_columns].le(upper).all(axis=1)
        else:
            raise DataValidationError(f"Unsupported outlier strategy: {config.outlier_strategy}")

        if config.drop_outliers:
            return frame.loc[mask].copy()

        clipped = frame.copy()
        clipped.loc[~mask, numeric_columns] = np.nan
        clipped.loc[:, numeric_columns] = clipped.loc[:, numeric_columns].ffill().bfill()
        return clipped

    def _normalize(
        self,
        frame: pd.DataFrame,
        state: FittedPreprocessingState,
        config: PreprocessingConfig,
    ) -> pd.DataFrame:
        if config.normalization == "none" or state.scaler is None:
            return frame

        values = frame[state.numeric_columns].to_numpy(dtype=float)
        frame.loc[:, state.numeric_columns] = state.scaler.transform(values)
        return frame

    def _fit_scaler(
        self,
        frame: pd.DataFrame,
        numeric_columns: list[str],
        config: PreprocessingConfig,
    ) -> Any | None:
        if config.normalization == "none" or not numeric_columns:
            return None

        scaler = self._create_scaler(config.normalization)
        values = frame[numeric_columns].to_numpy(dtype=float)
        scaler.fit(values)
        return scaler

    @staticmethod
    def _create_scaler(strategy: str) -> Any:
        if strategy == "standard":
            return StandardScaler() if StandardScaler is not None else _FallbackStandardScaler()
        if strategy == "minmax":
            return MinMaxScaler() if MinMaxScaler is not None else _FallbackMinMaxScaler()
        if strategy == "robust":
            return RobustScaler() if RobustScaler is not None else _FallbackRobustScaler()
        raise DataValidationError(f"Unsupported normalization strategy: {strategy}")

    @staticmethod
    def _resolve_feature_columns(frame: pd.DataFrame, feature_columns: list[str] | None) -> list[str]:
        if feature_columns is None:
            columns = frame.select_dtypes(include=["number"]).columns.tolist()
        else:
            columns = feature_columns

        missing_columns = [column for column in columns if column not in frame.columns]
        if missing_columns:
            raise DataValidationError(f"Feature columns not found: {missing_columns}")
        return columns
