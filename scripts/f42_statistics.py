"""Pure fixed-data metrics; independent audit is implemented in f42_audit."""

from __future__ import annotations

from typing import Any

import numpy as np


def shared_draws() -> np.ndarray:
    return np.random.default_rng(42042).integers(0, 16, size=(10_000, 16))


def seed_cluster_summary(delta: np.ndarray, draws: np.ndarray) -> dict[str, Any]:
    x, d = np.asarray(delta, dtype=np.float64), np.asarray(draws)
    if x.shape != (3, 4, 16, 4) or not np.isfinite(x).all():
        raise ValueError("incomplete paired input")
    if (
        d.shape != (10_000, 16)
        or not np.issubdtype(d.dtype, np.integer)
        or np.any((d < 0) | (d >= 16))
    ):
        raise ValueError("invalid shared bootstrap draws")
    paired = x.mean(axis=-1)
    point = paired.mean(axis=-1)
    boot = np.take(paired, d, axis=-1).mean(axis=-1)
    loo = (paired.sum(axis=-1, keepdims=True) - paired) / 15
    flips = np.sum(
        ((point[..., None] > 0) & (loo < 0)) | ((point[..., None] < 0) & (loo > 0)), axis=-1
    )
    return {
        "point": point.tolist(),
        "descriptive_95_ci": np.quantile(boot, [0.025, 0.975], axis=-1, method="linear").tolist(),
        "per_seat": x.mean(axis=-2).tolist(),
        "per_seed": paired.tolist(),
        "leave_one_seed_out": loo.tolist(),
        "leave_one_seed_out_min": loo.min(axis=-1).tolist(),
        "leave_one_seed_out_max": loo.max(axis=-1).tolist(),
        "leave_one_seed_out_sign_flips": flips.tolist(),
        "fixed_endpoint_equal_mean": point.mean(axis=0).tolist(),
        "scope": "POST_HOC_FIXED_ENDPOINT_SEED_CLUSTER_DESCRIPTIVE",
    }


def legal_action_metrics(legal_ids: Any, h_probs: Any, c_probs: Any) -> dict[str, Any]:
    ids = np.asarray(legal_ids)
    h, c = np.asarray(h_probs, dtype=np.float64), np.asarray(c_probs, dtype=np.float64)
    if (
        ids.ndim != 1
        or not len(ids)
        or not np.issubdtype(ids.dtype, np.integer)
        or np.any(ids < 0)
        or np.any(np.diff(ids) <= 0)
        or h.shape != ids.shape
        or c.shape != ids.shape
    ):
        raise ValueError("invalid legal action identity")
    for p in (h, c):
        if not np.isfinite(p).all() or np.any((p < 0) | (p > 1)) or abs(float(p.sum()) - 1) > 1e-5:
            raise ValueError("invalid legal probabilities")
    hs, cs = float(h.sum()), float(c.sum())
    h, c = h / hs, c / cs
    ih, ic = int(np.argmax(h)), int(np.argmax(c))
    margin = None if len(ids) == 1 else float(np.sort(h)[-1] - np.sort(h)[-2])
    return {
        "h_action": int(ids[ih]),
        "c_action": int(ids[ic]),
        "disagreement": ih != ic,
        "h_margin": margin,
        "c_probability_of_h_action": float(c[ih]),
        "h_action_probability_drop": float(h[ih] - c[ih]),
        "total_variation": float(0.5 * np.abs(h - c).sum()),
        "original_probability_sums": [hs, cs],
        "forced_action": len(ids) == 1,
        "margin_bin": "FORCED"
        if margin is None
        else "0..0.02"
        if margin <= 0.02
        else "0.02..0.10"
        if margin <= 0.10
        else "0.10..1",
    }


def legal_greedy(log_probs: Any, legal_mask: Any) -> Any:
    import torch

    if legal_mask.dtype != torch.bool or log_probs.shape != legal_mask.shape:
        raise ValueError("invalid legal mask")
    if not legal_mask.any(dim=-1).all():
        raise ValueError("empty legal action set")
    if not torch.isfinite(log_probs[legal_mask]).all():
        raise FloatingPointError("nonfinite legal log probability")
    return log_probs.masked_fill(~legal_mask, -torch.inf).argmax(dim=-1)
