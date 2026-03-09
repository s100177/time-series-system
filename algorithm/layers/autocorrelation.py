from __future__ import annotations

import math

import torch
from torch import Tensor, nn


class AutoCorrelation(nn.Module):
    def __init__(self, factor: int = 3, dropout: float = 0.1) -> None:
        super().__init__()
        self.factor = factor
        self.dropout = nn.Dropout(dropout)

    def forward(
        self,
        queries: Tensor,
        keys: Tensor,
        values: Tensor,
        attn_mask: Tensor | None = None,
    ) -> tuple[Tensor, Tensor]:
        del attn_mask
        batch, heads, seq_len, depth = queries.shape
        q_fft = torch.fft.rfft(queries.float(), dim=-2)
        k_fft = torch.fft.rfft(keys.float(), dim=-2)
        corr = torch.fft.irfft(q_fft * torch.conj(k_fft), n=seq_len, dim=-2)
        corr_score = corr.mean(dim=-1)
        top_k = min(seq_len, max(1, int(self.factor * math.log(seq_len + 1))))
        weights, delays = torch.topk(corr_score.mean(dim=1), k=top_k, dim=-1)
        norm_weights = torch.softmax(weights, dim=-1)

        aggregate = torch.zeros_like(values)
        for rank in range(top_k):
            delay = delays[:, rank]
            shifted = torch.stack(
                [torch.roll(values[b], shifts=-int(delay[b].item()), dims=-2) for b in range(batch)],
                dim=0,
            )
            aggregate = aggregate + shifted * norm_weights[:, rank].view(batch, 1, 1, 1)
        return self.dropout(aggregate), corr_score


class AutoCorrelationLayer(nn.Module):
    def __init__(self, correlation: AutoCorrelation, d_model: int, n_heads: int) -> None:
        super().__init__()
        if d_model % n_heads != 0:
            raise ValueError("d_model must be divisible by n_heads")
        self.inner_correlation = correlation
        self.n_heads = n_heads
        self.head_dim = d_model // n_heads
        self.query_projection = nn.Linear(d_model, d_model)
        self.key_projection = nn.Linear(d_model, d_model)
        self.value_projection = nn.Linear(d_model, d_model)
        self.out_projection = nn.Linear(d_model, d_model)

    def _reshape(self, x: Tensor) -> Tensor:
        batch, length, _ = x.shape
        return x.view(batch, length, self.n_heads, self.head_dim).permute(0, 2, 1, 3)

    def forward(
        self,
        queries: Tensor,
        keys: Tensor,
        values: Tensor,
        attn_mask: Tensor | None = None,
    ) -> tuple[Tensor, Tensor]:
        q = self._reshape(self.query_projection(queries))
        k = self._reshape(self.key_projection(keys))
        v = self._reshape(self.value_projection(values))
        context, attn = self.inner_correlation(q, k, v, attn_mask)
        context = context.permute(0, 2, 1, 3).contiguous().view(queries.size(0), queries.size(1), -1)
        return self.out_projection(context), attn
