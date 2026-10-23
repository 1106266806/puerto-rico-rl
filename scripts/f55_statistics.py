"""F55 paired method effects with a shared H and exact integer point estimates."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from scripts.f46_statistics import paired
from scripts.f55_context import CONDITIONS, TABLES


def calculate(matrices: dict[str, Any], draws_path: Path) -> dict[str, Any]:
    results: dict[str, Any] = {}
    with np.load(draws_path, allow_pickle=False) as draws:
        for table in TABLES:
            metrics = matrices[table]
            n = 64 if table == "X01" else 32
            effects = {}
            for metric, tensor in metrics.items():
                if tensor.shape != (7, n, 4) or not np.issubdtype(tensor.dtype, np.integer):
                    raise ValueError("statistics tensor identity differs")
                h = tensor[0]
                u = np.stack([tensor[CONDITIONS.index(f"s{i}U")] for i in range(3)])
                r = np.stack([tensor[CONDITIONS.index(f"s{i}R")] for i in range(3)])
                orientation = 1 if metric == "first" else -1
                effects[metric] = {
                    name: paired(orientation * delta, draws[f"seeds_{n}"], draws["repeats"])
                    for name, delta in dict(
                        R_minus_U=r - u, H_minus_U=h[None] - u, R_minus_H=r - h[None]
                    ).items()
                }
            absolute = {}
            for index, condition in enumerate(CONDITIONS):
                absolute[condition] = {
                    metric: float(tensor[index].sum()) / (4 * n)
                    for metric, tensor in metrics.items()
                }
            results[table] = dict(effects=effects, absolute=absolute)
    x = results["X01"]["effects"]["first"]["R_minus_U"]
    gap = results["X01"]["effects"]["first"]["H_minus_U"]
    d = results["D01"]["effects"]["first"]["R_minus_U"]
    supported = (
        x["point"] >= 0.05
        and x["cross_repeat_sensitivity_95_ci"][0] > 0
        and all(v > 0 for v in x["per_repeat"])
    )
    protected = d["cross_repeat_sensitivity_95_ci"][0] >= -0.03
    conclusion = (
        "DEGRADATION_NOT_REPLICATED"
        if gap["exact_sign"] <= 0
        else "ROLE_REPLAY_FOLLOWUP_CANDIDATE"
        if supported and protected
        else "SIGNAL_WITH_D01_TRADEOFF"
        if supported
        else "INSUFFICIENT_OR_INCONSISTENT"
    )
    return dict(
        tables=results,
        interpretation=conclusion,
        primary=dict(X01=x, D01=d),
        method_interval="cross_repeat_sensitivity_95_ci",
        bootstrap_seed=55055,
        bootstrap_count=10000,
        scope="THREE_TRAINING_REPEATS_FOUR_FIXED_TABLES_NO_PROMOTION",
    )
