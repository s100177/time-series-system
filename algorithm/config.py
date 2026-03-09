from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any, Literal


ModelName = Literal["informer", "autoformer", "transformer"]


@dataclass(slots=True)
class DataConfig:
    csv_path: str
    timestamp_col: str = "timestamp"
    target_cols: list[str] = field(default_factory=lambda: ["value"])
    feature_cols: list[str] = field(default_factory=list)
    seq_len: int = 48
    label_len: int = 24
    pred_len: int = 24
    train_ratio: float = 0.7
    val_ratio: float = 0.2
    batch_size: int = 32
    num_workers: int = 0
    drop_last: bool = False


@dataclass(slots=True)
class ModelConfig:
    model_name: ModelName = "transformer"
    d_model: int = 64
    n_heads: int = 4
    e_layers: int = 2
    d_layers: int = 1
    d_ff: int = 128
    dropout: float = 0.1
    activation: Literal["relu", "gelu"] = "gelu"
    factor: int = 5
    moving_avg: int = 25
    output_attention: bool = False


@dataclass(slots=True)
class TrainingConfig:
    epochs: int = 5
    learning_rate: float = 1e-3
    weight_decay: float = 1e-4
    patience: int = 3
    amp: bool = True
    grad_clip: float | None = 1.0
    device: str = "auto"
    seed: int = 42
    use_data_parallel: bool = True
    output_dir: str = "algorithm/artifacts"
    log_interval: int = 10


@dataclass(slots=True)
class ExperimentConfig:
    data: DataConfig
    model: ModelConfig = field(default_factory=ModelConfig)
    training: TrainingConfig = field(default_factory=TrainingConfig)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ExperimentConfig":
        return cls(
            data=DataConfig(**payload["data"]),
            model=ModelConfig(**payload.get("model", {})),
            training=TrainingConfig(**payload.get("training", {})),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> "ExperimentConfig":
        with Path(path).open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return cls.from_dict(payload)

    def to_json(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
