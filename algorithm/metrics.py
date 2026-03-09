from __future__ import annotations

from dataclasses import dataclass

import torch
from torch import Tensor


@dataclass(slots=True)
class MetricResult:
    mse: float
    mae: float
    mape: float


def mse(predictions: Tensor, targets: Tensor) -> Tensor:
    return torch.mean((predictions - targets) ** 2)


def mae(predictions: Tensor, targets: Tensor) -> Tensor:
    return torch.mean(torch.abs(predictions - targets))


def mape(predictions: Tensor, targets: Tensor, eps: float = 1e-5) -> Tensor:
    denom = torch.clamp(torch.abs(targets), min=eps)
    return torch.mean(torch.abs((predictions - targets) / denom)) * 100.0


def compute_metrics(predictions: Tensor, targets: Tensor) -> MetricResult:
    return MetricResult(
        mse=float(mse(predictions, targets).item()),
        mae=float(mae(predictions, targets).item()),
        mape=float(mape(predictions, targets).item()),
    )
