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
        batch, heads, q_seq_len, depth = queries.shape
        _, _, k_seq_len, _ = keys.shape
        
        # Use max sequence length for FFT to handle cross-correlation case
        # where decoder queries (q_seq_len) differ from encoder keys (k_seq_len)
        fft_len = max(q_seq_len, k_seq_len)
        
        # Pad if necessary for FFT
        if q_seq_len < fft_len:
            pad_q = torch.zeros(batch, heads, fft_len - q_seq_len, depth, device=queries.device, dtype=queries.dtype)
            queries_padded = torch.cat([queries, pad_q], dim=-2)
        else:
            queries_padded = queries
            
        if k_seq_len < fft_len:
            pad_k = torch.zeros(batch, heads, fft_len - k_seq_len, depth, device=keys.device, dtype=keys.dtype)
            keys_padded = torch.cat([keys, pad_k], dim=-2)
        else:
            keys_padded = keys
        
        q_fft = torch.fft.rfft(queries_padded.float(), dim=-2)
        k_fft = torch.fft.rfft(keys_padded.float(), dim=-2)
        corr = torch.fft.irfft(q_fft * torch.conj(k_fft), n=fft_len, dim=-2)
        
        # Trim back to query sequence length if needed
        if fft_len > q_seq_len:
            corr = corr[:, :, :q_seq_len, :]
        
        corr_score = corr.mean(dim=-1)
        top_k = min(q_seq_len, max(1, int(self.factor * math.log(q_seq_len + 1))))
        weights, delays = torch.topk(corr_score.mean(dim=1), k=top_k, dim=-1)
        norm_weights = torch.softmax(weights, dim=-1)

        # Apply time delay aggregation
        # values shape: (batch, heads, k_seq_len, depth) - may differ from q_seq_len in cross-correlation
        # output should have shape: (batch, heads, q_seq_len, depth) - same as queries
        aggregate = torch.zeros(batch, heads, q_seq_len, depth, device=values.device, dtype=values.dtype)
        for rank in range(top_k):
            delay = delays[:, rank]  # (batch,)
            # Roll values for each batch item along the sequence dimension
            shifted_list = []
            for b in range(batch):
                shift_amount = -int(delay[b].item())
                # values[b] has shape (heads, k_seq_len, depth), roll along seq_len (dim=1)
                shifted_b = torch.roll(values[b], shifts=shift_amount, dims=1)  # (heads, k_seq_len, depth)
                # Trim or pad to match q_seq_len
                if k_seq_len > q_seq_len:
                    shifted_b = shifted_b[:, :q_seq_len, :]
                elif k_seq_len < q_seq_len:
                    pad = torch.zeros(heads, q_seq_len - k_seq_len, depth, device=values.device, dtype=values.dtype)
                    shifted_b = torch.cat([shifted_b, pad], dim=1)
                shifted_list.append(shifted_b)
            shifted = torch.stack(shifted_list, dim=0)  # (batch, heads, q_seq_len, depth)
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
