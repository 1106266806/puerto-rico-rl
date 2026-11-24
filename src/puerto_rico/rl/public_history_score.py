"""Complete-block P3 scoring with shared scenario draws and fixed parent paths."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import numpy as np
import numpy.typing as npt

from puerto_rico.rl import generalist_spec
from puerto_rico.rl import public_history_spec as spec
from puerto_rico.rl.public_history import CONTRACT

BOOTSTRAPS = 10000
SCALE = np.array([1, 3, 12], dtype=np.int64)


def _outcome(game: dict[str, Any], seat: int) -> tuple[int, int, int]:
    groups = game["ranking_groups"]
    scores = {int(player): value for player, value in game["scores"].items()}
    if (
        not groups
        or any(not group for group in groups)
        or sorted(player for group in groups for player in group) != list(range(4))
        or set(scores) != set(range(4))
        or len(game["scores"]) != 4
        or any(type(value) is not int for value in scores.values())
        or game["replay_verified"] is not True
        or game["public_history"]["contract"] != CONTRACT
    ):
        raise ValueError("P3 evaluation outcome lacks a complete replay-verified result")
    group_index = next(index for index, group in enumerate(groups) if seat in group)
    rank = 1 + sum(len(group) for group in groups[:group_index])
    wins = 12 // len(groups[0]) if group_index == 0 else 0
    if game["rank"] != rank or game["win"] != wins / 12:
        raise ValueError("P3 rank or split win credit differs from rule result")
    return rank, 4 * scores[seat] - sum(scores.values()), wins


def _paired_outcomes(
    split: str,
    receipts: Iterable[dict[str, Any]],
    policy_sha: Mapping[tuple[str, int], str],
    holdout: tuple[str, str] | None,
) -> dict[str, npt.NDArray[np.int64]]:
    counts = {"dev": spec.DEV, "midterm_dev": spec.MIDTERM_DEV, "test": spec.TEST}.get(split)
    if counts is None:
        raise ValueError("only registered P3 evaluation splits are scored")
    expected = {(arm, parent) for arm in spec.CONDITIONS for parent in range(3)}
    if policy_sha.keys() != expected:
        raise ValueError("P3 scoring requires all registered policy identities")
    outcomes = {
        table: np.empty((3, 3, n, 4, len(SCALE)), dtype=np.int64) for table, n in counts.items()
    }
    seen = set()
    for receipt in receipts:
        table, index, arm, parent = (
            receipt["table"],
            receipt["index"],
            receipt["arm"],
            receipt["parent"],
        )
        identity = (table, index, arm, parent)
        if (
            receipt["status"] != "PASS"
            or receipt["contract"] != CONTRACT
            or receipt["split"] != split
            or receipt["mode"] != "H_role"
            or table not in counts
            or not 0 <= index < counts[table]
            or (arm, parent) not in expected
            or receipt["model_sha256"] != policy_sha[arm, parent]
            or identity in seen
            or len(receipt["games"]) != 4
        ):
            raise ValueError("P3 receipt differs from the registered paired block")
        for seat, game in enumerate(receipt["games"]):
            if game["spec"] != spec.evaluation_scene(split, table, index, seat, holdout):
                raise ValueError("P3 paired scene or seat identity mismatch")
            outcomes[table][spec.CONDITIONS.index(arm), parent, index, seat] = _outcome(game, seat)
        seen.add(identity)
    if len(seen) != 9 * sum(counts.values()):
        raise ValueError("P3 strength result requires every registered paired block")
    return outcomes


def score(
    split: str,
    receipts: Iterable[dict[str, Any]],
    policy_sha: Mapping[tuple[str, int], str],
    holdout: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """Compare history B with same-budget control A and each frozen original parent P."""
    outcomes = _paired_outcomes(split, receipts, policy_sha, holdout)
    bootstrap_seed = spec.seed(split, "bootstrap")
    rng = np.random.default_rng(bootstrap_seed)
    means, boots = {}, {}
    for table, games in outcomes.items():
        control, history, original = games.sum(axis=3)
        delta = np.stack((history - control, history - original))
        delta[..., 0] *= -1
        n = games.shape[2]
        draws = rng.integers(0, n, size=(BOOTSTRAPS, n))
        means[table] = delta.mean(axis=2) / (4 * SCALE)
        boots[table] = delta[:, :, draws, :].mean(axis=3) / (4 * SCALE)
    families = generalist_spec.FAMILIES if split == "dev" else tuple((t,) for t in outcomes)

    def grouped(values: dict[str, Any]) -> np.ndarray:
        return np.stack([np.mean([values[t] for t in family], axis=0) for family in families])

    group_means = grouped(means)
    per_parent = group_means.mean(axis=0)
    combined = per_parent.mean(axis=1)
    combined_draws = grouped(boots).mean(axis=(0, 2))
    intervals = np.quantile(combined_draws[:, :, 0], (0.025, 0.975), axis=1).T
    gates = {
        "rank_effect_both": bool((combined[:, 0] >= 0.10).all()),
        "rank_ci_both": bool((intervals[:, 0] > 0).all()),
        "all_parents_both": bool((per_parent[:, :, 0] > 0).all()),
    }
    retention = {}
    if split == "dev":
        margin_bounds = np.quantile(boots["D2"].mean(axis=1)[:, :, 1], 0.025, axis=1)
        gates.update(
            dev_families_both=bool((group_means[..., 0].mean(axis=2) >= -0.10).all()),
            dev_d2_rank_both=bool((means["D2"][..., 0].mean(axis=1) >= -0.10).all()),
            dev_d2_margin_both=bool((margin_bounds >= -1.00).all()),
        )
        retention["D2_relative_margin_95_lower"] = margin_bounds.tolist()
    elif split == "test":
        for table in ("T1", "T2", "T5"):
            # B minus original, with simultaneous one-sided bounds for six guards.
            lower = np.quantile(boots[table][1].mean(axis=0), 0.05 / 6, axis=0)
            retention[table] = lower.tolist()
            gates[f"{table}_rank_retention"] = bool(lower[0] > -0.10)
            gates[f"{table}_win_retention"] = bool(lower[2] > -0.05)
    return {
        "contract": CONTRACT,
        "split": split,
        "games": 36 * sum(games.shape[2] for games in outcomes.values()),
        "comparisons": ["B_vs_A", "B_vs_P"],
        "outcomes": ["rank_improvement", "relative_margin_improvement", "win_share_improvement"],
        "combined": combined.tolist(),
        "per_parent": per_parent.tolist(),
        "by_table_parent": {table: mean.tolist() for table, mean in means.items()},
        "rank_95_ci": intervals.tolist(),
        "retention_lower": retention,
        "bootstrap_count": BOOTSTRAPS,
        "bootstrap_seed": bootstrap_seed,
        "gates": gates,
        "eligible": split != "midterm_dev" and all(gates.values()),
    }
