from __future__ import annotations

import pandas as pd

from algorithm.config import DataConfig
from algorithm.datasets import Split, TimeSeriesDataset, create_dataloaders


def build_frame(rows: int = 96) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=rows, freq="h"),
            "value": [float(index) for index in range(rows)],
            "feature": [float(index % 7) for index in range(rows)],
        }
    )


def test_dataset_window_shapes() -> None:
    frame = build_frame()
    config = DataConfig(
        csv_path="unused.csv",
        target_cols=["value"],
        feature_cols=["feature"],
        seq_len=24,
        label_len=12,
        pred_len=6,
    )
    dataset = TimeSeriesDataset(frame, config, Split.TRAIN)
    item = dataset[0]
    assert item["x_enc"].shape == (24, 2)
    assert item["x_dec"].shape == (18, 2)
    assert item["x_mark_enc"].shape == (24, 5)
    assert item["y"].shape == (6, 1)


def test_create_dataloaders(tmp_path) -> None:
    frame = build_frame()
    csv_path = tmp_path / "series.csv"
    frame.to_csv(csv_path, index=False)
    config = DataConfig(
        csv_path=str(csv_path),
        target_cols=["value"],
        feature_cols=["feature"],
        seq_len=24,
        label_len=12,
        pred_len=6,
        batch_size=4,
    )
    train_loader, val_loader, test_loader = create_dataloaders(config)
    assert len(train_loader.dataset) > 0
    assert len(val_loader.dataset) > 0
    assert len(test_loader.dataset) > 0
