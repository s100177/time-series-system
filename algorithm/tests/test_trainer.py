from __future__ import annotations

import pandas as pd

from algorithm.config import DataConfig, ExperimentConfig, ModelConfig, TrainingConfig
from algorithm.datasets import create_dataloaders
from algorithm.engine import Trainer


def test_training_end_to_end(tmp_path) -> None:
    rows = 128
    frame = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=rows, freq="H"),
            "value": [float(index) for index in range(rows)],
            "feature": [float((index * 3) % 11) for index in range(rows)],
        }
    )
    csv_path = tmp_path / "series.csv"
    frame.to_csv(csv_path, index=False)

    config = ExperimentConfig(
        data=DataConfig(
            csv_path=str(csv_path),
            target_cols=["value"],
            feature_cols=["feature"],
            seq_len=24,
            label_len=12,
            pred_len=6,
            batch_size=8,
        ),
        model=ModelConfig(model_name="transformer", d_model=16, n_heads=4, e_layers=1, d_layers=1, d_ff=32),
        training=TrainingConfig(
            epochs=2,
            patience=2,
            amp=False,
            learning_rate=1e-3,
            output_dir=str(tmp_path / "artifacts"),
            device="cpu",
        ),
    )

    train_loader, val_loader, test_loader = create_dataloaders(config.data)
    trainer = Trainer(config)
    model, history = trainer.fit(train_loader, val_loader, test_loader)

    assert history.best_checkpoint is not None
    assert history.test_metrics is not None
    assert len(history.train_losses) >= 1
    predictions = trainer.predict(model, test_loader)
    assert predictions.ndim == 3
