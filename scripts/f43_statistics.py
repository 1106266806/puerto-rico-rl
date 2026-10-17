"""Pre-specified shared-seed paired summaries for frozen endpoints."""

from __future__ import annotations

from typing import Any

import numpy as np

from scripts.f43_context import MODELS, TABLES


def shared_draws() -> Any:
    return np.random.default_rng(43043).integers(0, 64, size=(10000, 64), dtype=np.int64)


def paired_summary(delta: Any, draws: Any) -> dict[str, Any]:
    x = np.asarray(delta, dtype=np.float64)
    d = np.asarray(draws)
    if x.shape != (3, 2, 64, 4) or not np.isfinite(x).all():
        raise ValueError("incomplete paired values")
    if (
        d.shape != (10000, 64)
        or not np.issubdtype(d.dtype, np.integer)
        or np.any((d < 0) | (d >= 64))
    ):
        raise ValueError("invalid shared draws")
    paired = x.mean(axis=-1)
    values = np.concatenate([paired, paired.mean(axis=0, keepdims=True)], axis=0)

    def summarize(v: Any) -> dict[str, Any]:
        point = v.mean(axis=-1)
        boot = np.take(v, d, axis=-1).mean(axis=-1)
        loo = (v.sum(axis=-1, keepdims=True) - v) / 63.0
        flips = (((point[..., None] > 0) & (loo < 0)) | ((point[..., None] < 0) & (loo > 0))).sum(
            axis=-1
        )
        return {
            "point": point.tolist(),
            "descriptive_95_ci": np.quantile(
                boot, [0.025, 0.975], axis=-1, method="linear"
            ).tolist(),
            "per_seed": v.tolist(),
            "leave_one_seed_out": loo.tolist(),
            "loo_min": loo.min(axis=-1).tolist(),
            "loo_max": loo.max(axis=-1).tolist(),
            "loo_sign_flips": flips.tolist(),
        }

    return {
        "endpoint_order": [*MODELS[1:], "FIXED_C_MEAN"],
        "tables": list(TABLES),
        "table_results": summarize(values),
        "D01_minus_X01": summarize(values[:, 1] - values[:, 0]),
        "per_seat": x.mean(axis=2).tolist(),
    }
