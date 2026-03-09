from __future__ import annotations

import pandas as pd

from app.pipeline.exceptions import DataValidationError
from app.pipeline.types import FeatureEngineeringConfig


class FeatureEngineer:
    def transform(self, frame: pd.DataFrame, config: FeatureEngineeringConfig) -> pd.DataFrame:
        if config.time_column not in frame.columns:
            raise DataValidationError(f"Time column '{config.time_column}' was not found.")

        featured = frame.copy()
        featured = featured.assign(
            **{
                config.time_column: pd.to_datetime(
                    featured[config.time_column],
                    format=config.datetime_format,
                    errors="coerce",
                )
            }
        )
        featured = featured.sort_values(config.time_column).reset_index(drop=True)

        if config.include_calendar_features:
            featured = self._add_time_features(featured, config.time_column)

        featured = self._add_lag_features(featured, config.lag_features)
        featured = self._add_rolling_features(featured, config.rolling_windows)
        featured = self._add_statistics_features(featured, config.statistics_columns)

        if config.drop_na_from_features:
            featured = featured.dropna().reset_index(drop=True)
        return featured

    @staticmethod
    def _add_time_features(frame: pd.DataFrame, time_column: str) -> pd.DataFrame:
        timestamps = frame[time_column].dt
        frame["year"] = timestamps.year
        frame["month"] = timestamps.month
        frame["day"] = timestamps.day
        frame["day_of_week"] = timestamps.dayofweek
        frame["hour"] = timestamps.hour
        frame["is_weekend"] = timestamps.dayofweek.isin([5, 6]).astype(int)
        return frame

    @staticmethod
    def _add_lag_features(frame: pd.DataFrame, lag_features: dict[str, list[int]]) -> pd.DataFrame:
        for column, lags in lag_features.items():
            if column not in frame.columns:
                raise DataValidationError(f"Lag feature source column '{column}' was not found.")
            for lag in lags:
                if lag <= 0:
                    raise DataValidationError("Lag values must be positive integers.")
                frame[f"{column}_lag_{lag}"] = frame[column].shift(lag)
        return frame

    @staticmethod
    def _add_rolling_features(frame: pd.DataFrame, rolling_windows: dict[str, list[int]]) -> pd.DataFrame:
        for column, windows in rolling_windows.items():
            if column not in frame.columns:
                raise DataValidationError(f"Rolling feature source column '{column}' was not found.")
            for window in windows:
                if window <= 0:
                    raise DataValidationError("Rolling window values must be positive integers.")
                frame[f"{column}_rolling_mean_{window}"] = frame[column].rolling(window=window).mean()
                frame[f"{column}_rolling_std_{window}"] = frame[column].rolling(window=window).std()
        return frame

    @staticmethod
    def _add_statistics_features(frame: pd.DataFrame, statistics_columns: list[str]) -> pd.DataFrame:
        if not statistics_columns:
            return frame

        missing_columns = [column for column in statistics_columns if column not in frame.columns]
        if missing_columns:
            raise DataValidationError(f"Statistics feature columns not found: {missing_columns}")

        stats_frame = frame[statistics_columns]
        frame["stat_row_mean"] = stats_frame.mean(axis=1)
        frame["stat_row_std"] = stats_frame.std(axis=1)
        frame["stat_row_min"] = stats_frame.min(axis=1)
        frame["stat_row_max"] = stats_frame.max(axis=1)
        return frame
