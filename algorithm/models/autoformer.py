from __future__ import annotations

from torch import Tensor, nn

from ..config import ModelConfig
from ..layers import AutoCorrelation, AutoCorrelationLayer, DataEmbedding, SeriesDecomposition
from .common import get_activation


class AutoformerEncoderLayer(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.correlation = AutoCorrelationLayer(AutoCorrelation(config.factor, config.dropout), config.d_model, config.n_heads)
        self.decomp1 = SeriesDecomposition(config.moving_avg)
        self.decomp2 = SeriesDecomposition(config.moving_avg)
        self.ff = nn.Sequential(
            nn.Linear(config.d_model, config.d_ff),
            get_activation(config.activation),
            nn.Dropout(config.dropout),
            nn.Linear(config.d_ff, config.d_model),
        )
        self.dropout = nn.Dropout(config.dropout)

    def forward(self, x: Tensor) -> Tensor:
        new_x, _ = self.correlation(x, x, x)
        x = x + self.dropout(new_x)
        x, _ = self.decomp1(x)
        x = x + self.dropout(self.ff(x))
        x, _ = self.decomp2(x)
        return x


class AutoformerDecoderLayer(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.self_correlation = AutoCorrelationLayer(AutoCorrelation(config.factor, config.dropout), config.d_model, config.n_heads)
        self.cross_correlation = AutoCorrelationLayer(AutoCorrelation(config.factor, config.dropout), config.d_model, config.n_heads)
        self.decomp1 = SeriesDecomposition(config.moving_avg)
        self.decomp2 = SeriesDecomposition(config.moving_avg)
        self.decomp3 = SeriesDecomposition(config.moving_avg)
        self.ff = nn.Sequential(
            nn.Linear(config.d_model, config.d_ff),
            get_activation(config.activation),
            nn.Dropout(config.dropout),
            nn.Linear(config.d_ff, config.d_model),
        )
        self.dropout = nn.Dropout(config.dropout)

    def forward(self, x: Tensor, memory: Tensor) -> Tensor:
        x = x + self.dropout(self.self_correlation(x, x, x)[0])
        x, _ = self.decomp1(x)
        x = x + self.dropout(self.cross_correlation(x, memory, memory)[0])
        x, _ = self.decomp2(x)
        x = x + self.dropout(self.ff(x))
        x, _ = self.decomp3(x)
        return x


class Autoformer(nn.Module):
    def __init__(
        self,
        input_dim: int,
        time_dim: int,
        target_dim: int,
        pred_len: int,
        config: ModelConfig,
    ) -> None:
        super().__init__()
        self.pred_len = pred_len
        self.decomp = SeriesDecomposition(config.moving_avg)
        self.enc_embedding = DataEmbedding(input_dim, time_dim, config.d_model, config.dropout)
        self.dec_embedding = DataEmbedding(input_dim, time_dim, config.d_model, config.dropout)
        self.encoder = nn.ModuleList([AutoformerEncoderLayer(config) for _ in range(config.e_layers)])
        self.decoder = nn.ModuleList([AutoformerDecoderLayer(config) for _ in range(config.d_layers)])
        self.seasonal_projection = nn.Linear(config.d_model, target_dim)
        self.trend_projection = nn.Linear(input_dim, target_dim)

    def forward(self, x_enc: Tensor, x_mark_enc: Tensor, x_dec: Tensor, x_mark_dec: Tensor) -> Tensor:
        seasonal_init, trend_init = self.decomp(x_dec)
        enc_out = self.enc_embedding(x_enc, x_mark_enc)
        for layer in self.encoder:
            enc_out = layer(enc_out)

        dec_out = self.dec_embedding(seasonal_init, x_mark_dec)
        for layer in self.decoder:
            dec_out = layer(dec_out, enc_out)

        seasonal_part = self.seasonal_projection(dec_out[:, -self.pred_len :, :])
        trend_part = self.trend_projection(trend_init[:, -self.pred_len :, :])
        return seasonal_part + trend_part
