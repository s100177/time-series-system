from __future__ import annotations

import math

import torch
from torch import Tensor, nn


class FullAttention(nn.Module):
    def __init__(self, dropout: float = 0.1) -> None:
        super().__init__()
        self.dropout = nn.Dropout(dropout)

    def forward(
        self,
        queries: Tensor,
        keys: Tensor,
        values: Tensor,
        attn_mask: Tensor | None = None,
    ) -> tuple[Tensor, Tensor]:
        scale = 1.0 / math.sqrt(queries.size(-1))
        scores = torch.matmul(queries, keys.transpose(-2, -1)) * scale
        if attn_mask is not None:
            scores = scores.masked_fill(attn_mask, float("-inf"))
        attn = torch.softmax(scores, dim=-1)
        attn = self.dropout(attn)
        context = torch.matmul(attn, values)
        return context, attn


class ProbSparseAttention(nn.Module):
    def __init__(self, factor: int = 5, dropout: float = 0.1) -> None:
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
        batch, heads, q_len, depth = queries.shape
        k_len = keys.size(-2)
        sample_k = min(k_len, max(1, self.factor * int(math.ceil(math.log(k_len + 1)))))
        n_top = min(q_len, max(1, self.factor * int(math.ceil(math.log(q_len + 1)))))

        index_sample = torch.randint(k_len, (q_len, sample_k), device=queries.device)
        sampled_keys = keys.unsqueeze(-3).expand(batch, heads, q_len, k_len, depth)
        sampled_keys = sampled_keys.gather(
            -2,
            index_sample.view(1, 1, q_len, sample_k, 1).expand(batch, heads, q_len, sample_k, depth),
        )
        qk_sample = (queries.unsqueeze(-2) * sampled_keys).sum(dim=-1)
        sparsity = qk_sample.max(dim=-1).values - qk_sample.mean(dim=-1)
        top_queries = sparsity.topk(n_top, dim=-1).indices

        q_reduce = queries.gather(-2, top_queries.unsqueeze(-1).expand(batch, heads, n_top, depth))
        scores_top = torch.matmul(q_reduce, keys.transpose(-2, -1)) / math.sqrt(depth)
        if attn_mask is not None:
            expanded_mask = attn_mask.expand(batch, heads, q_len, k_len)
            reduced_mask = expanded_mask.gather(-2, top_queries.unsqueeze(-1).expand(batch, heads, n_top, k_len))
            scores_top = scores_top.masked_fill(reduced_mask, float("-inf"))
        attn_top = torch.softmax(scores_top, dim=-1)
        attn_top = self.dropout(attn_top)

        context = values.mean(dim=-2, keepdim=True).expand(batch, heads, q_len, values.size(-1)).clone()
        top_context = torch.matmul(attn_top, values)
        context.scatter_(-2, top_queries.unsqueeze(-1).expand(batch, heads, n_top, values.size(-1)), top_context)

        full_attn = torch.zeros(batch, heads, q_len, k_len, device=queries.device, dtype=queries.dtype)
        full_attn.scatter_(-2, top_queries.unsqueeze(-1).expand(batch, heads, n_top, k_len), attn_top)
        return context, full_attn


class AttentionLayer(nn.Module):
    def __init__(self, attention: nn.Module, d_model: int, n_heads: int) -> None:
        super().__init__()
        if d_model % n_heads != 0:
            raise ValueError("d_model must be divisible by n_heads")
        self.inner_attention = attention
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
        context, attn = self.inner_attention(q, k, v, attn_mask)
        context = context.permute(0, 2, 1, 3).contiguous().view(queries.size(0), queries.size(1), -1)
        return self.out_projection(context), attn
