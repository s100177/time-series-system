from __future__ import annotations

import argparse
from pathlib import Path

import torch
import torch.distributed as dist

from .config import ExperimentConfig
from .datasets import create_dataloaders
from .engine import Trainer
from .utils import is_distributed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train time-series forecasting models.")
    parser.add_argument("--config", type=str, required=True, help="Path to a JSON config file.")
    return parser.parse_args()


def maybe_init_distributed() -> None:
    if is_distributed() and dist.is_available() and not dist.is_initialized():
        dist.init_process_group(backend="nccl" if torch.cuda.is_available() else "gloo")


def main() -> None:
    args = parse_args()
    config = ExperimentConfig.from_json(args.config)
    maybe_init_distributed()
    train_loader, val_loader, test_loader = create_dataloaders(config.data, distributed=is_distributed())
    trainer = Trainer(config)
    _, history = trainer.fit(train_loader, val_loader, test_loader)
    if trainer.rank == 0:
        output = Path(config.training.output_dir) / "summary.txt"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            "\n".join(
                [
                    f"best_checkpoint={history.best_checkpoint}",
                    f"test_mse={history.test_metrics.mse if history.test_metrics else 'nan'}",
                    f"test_mae={history.test_metrics.mae if history.test_metrics else 'nan'}",
                    f"test_mape={history.test_metrics.mape if history.test_metrics else 'nan'}",
                ]
            ),
            encoding="utf-8",
        )
    if dist.is_available() and dist.is_initialized():
        dist.destroy_process_group()


if __name__ == "__main__":
    main()
