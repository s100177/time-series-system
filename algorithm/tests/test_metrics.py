from __future__ import annotations

import torch

from algorithm.metrics import compute_metrics


def test_metrics_values() -> None:
    predictions = torch.tensor([[2.0, 4.0]])
    targets = torch.tensor([[1.0, 2.0]])
    result = compute_metrics(predictions, targets)
    assert result.mse == 2.5
    assert result.mae == 1.5
    assert result.mape > 0
