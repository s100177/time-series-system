from __future__ import annotations

import statistics
import time

import pytest
import torch

from algorithm.config import ModelConfig
from algorithm.models import build_model


def _build_inputs() -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    x_enc = torch.randn(4, 24, 2)
    x_mark_enc = torch.randn(4, 24, 5)
    x_dec = torch.randn(4, 18, 2)
    x_mark_dec = torch.randn(4, 18, 5)
    return x_enc, x_mark_enc, x_dec, x_mark_dec


@pytest.mark.performance
def test_transformer_inference_latency_under_budget() -> None:
    model = build_model(
        ModelConfig(
            model_name="transformer",
            d_model=16,
            n_heads=4,
            e_layers=1,
            d_layers=1,
            d_ff=32,
            moving_avg=5,
        ),
        input_dim=2,
        time_dim=5,
        target_dim=1,
        pred_len=6,
    )
    model.eval()
    inputs = _build_inputs()

    with torch.inference_mode():
        for _ in range(3):
            model(*inputs)

        samples: list[float] = []
        for _ in range(10):
            started = time.perf_counter()
            output = model(*inputs)
            samples.append(time.perf_counter() - started)

    assert output.shape == (4, 6, 1)
    assert statistics.mean(samples) < 0.2
