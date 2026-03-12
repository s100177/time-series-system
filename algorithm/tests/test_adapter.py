from __future__ import annotations

import pandas as pd

from algorithm.tslib_adapter import DatasetRef, TSLibAdapter


def _build_series(rows: int = 180) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=rows, freq="h"),
            "value": [float(index * 0.2 + (index % 5) * 0.1) for index in range(rows)],
            "feature": [float((index * 3) % 11) for index in range(rows)],
        }
    )


def test_adapter_train_predict(tmp_path) -> None:
    frame = _build_series()
    csv_path = tmp_path / "processed.csv"
    frame.to_csv(csv_path, index=False)

    dataset_ref = DatasetRef(
        dataset_version_id=101,
        csv_path=str(csv_path),
        time_column="timestamp",
        target_columns=["value"],
        feature_columns=["feature"],
        preprocess_snapshot={"job_id": "job-101"},
    )

    train_result = TSLibAdapter.train(
        model_type="transformer",
        dataset_ref=dataset_ref,
        train_config={
            "seq_len": 24,
            "label_len": 12,
            "pred_len": 6,
            "batch_size": 8,
            "epochs": 1,
            "learning_rate": 1e-3,
            "device": "cpu",
            "job_id": "job-101",
        },
        output_dir=tmp_path / "models" / "transformer" / "job-101",
    )

    assert train_result.model_file_uri
    assert train_result.config_snapshot_uri
    assert train_result.log_uri
    assert set(["mae", "mse", "rmse", "mape", "loss_curve_path"]).issubset(train_result.metrics.keys())

    input_points = []
    for _, row in frame.tail(48).iterrows():
        input_points.append(
            {
                "ts": row["timestamp"].isoformat(),
                "values": {
                    "value": float(row["value"]),
                    "feature": float(row["feature"]),
                },
            }
        )

    predict_result = TSLibAdapter.predict(
        model_type="transformer",
        model_ref={
            "model_file_uri": train_result.model_file_uri,
            "config_snapshot_uri": train_result.config_snapshot_uri,
        },
        input_data=input_points,
        predict_config={
            "seq_len": 24,
            "label_len": 12,
            "pred_len": 6,
            "device": "cpu",
            "y_true": frame["value"].tail(6).to_numpy().reshape(6, 1),
        },
    )

    assert len(predict_result.prediction_points) == 6
    assert "mse" in predict_result.summary_metrics
    assert "mae" in predict_result.summary_metrics
    assert "mape" in predict_result.summary_metrics
    assert "rmse" in predict_result.summary_metrics
