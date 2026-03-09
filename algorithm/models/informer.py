from __future__ import annotations

from torch import Tensor, nn

from ..config import ModelConfig
from ..layers import AttentionLayer, DataEmbedding, FullAttention, ProbSparseAttention
from .common import get_activation, triangular_causal_mask


class InformerEncoderLayer(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.attention = AttentionLayer(ProbSparseAttention(config.factor, config.dropout), config.d_model, config.n_heads)
        self.conv1 = nn.Conv1d(config.d_model, config.d_ff, kernel_size=1)
        self.conv2 = nn.Conv1d(config.d_ff, config.d_model, kernel_size=1)
        self.dropout = nn.Dropout(config.dropout)
        self.norm1 = nn.LayerNorm(config.d_model)
        self.norm2 = nn.LayerNorm(config.d_model)
        self.activation = get_activation(config.activation)

    def forward(self, x: Tensor) -> Tensor:
        attn_output, _ = self.attention(x, x, x)
        x = self.norm1(x + self.dropout(attn_output))
        y = self.conv2(self.dropout(self.activation(self.conv1(x.transpose(1, 2)))))
        y = y.transpose(1, 2)
        return self.norm2(x + self.dropout(y))


class InformerDecoderLayer(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.self_attention = AttentionLayer(ProbSparseAttention(config.factor, config.dropout), config.d_model, config.n_heads)
        self.cross_attention = AttentionLayer(FullAttention(config.dropout), config.d_model, config.n_heads)
        self.conv1 = nn.Conv1d(config.d_model, config.d_ff, kernel_size=1)
        self.conv2 = nn.Conv1d(config.d_ff, config.d_model, kernel_size=1)
        self.dropout = nn.Dropout(config.dropout)
        self.norm1 = nn.LayerNorm(config.d_model)
        self.norm2 = nn.LayerNorm(config.d_model)
        self.norm3 = nn.LayerNorm(config.d_model)
        self.activation = get_activation(config.activation)

    def forward(self, x: Tensor, memory: Tensor) -> Tensor:
        mask = triangular_causal_mask(x.size(0), x.size(1), x.device)
        self_output, _ = self.self_attention(x, x, x, mask)
        x = self.norm1(x + self.dropout(self_output))
        cross_output, _ = self.cross_attention(x, memory, memory)
        x = self.norm2(x + self.dropout(cross_output))
        y = self.conv2(self.dropout(self.activation(self.conv1(x.transpose(1, 2)))))
        y = y.transpose(1, 2)
        return self.norm3(x + self.dropout(y))


class Informer(nn.Module):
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
        self.enc_embedding = DataEmbedding(input_dim, time_dim, config.d_model, config.dropout)
        self.dec_embedding = DataEmbedding(input_dim, time_dim, config.d_model, config.dropout)
        self.encoder = nn.ModuleList([InformerEncoderLayer(config) for _ in range(config.e_layers)])
        self.decoder = nn.ModuleList([InformerDecoderLayer(config) for _ in range(config.d_layers)])
        self.projection = nn.Linear(config.d_model, target_dim)

    def forward(self, x_enc: Tensor, x_mark_enc: Tensor, x_dec: Tensor, x_mark_dec: Tensor) -> Tensor:
        enc_out = self.enc_embedding(x_enc, x_mark_enc)
        for layer in self.encoder:
            enc_out = layer(enc_out)

        dec_out = self.dec_embedding(x_dec, x_mark_dec)
        for layer in self.decoder:
            dec_out = layer(dec_out, enc_out)
        return self.projection(dec_out[:, -self.pred_len :, :])
