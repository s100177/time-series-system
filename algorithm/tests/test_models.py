from __future__ import annotations

import torch

from algorithm.config import ModelConfig
from algorithm.models import build_model


def build_inputs() -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    x_enc = torch.randn(2, 24, 2)
    x_mark_enc = torch.randn(2, 24, 5)
    x_dec = torch.randn(2, 18, 2)
    x_mark_dec = torch.randn(2, 18, 5)
    return x_enc, x_mark_enc, x_dec, x_mark_dec


def test_all_models_forward() -> None:
    inputs = build_inputs()
    for model_name in ("transformer", "informer", "autoformer"):
        model = build_model(
            ModelConfig(model_name=model_name, d_model=16, n_heads=4, e_layers=1, d_layers=1, d_ff=32, moving_avg=5),
            input_dim=2,
            time_dim=5,
            target_dim=1,
            pred_len=6,
        )
        output = model(*inputs)
        assert output.shape == (2, 6, 1)
