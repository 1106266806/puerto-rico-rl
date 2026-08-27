"""Evaluation helpers for the isolated Human Expert Bot pool v2."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from typing import Any

from puerto_rico.core.actions import UseHacienda, UseHospice
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import (
    PPOModelPolicy,
    _competition_ranks,
    _group_for_label,
    _policy_for_label,
    load_model_policies,
    summarize_groups,
)
from puerto_rico.rl.env import PuertoRicoEnv


def unique_assignments(labels: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return stable unique seat assignments for duplicate bot labels."""

    return tuple(dict.fromkeys(permutations(tuple(labels))))


def play_expert_game(
    *,
    seed: int,
    labels: tuple[str, ...],
    permutation_index: int,
    model_policies: dict[str, PPOModelPolicy],
) -> dict[str, Any]:
    """Play one isolated expert table and retain pace/colonist evidence."""

    if len(labels) != 4:
        raise ValueError("Expert Bot v2 tables require four labels")
    hhe_stats: dict[str, Any] = {
        "hacienda_extra_tile_events": 0,
        "hospice_applied": 0,
        "hospice_colonist_sources": Counter(),
    }
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    policies = {
        seat: _policy_for_label(
            label,
            seed=seed,
            permutation_index=permutation_index,
            seat=seat,
            model_policies=model_policies,
        )
        for seat, label in enumerate(labels)
    }
    hhe_seat = labels.index("HHE") if "HHE" in labels else None
    colonist_zero_round: int | None = None
    while not env.done:
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("expert v2 environment has no pending decision")
        actor = env.agent_selection
        decision = env.state.pending_decision
        before_supply = env.state.colonist_supply
        before_ship = env.state.colonist_ship
        mask = env.action_mask(actor)
        action_id = policies[actor].act(env.observe(actor), decision, mask)
        if not mask[action_id]:
            raise RuntimeError("expert v2 policy returned an illegal action")
        decoded = None
        try:
            decoded = ActionCodec.decode(action_id, env.state)
        except (TypeError, ValueError):
            pass
        env.step(action_id)
        if hhe_seat == actor and isinstance(decoded, UseHacienda):
            hhe_stats["hacienda_extra_tile_events"] += 1
        if hhe_seat == actor and isinstance(decoded, UseHospice):
            hhe_stats["hospice_applied"] += 1
            if before_supply > 0:
                source = "colonist_supply"
            elif before_ship > 0:
                source = "colonist_ship"
            else:
                source = "none"
            hhe_stats["hospice_colonist_sources"][source] += 1
        if colonist_zero_round is None and env.state.colonist_supply == 0:
            colonist_zero_round = env.state.round_index
    if env.state is None or not env.final_scores or not env.ranking_groups:
        raise RuntimeError("expert v2 game ended without terminal ranking data")
    ranks = _competition_ranks(env.ranking_groups)
    best_score = max(env.final_scores.values())
    top_group = set(env.ranking_groups[0])
    players = [
        {
            "seat": seat,
            "label": labels[seat],
            "group": _group_for_label(labels[seat]),
            "score": int(env.final_scores[seat]),
            "rank": ranks[seat],
            "first_place": ranks[seat] == 1,
            "joint_first": seat in top_group,
            "score_margin": int(env.final_scores[seat] - best_score),
        }
        for seat in range(4)
    ]
    hhe_payload = {
        "hacienda_extra_tile_events": hhe_stats["hacienda_extra_tile_events"],
        "hospice_applied": hhe_stats["hospice_applied"],
        "hospice_colonist_sources": dict(hhe_stats["hospice_colonist_sources"]),
    }
    if hhe_seat is not None:
        hhe_player = env.state.players[hhe_seat]
        hhe_payload.update(
            {
                "occupied_plantations": sum(
                    tile.colonists > 0 for tile in hhe_player.plantations
                ),
                "empty_plantations": sum(
                    tile.colonists == 0 for tile in hhe_player.plantations
                ),
                "colonists_controlled": hhe_player.total_colonists,
            }
        )
    return {
        "seed": seed,
        "permutation_index": permutation_index,
        "labels": list(labels),
        "ranking_groups": [list(group) for group in env.ranking_groups],
        "episode_length": len(env.state.semantic_actions),
        "players": players,
        "game_end_conditions": sorted(env.state.triggered_end_conditions),
        "total_rounds": env.state.round_index,
        "colonist_supply_remaining": env.state.colonist_supply,
        "colonist_supply_depletion_round": colonist_zero_round,
        "colonists_controlled": [player.total_colonists for player in env.state.players],
        "state_hash": env.replay_id,
        "hhe": hhe_payload,
    }


def run_expert_table(
    *,
    seeds: Sequence[int],
    assignments: Sequence[tuple[str, ...]],
    candidate_payloads: Sequence[dict[str, str]] = (),
    workers: int = 1,
) -> list[dict[str, Any]]:
    """Run deterministic expert tables with one model load per worker."""

    if not seeds or not assignments:
        raise ValueError("expert v2 table requires seeds and assignments")
    if workers <= 0:
        raise ValueError("expert v2 workers must be positive")
    ordered_seeds = tuple(int(item) for item in seeds)
    ordered_assignments = tuple(tuple(item) for item in assignments)
    if workers == 1:
        policies = load_model_policies(candidate_payloads) if candidate_payloads else {}
        return _expert_chunk(ordered_seeds, ordered_assignments, policies)
    payloads = tuple(dict(item) for item in candidate_payloads)
    seed_chunks = tuple(
        tuple(ordered_seeds[index::workers])
        for index in range(min(workers, len(ordered_seeds)))
    )
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(
        max_workers=min(workers, len(seed_chunks)),
        initializer=_init_expert_worker,
        initargs=(payloads,),
    ) as executor:
        futures = [
            executor.submit(_expert_chunk, chunk, ordered_assignments, None)
            for chunk in seed_chunks
        ]
        for future in futures:
            rows.extend(future.result())
    rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
    return rows


_EXPERT_WORKER_POLICIES: dict[str, PPOModelPolicy] = {}


def _init_expert_worker(payloads: tuple[dict[str, str], ...]) -> None:
    global _EXPERT_WORKER_POLICIES
    _EXPERT_WORKER_POLICIES = load_model_policies(payloads) if payloads else {}


def _expert_chunk(
    seeds: tuple[int, ...],
    assignments: tuple[tuple[str, ...], ...],
    policies: dict[str, PPOModelPolicy] | None,
) -> list[dict[str, Any]]:
    active_policies = _EXPERT_WORKER_POLICIES if policies is None else policies
    return [
        play_expert_game(
            seed=seed,
            labels=labels,
            permutation_index=index,
            model_policies=active_policies,
        )
        for seed in seeds
        for index, labels in enumerate(assignments)
    ]


def summarize_expert_table(
    rows: Sequence[Mapping[str, Any]],
    groups: Sequence[str],
    *,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    """Combine outcome metrics with game pace and HHE expansion effects."""

    outcome = summarize_groups(
        [dict(row) for row in rows],
        groups,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    end_conditions = Counter(
        condition for row in rows for condition in row["game_end_conditions"]
    )
    hhe_rows = [row for row in rows if "HHE" in row["labels"]]
    return {
        "outcome": outcome,
        "game_pace": {
            "average_rounds": sum(float(row["total_rounds"]) for row in rows) / len(rows),
            "average_episode_length": sum(float(row["episode_length"]) for row in rows)
            / len(rows),
            "end_condition_frequency": dict(end_conditions),
            "colonist_supply_depletion_rate": sum(
                row["colonist_supply_depletion_round"] is not None for row in rows
            )
            / len(rows),
            "average_colonist_supply_remaining": sum(
                float(row["colonist_supply_remaining"]) for row in rows
            )
            / len(rows),
        },
        "hhe_expansion": {
            "tables": len(hhe_rows),
            "hacienda_extra_tile_events_per_game": sum(
                float(row["hhe"]["hacienda_extra_tile_events"]) for row in hhe_rows
            )
            / max(1, len(hhe_rows)),
            "hospice_applied_per_game": sum(
                float(row["hhe"]["hospice_applied"]) for row in hhe_rows
            )
            / max(1, len(hhe_rows)),
            "occupied_plantations_at_end": sum(
                float(row["hhe"].get("occupied_plantations", 0)) for row in hhe_rows
            )
            / max(1, len(hhe_rows)),
            "empty_plantations_at_end": sum(
                float(row["hhe"].get("empty_plantations", 0)) for row in hhe_rows
            )
            / max(1, len(hhe_rows)),
        },
    }


__all__ = [
    "play_expert_game",
    "run_expert_table",
    "summarize_expert_table",
    "unique_assignments",
]
