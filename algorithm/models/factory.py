from __future__ import annotations

from torch import nn

from ..config import ModelConfig
from .autoformer import Autoformer
from .informer import Informer
from .transformer import Transformer


def build_model(
    model_config: ModelConfig,
    input_dim: int,
    time_dim: int,
    target_dim: int,
    pred_len: int,
) -> nn.Module:
    name = model_config.model_name
    if name == "transformer":
        return Transformer(input_dim, time_dim, target_dim, pred_len, model_config)
    if name == "informer":
        return Informer(input_dim, time_dim, target_dim, pred_len, model_config)
    if name == "autoformer":
        return Autoformer(input_dim, time_dim, target_dim, pred_len, model_config)
    raise ValueError(f"unsupported model: {name}")
