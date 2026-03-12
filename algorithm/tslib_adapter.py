from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch

from .config import DataConfig, ExperimentConfig, ModelConfig, TrainingConfig
from .datasets import build_time_features, create_dataloaders
from .engine import Trainer
from .metrics import mae, mape, mse
from .models.factory import build_model


@dataclass(slots=True)
class DatasetRef:
    dataset_version_id: int | str
    csv_path: str
    time_column: str
    target_columns: list[str]
    feature_columns: list[str]
    preprocess_snapshot: dict[str, Any]


@dataclass(slots=True)
class TrainResult:
    model_file_uri: str
    config_snapshot_uri: str
    log_uri: str
    metrics: dict[str, float | str]


@dataclass(slots=True)
class PredictResult:
    prediction_points: list[dict[str, str | float]]
    summary_metrics: dict[str, float]
    warnings: list[str]


class _DefaultPredictor:
    """TS-Lib predictor wrapper using checkpoint + config snapshot."""

    def __init__(self, device: torch.device) -> None:
        self.device = device

    def predict(
        self,
        *,
        model_type: str,
        model_ref: dict[str, Any],
        input_data: list[dict[str, Any]],
        predict_config: dict[str, Any],
    ) -> PredictResult:
        model_file_uri = model_ref.get("model_file_uri")
        if not model_file_uri:
            raise ValueError("model_ref.model_file_uri is required")

        checkpoint = torch.load(model_file_uri, map_location=self.device)
        config_payload = model_ref.get("config_snapshot") or self._load_config_snapshot(model_ref)
        exp_config = ExperimentConfig.from_dict(config_payload["experiment_config"])
        scaler_payload = config_payload["scaler"]
        target_mean = np.asarray(scaler_payload["target_mean"], dtype=np.float32)
        target_std = np.asarray(scaler_payload["target_std"], dtype=np.float32)
        feature_mean = np.asarray(scaler_payload["feature_mean"], dtype=np.float32)
        feature_std = np.asarray(scaler_payload["feature_std"], dtype=np.float32)

        model = build_model(
            ModelConfig(model_name=model_type, **{k: v for k, v in asdict(exp_config.model).items() if k != "model_name"}),
            input_dim=len(config_payload["columns"]["all"]),
            time_dim=5,
            target_dim=len(config_payload["columns"]["target"]),
            pred_len=exp_config.data.pred_len,
        ).to(self.device)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()

        values_df = self._prepare_input_frame(input_data, config_payload)
        x_enc_np, x_dec_np, x_mark_enc_np, x_mark_dec_np, future_ts = self._build_model_inputs(
            values_df=values_df,
            exp_config=exp_config,
            predict_config=predict_config,
        )

        x_enc = torch.from_numpy(self._standardize(x_enc_np, feature_mean, feature_std)).unsqueeze(0).to(self.device)
        x_dec = torch.from_numpy(self._standardize(x_dec_np, feature_mean, feature_std)).unsqueeze(0).to(self.device)
        x_mark_enc = torch.from_numpy(x_mark_enc_np).unsqueeze(0).to(self.device)
        x_mark_dec = torch.from_numpy(x_mark_dec_np).unsqueeze(0).to(self.device)

        with torch.no_grad():
            outputs = model(x_enc, x_mark_enc, x_dec, x_mark_dec).detach().cpu().numpy()[0]

        y_pred = outputs * target_std + target_mean
        prediction_points = [
            {"ts": ts.isoformat(), "value": float(value)}
            for ts, value in zip(future_ts, y_pred[:, 0], strict=False)
        ]

        warnings: list[str] = []
        if predict_config.get("return_multi_target") is not True and y_pred.shape[1] > 1:
            warnings.append("multiple targets predicted; only first target returned in prediction_points")

        summary_metrics: dict[str, float] = {}
        if "y_true" in predict_config and predict_config["y_true"] is not None:
            y_true = np.asarray(predict_config["y_true"], dtype=np.float32)
            y_true_t = torch.from_numpy(y_true)
            y_pred_t = torch.from_numpy(y_pred)
            summary_metrics = TSLibAdapter.evaluate(
                y_true_t,
                y_pred_t,
                metrics=["mae", "mse", "rmse", "mape"],
            )

        return PredictResult(
            prediction_points=prediction_points,
            summary_metrics=summary_metrics,
            warnings=warnings,
        )

    @staticmethod
    def _standardize(values: np.ndarray, mean: np.ndarray, std: np.ndarray) -> np.ndarray:
        std_safe = np.where(std < 1e-6, 1.0, std)
        return ((values - mean) / std_safe).astype(np.float32)

    @staticmethod
    def _load_config_snapshot(model_ref: dict[str, Any]) -> dict[str, Any]:
        config_snapshot_uri = model_ref.get("config_snapshot_uri")
        if not config_snapshot_uri:
            raise ValueError("model_ref.config_snapshot_uri is required")
        with Path(config_snapshot_uri).open("r", encoding="utf-8") as handle:
            return json.load(handle)

    @staticmethod
    def _prepare_input_frame(input_data: list[dict[str, Any]], config_snapshot: dict[str, Any]) -> pd.DataFrame:
        if not input_data:
            raise ValueError("input_data must not be empty")
        rows: list[dict[str, Any]] = []
        all_columns = config_snapshot["columns"]["all"]
        for point in input_data:
            values = point.get("values") or {}
            row: dict[str, Any] = {"ts": pd.to_datetime(point["ts"])}
            for col in all_columns:
                row[col] = float(values.get(col, 0.0))
            rows.append(row)
        frame = pd.DataFrame(rows).sort_values("ts").reset_index(drop=True)
        return frame

    @staticmethod
    def _build_model_inputs(
        *,
        values_df: pd.DataFrame,
        exp_config: ExperimentConfig,
        predict_config: dict[str, Any],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[pd.Timestamp]]:
        seq_len = int(predict_config.get("seq_len", exp_config.data.seq_len))
        label_len = int(predict_config.get("label_len", exp_config.data.label_len))
        pred_len = int(predict_config.get("pred_len", exp_config.data.pred_len))
        if len(values_df) < seq_len:
            raise ValueError(f"input_data requires at least {seq_len} points")

        all_columns = [*exp_config.data.target_cols, *exp_config.data.feature_cols]
        recent = values_df.iloc[-seq_len:].copy()
        enc_values = recent[all_columns].to_numpy(dtype=np.float32)

        dec_history = values_df.iloc[-label_len:].copy()
        last_ts = values_df["ts"].iloc[-1]
        freq = predict_config.get("freq")
        if freq is None:
            freq = (values_df["ts"].iloc[-1] - values_df["ts"].iloc[-2]) if len(values_df) >= 2 else pd.Timedelta(hours=1)
        if isinstance(freq, str):
            step = pd.tseries.frequencies.to_offset(freq)
            future_ts = [last_ts + step * (idx + 1) for idx in range(pred_len)]
        else:
            future_ts = [last_ts + freq * (idx + 1) for idx in range(pred_len)]

        future_rows: list[dict[str, Any]] = []
        last_row_values = dec_history[all_columns].iloc[-1].to_dict()
        for ts in future_ts:
            next_row = {"ts": ts}
            next_row.update(last_row_values)
            future_rows.append(next_row)
        future_df = pd.DataFrame(future_rows)

        dec_full = pd.concat([dec_history[["ts", *all_columns]], future_df[["ts", *all_columns]]], ignore_index=True)
        dec_values = dec_full[all_columns].to_numpy(dtype=np.float32)

        enc_marks = build_time_features(recent["ts"])
        dec_marks = build_time_features(dec_full["ts"])

        return enc_values, dec_values, enc_marks, dec_marks, future_ts


class TSLibAdapter:
    _registry: dict[str, tuple[type[Trainer], type[_DefaultPredictor]]] = {}

    @classmethod
    def register_model(cls, model_type: str, trainer_cls, predictor_cls) -> None:
        key = model_type.lower().strip()
        cls._registry[key] = (trainer_cls, predictor_cls)

    @classmethod
    def build_training_dataset(cls, dataset_version_id, preprocess_snapshot) -> DatasetRef:
        snapshot = dict(preprocess_snapshot or {})
        csv_path = snapshot.get("processed_file_uri") or snapshot.get("raw_file_uri")
        if not csv_path:
            raise ValueError("preprocess_snapshot must provide processed_file_uri or raw_file_uri")

        return DatasetRef(
            dataset_version_id=dataset_version_id,
            csv_path=str(csv_path),
            time_column=str(snapshot.get("time_column", "timestamp")),
            target_columns=list(snapshot.get("target_columns") or ["value"]),
            feature_columns=list(snapshot.get("feature_columns") or []),
            preprocess_snapshot=snapshot,
        )

    @classmethod
    def train(
        cls,
        model_type,
        dataset_ref,
        train_config,
        *,
        output_dir: str | Path | None = None,
    ) -> TrainResult:
        model_key = str(model_type).lower().strip()
        if model_key not in cls._registry:
            raise ValueError(f"unsupported model_type: {model_type}")

        dataset = cls._normalize_dataset_ref(dataset_ref)
        normalized_cfg = cls._normalize_train_config(train_config)
        job_id = str(normalized_cfg.get("job_id") or dataset.preprocess_snapshot.get("job_id") or dataset.dataset_version_id)

        if output_dir is None:
            output_root = Path(__file__).resolve().parents[1] / "storage" / "models" / model_key / job_id
        else:
            output_root = Path(output_dir)
        output_root.mkdir(parents=True, exist_ok=True)

        exp_config = ExperimentConfig(
            data=DataConfig(
                csv_path=dataset.csv_path,
                timestamp_col=dataset.time_column,
                target_cols=dataset.target_columns,
                feature_cols=dataset.feature_columns,
                seq_len=int(normalized_cfg["seq_len"]),
                label_len=int(normalized_cfg["label_len"]),
                pred_len=int(normalized_cfg["pred_len"]),
                batch_size=int(normalized_cfg["batch_size"]),
            ),
            model=ModelConfig(model_name=model_key),
            training=TrainingConfig(
                epochs=int(normalized_cfg["epochs"]),
                learning_rate=float(normalized_cfg["learning_rate"]),
                device=str(normalized_cfg["device"]),
                amp=False,
                output_dir=str(output_root),
            ),
        )

        train_loader, val_loader, test_loader = create_dataloaders(exp_config.data)
        trainer_cls, _ = cls._registry[model_key]
        trainer = trainer_cls(exp_config)
        model, history = trainer.fit(train_loader, val_loader, test_loader)
        predictions = trainer.predict(model, test_loader)

        y_true_tensors = [batch["y"] for batch in test_loader]
        y_true = torch.cat(y_true_tensors, dim=0) if y_true_tensors else torch.empty(0)
        metric_values = cls.evaluate(y_true, predictions, metrics=["mae", "mse", "rmse", "mape"])

        loss_curve_path = output_root / "loss_curve.json"
        loss_curve_path.write_text(
            json.dumps(
                {
                    "train_losses": history.train_losses,
                    "val_losses": history.val_losses,
                },
                ensure_ascii=True,
                indent=2,
            ),
            encoding="utf-8",
        )
        metric_values["loss_curve_path"] = str(loss_curve_path)

        log_uri = output_root / "train.log"
        log_uri.write_text(
            "\n".join(
                [
                    f"model_type={model_key}",
                    f"dataset_version_id={dataset.dataset_version_id}",
                    f"epochs={normalized_cfg['epochs']}",
                    f"best_checkpoint={history.best_checkpoint}",
                ]
            ),
            encoding="utf-8",
        )

        config_snapshot_uri = output_root / "config_snapshot.json"
        config_snapshot = {
            "experiment_config": exp_config.to_dict(),
            "columns": {
                "target": dataset.target_columns,
                "feature": dataset.feature_columns,
                "all": [*dataset.target_columns, *dataset.feature_columns],
            },
            "scaler": {
                "feature_mean": train_loader.dataset.scaler.mean.tolist(),
                "feature_std": train_loader.dataset.scaler.std.tolist(),
                "target_mean": train_loader.dataset.scaler.mean[: len(dataset.target_columns)].tolist(),
                "target_std": train_loader.dataset.scaler.std[: len(dataset.target_columns)].tolist(),
            },
            "train_config": normalized_cfg,
            "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        config_snapshot_uri.write_text(json.dumps(config_snapshot, ensure_ascii=True, indent=2), encoding="utf-8")

        model_file_uri = Path(history.best_checkpoint) if history.best_checkpoint else (output_root / f"{model_key}_best.pt")

        return TrainResult(
            model_file_uri=str(model_file_uri),
            config_snapshot_uri=str(config_snapshot_uri),
            log_uri=str(log_uri),
            metrics={
                "mae": float(metric_values["mae"]),
                "mse": float(metric_values["mse"]),
                "rmse": float(metric_values["rmse"]),
                "mape": float(metric_values["mape"]),
                "loss_curve_path": str(metric_values["loss_curve_path"]),
            },
        )

    @classmethod
    def predict(cls, model_type, model_ref, input_data, predict_config) -> PredictResult:
        model_key = str(model_type).lower().strip()
        if model_key not in cls._registry:
            raise ValueError(f"unsupported model_type: {model_type}")

        _, predictor_cls = cls._registry[model_key]
        requested_device = str((predict_config or {}).get("device", "cpu"))
        device = torch.device(requested_device if requested_device != "auto" else ("cuda" if torch.cuda.is_available() else "cpu"))
        predictor = predictor_cls(device=device)
        model_ref_dict = cls._normalize_model_ref(model_ref)
        return predictor.predict(
            model_type=model_key,
            model_ref=model_ref_dict,
            input_data=list(input_data),
            predict_config=dict(predict_config or {}),
        )

    @staticmethod
    def evaluate(y_true, y_pred, metrics: list[str]) -> dict:
        y_true_t = TSLibAdapter._to_tensor(y_true)
        y_pred_t = TSLibAdapter._to_tensor(y_pred)
        available = {
            "mae": lambda: float(mae(y_pred_t, y_true_t).item()),
            "mse": lambda: float(mse(y_pred_t, y_true_t).item()),
            "rmse": lambda: float(torch.sqrt(mse(y_pred_t, y_true_t)).item()),
            "mape": lambda: float(mape(y_pred_t, y_true_t).item()),
        }
        results: dict[str, float] = {}
        for metric_name in metrics:
            key = metric_name.lower().strip()
            if key not in available:
                raise ValueError(f"unsupported metric: {metric_name}")
            results[key] = available[key]()
        return results

    @staticmethod
    def _to_tensor(value: Any) -> torch.Tensor:
        if isinstance(value, torch.Tensor):
            return value.float()
        if isinstance(value, np.ndarray):
            return torch.from_numpy(value).float()
        return torch.tensor(value, dtype=torch.float32)

    @staticmethod
    def _normalize_model_ref(model_ref: Any) -> dict[str, Any]:
        if isinstance(model_ref, str):
            return {"model_file_uri": model_ref}
        if isinstance(model_ref, Path):
            return {"model_file_uri": str(model_ref)}
        return dict(model_ref)

    @staticmethod
    def _normalize_dataset_ref(dataset_ref: Any) -> DatasetRef:
        if isinstance(dataset_ref, DatasetRef):
            return dataset_ref
        payload = dict(dataset_ref)
        return DatasetRef(
            dataset_version_id=payload.get("dataset_version_id", "unknown"),
            csv_path=str(payload.get("processed_file_uri") or payload.get("raw_file_uri") or payload["csv_path"]),
            time_column=str(payload.get("time_column", "timestamp")),
            target_columns=list(payload.get("target_columns") or ["value"]),
            feature_columns=list(payload.get("feature_columns") or []),
            preprocess_snapshot=payload,
        )

    @staticmethod
    def _normalize_train_config(train_config: dict[str, Any]) -> dict[str, Any]:
        payload = dict(train_config or {})
        return {
            "seq_len": int(payload.get("seq_len", 96)),
            "label_len": int(payload.get("label_len", 48)),
            "pred_len": int(payload.get("pred_len", 24)),
            "batch_size": int(payload.get("batch_size", 32)),
            "epochs": int(payload.get("epochs", 10)),
            "learning_rate": float(payload.get("learning_rate", 1e-3)),
            "device": str(payload.get("device", "cpu")),
            "job_id": payload.get("job_id"),
        }


for _model_name in ("informer", "autoformer", "transformer"):
    TSLibAdapter.register_model(_model_name, Trainer, _DefaultPredictor)


__all__ = [
    "DatasetRef",
    "PredictResult",
    "TSLibAdapter",
    "TrainResult",
]
