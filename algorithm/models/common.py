from __future__ import annotations

from typing import Literal

import torch
from torch import Tensor, nn


def get_activation(name: Literal["relu", "gelu"]) -> nn.Module:
    if name == "relu":
        return nn.ReLU()
    return nn.GELU()


def triangular_causal_mask(batch: int, length: int, device: torch.device) -> Tensor:
    mask = torch.triu(torch.ones(length, length, device=device, dtype=torch.bool), diagonal=1)
    return mask.unsqueeze(0).unsqueeze(0).expand(batch, 1, length, length)
