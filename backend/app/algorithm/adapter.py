from __future__ import annotations

from pathlib import Path
from typing import Any


def train(
    *,
    model_type: str,
    dataset_ref: dict[str, Any],
    train_config: dict[str, Any],
    runtime_config: dict[str, Any] | None = None,
    output_dir: Path,
) -> dict[str, Any]:
    from algorithm.tslib_adapter import TSLibAdapter

    payload = dict(train_config or {})
    if runtime_config:
        payload.update({k: v for k, v in runtime_config.items() if k not in payload})

    result = TSLibAdapter.train(
        model_type=model_type,
        dataset_ref=dataset_ref,
        train_config=payload,
        output_dir=output_dir,
    )
    return {
        "model_file_uri": result.model_file_uri,
        "config_snapshot_uri": result.config_snapshot_uri,
        "log_uri": result.log_uri,
        "train_metrics": result.metrics,
        "framework": "pytorch",
        "framework_version": "2.x",
    }
