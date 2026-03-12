from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import torch
import torch.distributed as dist
from torch import Tensor, nn
from torch.nn.parallel import DataParallel, DistributedDataParallel
from torch.optim import AdamW
from torch.utils.data import DataLoader

from ..checkpoint import load_checkpoint, save_checkpoint
from ..config import ExperimentConfig
from ..metrics import MetricResult, compute_metrics, mse
from ..models import build_model
from ..utils import is_distributed, resolve_device, set_seed


@dataclass(slots=True)
class EpochSummary:
    loss: float
    metrics: MetricResult


@dataclass(slots=True)
class TrainingHistory:
    train_losses: list[float] = field(default_factory=list)
    val_losses: list[float] = field(default_factory=list)
    best_checkpoint: str | None = None
    test_metrics: MetricResult | None = None


class Trainer:
    def __init__(self, config: ExperimentConfig) -> None:
        self.config = config
        set_seed(config.training.seed)
        self.device = resolve_device(config.training.device)
        self.distributed = is_distributed() and dist.is_available()
        self.rank = int(dist.get_rank()) if self.distributed and dist.is_initialized() else 0

    def setup_model(self, input_dim: int, time_dim: int, target_dim: int) -> nn.Module:
        model = build_model(
            self.config.model,
            input_dim=input_dim,
            time_dim=time_dim,
            target_dim=target_dim,
            pred_len=self.config.data.pred_len,
        ).to(self.device)
        if self.distributed and dist.is_initialized():
            model = DistributedDataParallel(model, device_ids=[self.device.index] if self.device.type == "cuda" else None)
        elif self.device.type == "cuda" and torch.cuda.device_count() > 1 and self.config.training.use_data_parallel:
            model = DataParallel(model)
        return model

    def _move_batch(self, batch: dict[str, Tensor]) -> dict[str, Tensor]:
        return {key: value.to(self.device, non_blocking=True) for key, value in batch.items()}

    def _run_epoch(
        self,
        model: nn.Module,
        loader: DataLoader[dict[str, Tensor]],
        optimizer: AdamW | None,
    ) -> EpochSummary:
        training = optimizer is not None
        model.train(training)
        scaler = torch.amp.GradScaler('cuda', enabled=self.config.training.amp and self.device.type == "cuda")
        losses: list[float] = []
        preds: list[Tensor] = []
        targets: list[Tensor] = []

        for batch in loader:
            tensors = self._move_batch(batch)
            if training:
                optimizer.zero_grad(set_to_none=True)
            with torch.autocast(
                device_type=self.device.type,
                enabled=self.config.training.amp and self.device.type in {"cuda", "cpu"},
                dtype=torch.float16 if self.device.type == "cuda" else torch.bfloat16,
            ):
                outputs = model(
                    tensors["x_enc"],
                    tensors["x_mark_enc"],
                    tensors["x_dec"],
                    tensors["x_mark_dec"],
                )
                loss = mse(outputs, tensors["y"])

            if training and optimizer is not None:
                if scaler.is_enabled():
                    scaler.scale(loss).backward()
                    if self.config.training.grad_clip is not None:
                        scaler.unscale_(optimizer)
                        torch.nn.utils.clip_grad_norm_(model.parameters(), self.config.training.grad_clip)
                    scaler.step(optimizer)
                    scaler.update()
                else:
                    loss.backward()
                    if self.config.training.grad_clip is not None:
                        torch.nn.utils.clip_grad_norm_(model.parameters(), self.config.training.grad_clip)
                    optimizer.step()

            losses.append(float(loss.detach().cpu().item()))
            preds.append(outputs.detach().cpu())
            targets.append(tensors["y"].detach().cpu())

        prediction_tensor = torch.cat(preds, dim=0) if preds else torch.empty(0)
        target_tensor = torch.cat(targets, dim=0) if targets else torch.empty(0)
        metrics = compute_metrics(prediction_tensor, target_tensor) if preds else MetricResult(0.0, 0.0, 0.0)
        avg_loss = float(sum(losses) / max(len(losses), 1))
        return EpochSummary(loss=avg_loss, metrics=metrics)

    def fit(
        self,
        train_loader: DataLoader[dict[str, Tensor]],
        val_loader: DataLoader[dict[str, Tensor]],
        test_loader: DataLoader[dict[str, Tensor]],
    ) -> tuple[nn.Module, TrainingHistory]:
        sample = next(iter(train_loader))
        model = self.setup_model(
            input_dim=sample["x_enc"].size(-1),
            time_dim=sample["x_mark_enc"].size(-1),
            target_dim=sample["y"].size(-1),
        )
        optimizer = AdamW(
            model.parameters(),
            lr=self.config.training.learning_rate,
            weight_decay=self.config.training.weight_decay,
        )

        history = TrainingHistory()
        best_val = float("inf")
        best_epoch = -1
        patience_counter = 0
        output_dir = Path(self.config.training.output_dir)
        checkpoint_path = output_dir / f"{self.config.model.model_name}_best.pt"

        for epoch in range(1, self.config.training.epochs + 1):
            if self.distributed and hasattr(train_loader.sampler, "set_epoch"):
                train_loader.sampler.set_epoch(epoch)

            train_summary = self._run_epoch(model, train_loader, optimizer)
            val_summary = self._run_epoch(model, val_loader, optimizer=None)
            history.train_losses.append(train_summary.loss)
            history.val_losses.append(val_summary.loss)

            if val_summary.loss < best_val:
                best_val = val_summary.loss
                best_epoch = epoch
                patience_counter = 0
                if self.rank == 0:
                    history.best_checkpoint = str(
                        save_checkpoint(
                            checkpoint_path,
                            model=model,
                            optimizer=optimizer,
                            epoch=epoch,
                            metrics={
                                "val_loss": val_summary.loss,
                                "val_mse": val_summary.metrics.mse,
                                "val_mae": val_summary.metrics.mae,
                                "val_mape": val_summary.metrics.mape,
                            },
                            config=self.config.to_dict(),
                        )
                    )
            else:
                patience_counter += 1
                if patience_counter >= self.config.training.patience:
                    break

        if history.best_checkpoint is not None:
            load_checkpoint(history.best_checkpoint, model=model, optimizer=optimizer, map_location=self.device)
        history.test_metrics = self.evaluate(model, test_loader)
        if best_epoch == -1:
            best_epoch = self.config.training.epochs
        return model, history

    def evaluate(self, model: nn.Module, loader: DataLoader[dict[str, Tensor]]) -> MetricResult:
        summary = self._run_epoch(model, loader, optimizer=None)
        return summary.metrics

    def predict(self, model: nn.Module, loader: DataLoader[dict[str, Tensor]]) -> Tensor:
        model.eval()
        predictions: list[Tensor] = []
        with torch.no_grad():
            for batch in loader:
                tensors = self._move_batch(batch)
                outputs = model(
                    tensors["x_enc"],
                    tensors["x_mark_enc"],
                    tensors["x_dec"],
                    tensors["x_mark_dec"],
                )
                predictions.append(outputs.detach().cpu())
        return torch.cat(predictions, dim=0) if predictions else torch.empty(0)
