from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from torch import Tensor
from torch.utils.data import DataLoader, Dataset, DistributedSampler

from .config import DataConfig


class Split(StrEnum):
    TRAIN = "train"
    VAL = "val"
    TEST = "test"


@dataclass(slots=True)
class StandardScaler:
    mean: np.ndarray
    std: np.ndarray

    @classmethod
    def fit(cls, values: np.ndarray) -> "StandardScaler":
        mean = values.mean(axis=0)
        std = values.std(axis=0)
        std = np.where(std < 1e-6, 1.0, std)
        return cls(mean=mean, std=std)

    def transform(self, values: np.ndarray) -> np.ndarray:
        return (values - self.mean) / self.std

    def inverse_transform(self, values: np.ndarray) -> np.ndarray:
        return values * self.std + self.mean


def build_time_features(timestamps: pd.Series) -> np.ndarray:
    dt = pd.to_datetime(timestamps)
    features = np.stack(
        [
            dt.dt.month.to_numpy(dtype=np.float32) / 12.0,
            dt.dt.day.to_numpy(dtype=np.float32) / 31.0,
            dt.dt.weekday.to_numpy(dtype=np.float32) / 6.0,
            dt.dt.hour.to_numpy(dtype=np.float32) / 23.0,
            dt.dt.minute.to_numpy(dtype=np.float32) / 59.0,
        ],
        axis=1,
    )
    return np.nan_to_num(features, nan=0.0)


class TimeSeriesDataset(Dataset[dict[str, Tensor]]):
    def __init__(
        self,
        frame: pd.DataFrame,
        config: DataConfig,
        split: Split,
        scaler: StandardScaler | None = None,
    ) -> None:
        self.config = config
        self.split = split
        required_cols = [config.timestamp_col, *config.target_cols, *config.feature_cols]
        missing = [column for column in required_cols if column not in frame.columns]
        if missing:
            raise ValueError(f"missing required columns: {missing}")

        ordered = frame.sort_values(config.timestamp_col).reset_index(drop=True).copy()
        self.time_features = build_time_features(ordered[config.timestamp_col])
        values = ordered[config.target_cols + config.feature_cols].to_numpy(dtype=np.float32)
        target_values = ordered[config.target_cols].to_numpy(dtype=np.float32)

        n_rows = len(ordered)
        train_end = max(int(n_rows * config.train_ratio), config.seq_len + config.pred_len)
        val_end = max(train_end + int(n_rows * config.val_ratio), train_end + config.pred_len)
        val_end = min(val_end, n_rows)

        if scaler is None:
            scaler = StandardScaler.fit(values[:train_end])
        self.scaler = scaler
        scaled_values = self.scaler.transform(values).astype(np.float32)

        boundaries: dict[Split, tuple[int, int]] = {
            Split.TRAIN: (0, train_end),
            Split.VAL: (max(0, train_end - config.seq_len), val_end),
            Split.TEST: (max(0, val_end - config.seq_len), n_rows),
        }
        start, end = boundaries[split]
        self.values = scaled_values[start:end]
        self.targets = target_values[start:end]
        self.timestamps = self.time_features[start:end]
        self.start_offset = start
        self.window = config.seq_len + config.pred_len
        self.length = max(len(self.values) - self.window + 1, 0)

    @classmethod
    def from_csv(
        cls,
        path: str | Path,
        config: DataConfig,
        split: Split,
        scaler: StandardScaler | None = None,
    ) -> "TimeSeriesDataset":
        frame = pd.read_csv(path)
        return cls(frame=frame, config=config, split=split, scaler=scaler)

    @property
    def input_dim(self) -> int:
        return len(self.config.target_cols) + len(self.config.feature_cols)

    @property
    def target_dim(self) -> int:
        return len(self.config.target_cols)

    def __len__(self) -> int:
        return self.length

    def __getitem__(self, index: int) -> dict[str, Tensor]:
        if index < 0 or index >= self.length:
            raise IndexError(index)

        seq_end = index + self.config.seq_len
        label_start = seq_end - self.config.label_len
        pred_end = seq_end + self.config.pred_len

        seq_x = self.values[index:seq_end]
        seq_y = self.values[label_start:pred_end]
        seq_x_mark = self.timestamps[index:seq_end]
        seq_y_mark = self.timestamps[label_start:pred_end]
        target = self.targets[seq_end:pred_end]

        return {
            "x_enc": torch.from_numpy(seq_x),
            "x_mark_enc": torch.from_numpy(seq_x_mark),
            "x_dec": torch.from_numpy(seq_y),
            "x_mark_dec": torch.from_numpy(seq_y_mark),
            "y": torch.from_numpy(target),
        }


def _dataloader_kwargs(config: DataConfig, split: Split, distributed: bool) -> dict[str, Any]:
    return {
        "batch_size": config.batch_size,
        "shuffle": split == Split.TRAIN and not distributed,
        "num_workers": config.num_workers,
        "drop_last": config.drop_last and split == Split.TRAIN,
        "pin_memory": torch.cuda.is_available(),
    }


def create_dataloaders(
    config: DataConfig,
    distributed: bool = False,
) -> tuple[DataLoader[dict[str, Tensor]], DataLoader[dict[str, Tensor]], DataLoader[dict[str, Tensor]]]:
    train_dataset = TimeSeriesDataset.from_csv(config.csv_path, config, Split.TRAIN)
    val_dataset = TimeSeriesDataset.from_csv(config.csv_path, config, Split.VAL, scaler=train_dataset.scaler)
    test_dataset = TimeSeriesDataset.from_csv(config.csv_path, config, Split.TEST, scaler=train_dataset.scaler)

    train_sampler = DistributedSampler(train_dataset, shuffle=True) if distributed else None
    val_sampler = DistributedSampler(val_dataset, shuffle=False) if distributed else None
    test_sampler = DistributedSampler(test_dataset, shuffle=False) if distributed else None

    train_loader = DataLoader(
        train_dataset,
        sampler=train_sampler,
        **_dataloader_kwargs(config, Split.TRAIN, distributed),
    )
    val_loader = DataLoader(
        val_dataset,
        sampler=val_sampler,
        **_dataloader_kwargs(config, Split.VAL, distributed),
    )
    test_loader = DataLoader(
        test_dataset,
        sampler=test_sampler,
        **_dataloader_kwargs(config, Split.TEST, distributed),
    )
    return train_loader, val_loader, test_loader
