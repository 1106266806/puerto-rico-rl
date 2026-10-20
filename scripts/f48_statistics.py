"""Preserved F46 preregistered primary formulas with explicit frozen draws input."""

from pathlib import Path
from typing import Any

import numpy as np

from scripts.f46_statistics import paired
from scripts.f48_context import CONDITIONS


def calculate(matrices: dict[str, Any], draws_path: Path) -> dict[str, Any]:
    with np.load(draws_path) as frozen:
        results = {}
        for table, metrics in matrices.items():
            n = 64 if table == "X01" else 32
            d = frozen[f"seeds_{n}"]
            reps = frozen["repeats"]
            values = {}
            for metric, a in metrics.items():
                h = a[0]
                c = np.stack([a[CONDITIONS.index(f"C{s}")] for s in range(3)])
                hc = np.stack([a[CONDITIONS.index(f"HC{s}")] for s in range(3)])
                ch = np.stack([a[CONDITIONS.index(f"CH{s}")] for s in range(3)])
                orientation = -1 if metric in {"rank", "tied_last", "native_fourth"} else 1
                rescue = orientation * (hc - c)
                damage = orientation * (h[None] - ch)
                gap = orientation * (h[None] - c)
                f = paired
                values[metric] = {
                    name: f(delta, d, reps)
                    for name, delta in {
                        "rescue": rescue,
                        "damage": damage,
                        "interaction": rescue - damage,
                        "H_minus_C": gap,
                    }.items()
                }
            absolute = {}
            for k, condition in enumerate(CONDITIONS):
                ranks = metrics["rank"][k]
                absolute[condition] = {
                    "mean_rank": float(ranks.sum()) / (n * 4),
                    "first_rate": float(metrics["first"][k].sum()) / (n * 4),
                    "tied_last_rate": float(metrics["tied_last"][k].sum()) / (n * 4),
                    "native_fourth_rate": float(metrics["native_fourth"][k].sum()) / (n * 4),
                    "rank_distribution": {
                        str(j): int(np.count_nonzero(ranks == j)) for j in range(1, 5)
                    },
                    "per_seed_rank": (ranks.sum(axis=1) / 4).tolist(),
                    "per_seat_rank": (ranks.sum(axis=0) / n).tolist(),
                }
            results[table] = dict(effects=values, absolute=absolute)
    r = results["X01"]["effects"]["first"]["rescue"]
    d = results["X01"]["effects"]["first"]["damage"]
    gap = results["X01"]["effects"]["first"]["H_minus_C"]
    rp = r["point"] >= 0.05 and r["descriptive_95_ci"][0] > 0
    dp = d["point"] >= 0.05 and d["descriptive_95_ci"][0] > 0
    conclusion = (
        "STRONG_BIDIRECTIONAL_SUPPORT"
        if rp and dp and all(x > 0 for x in r["per_repeat"] + d["per_repeat"])
        else "RESCUE_ONLY_OR_INTERACTION"
        if rp and not dp
        else "DAMAGE_ONLY"
        if dp and not rp
        else "INSUFFICIENT_OR_INCONSISTENT"
    )
    if gap["point"] <= 0:
        conclusion = "H_C_DEGRADATION_NOT_REPLICATED"
    return dict(
        tables=results,
        interpretation=conclusion,
        primary=dict(rescue=r, damage=d),
        scope="FIXED_THREE_ENDPOINTS_FOUR_TABLE_MECHANISM_ONLY",
        bootstrap_count=10000,
        bootstrap_seed=46046,
    )
