"""Independent real-game replay, exact means and paired block resampling."""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

import numpy as np
from experiment_ops.core import Deadline
from f21_recheck.science import policy, weight_hash

from finite_search.public import PublicMemory, SearchContext
from finite_search.search import SearchBudget, choose
from finite_search.work import TABLES, context_from, existing, required, seed, transaction
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv


def replay_game(
    m: dict[str, Any],
    name: str,
    table: str,
    split: str,
    index: int,
    seat: int,
    enhanced: bool,
    lease: Deadline,
) -> None:
    key = f"games/{split}/{name}_{table}_{index}_{seat}_{int(enhanced)}"
    if existing(m, "replay/" + key) is not None:
        return
    data = required(m, key)
    env = PuertoRicoEnv()
    env.reset(seed=seed(split, index))
    memory = PublicMemory(env.observe_structured(0))
    focal = policy(m, name) if enhanced else None
    searches = {r["decision_index"]: r for r in data["searches"]}
    for i, (actor, action) in enumerate(data["actions"]):
        lease.check()
        if env.agent_selection != actor:
            raise ValueError("replay actor mismatch")
        if i in searches:
            log = searches[i]
            context = context_from(log["context"])
            if env.state is None or env.state.pending_decision is None:
                raise ValueError("missing replay decision")
            observed = SearchContext.capture(
                memory, env.action_mask(), env.state.pending_decision.kind.value
            )
            if observed != context:
                raise ValueError("saved context differs from real public replay")
            r = log["result"]
            decision = choose(
                context,
                env.observe(actor),
                focal,
                int(r["search_seed"]),
                SearchBudget(),
                replay_batches=r["batches"],
            )
            if decision.action != action or list(decision.rank_sums) != r["rank_sums"]:
                raise ValueError("saved batch search decision differs")
        env.step(action)
        memory.update(env.observe_structured(0))
    if not env.done or env.state is None or state_hash(env.state) != data["state_hash"]:
        raise ValueError("terminal replay hash mismatch")
    if {str(k): v for k, v in env.final_scores.items()} != data["scores"]:
        raise ValueError("terminal replay scores mismatch")
    if focal is not None and weight_hash(focal.model) != data["weight_hash"]:
        raise ValueError("replay changed weights")
    transaction(
        m,
        "replay/" + key,
        {"status": "PASS", "game": key, "terminal_exact": True, "search_batch_exact": True},
        lease,
    )


def linear_quantile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    where = (len(ordered) - 1) * p
    i = math.floor(where)
    return ordered[i] + (ordered[min(i + 1, len(ordered) - 1)] - ordered[i]) * (where - i)


def summarize(m: dict[str, Any], lease: Deadline) -> dict[str, Any]:
    key = "statistics"
    if existing(m, key) is not None:
        return required(m, key)
    differences = np.empty((3, 3, 6, 4), dtype=np.int64)
    first = np.empty_like(differences)
    searches: list[dict[str, Any]] = []
    for mi, name in enumerate(m["models"]):
        for ti, table in enumerate(TABLES):
            for index in range(6):
                for seat in range(4):
                    prefix = f"games/HOLDOUT/{name}_{table}_{index}_{seat}"
                    a, b = required(m, prefix + "_0"), required(m, prefix + "_1")
                    for mode in (0, 1):
                        required(m, f"replay/{prefix}_{mode}")
                    differences[mi, ti, index, seat] = a["rank"] - b["rank"]
                    first[mi, ti, index, seat] = b["first"] - a["first"]
                    searches.extend(s["result"] for s in b["searches"])
    mean = Fraction(int(differences.sum()), differences.size)
    rng = np.random.default_rng(2026110201)
    sampled = []
    for _ in range(10000):
        lease.check()
        models, seeds = rng.integers(0, 3, 3), rng.integers(0, 6, 6)
        x = differences[models][:, :, seeds, :]
        estimate = float(x.mean())
        # Independent integer/Fraction computation via multiplicity weights.
        mc, sc = np.bincount(models, minlength=3), np.bincount(seeds, minlength=6)
        total = sum(
            int(mc[i] * sc[j]) * int(differences[i, :, j, :].sum())
            for i in range(3)
            for j in range(6)
        )
        if abs(estimate - float(Fraction(total, differences.size))) > 1e-12:
            raise ValueError("independent bootstrap arithmetic differs")
        sampled.append(estimate)
    ci = [linear_quantile(sampled, p) for p in (0.025, 0.975)]
    if not np.allclose(ci, np.quantile(sampled, [0.025, 0.975], method="linear"), atol=1e-12):
        raise ValueError("independent quantile mismatch")
    by_model = differences.mean(axis=(1, 2, 3)).tolist()
    by_table = differences.mean(axis=(0, 2, 3)).tolist()
    first_table = first.mean(axis=(0, 2, 3)).tolist()
    effective = sum(s["batches"] >= 2 for s in searches) / len(searches)
    expansion = (
        mean >= Fraction(1, 10)
        and sum(x > 0 for x in by_model) >= 2
        and min(by_table) >= -0.10
        and min(first_table) >= -0.05
    )
    result = {
        "status": "PASS",
        "games": 432,
        "training_updates": 0,
        "optimizer_steps": 0,
        "effect_fraction": [mean.numerator, mean.denominator],
        "effect": float(mean),
        "rank_ci95": ci,
        "model_effects": by_model,
        "table_effects": by_table,
        "table_first_effects": first_table,
        "effective_search_coverage": effective,
        "expansion_signal": expansion,
        "initial_support": expansion and ci[0] > 0,
        "independent_numeric_audit": True,
        "bootstrap": 10000,
        "rng": 2026110201,
        "replay_games": 432,
        "scope": "exploratory three fixed endpoints, six seeds",
    }
    transaction(m, key, result, lease)
    return result
