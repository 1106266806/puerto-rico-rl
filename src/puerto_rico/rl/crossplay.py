"""Deterministic multi-policy table evaluation for frozen PPO checkpoints."""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.bots.expert_bots import (
    HaciendaHospiceExpansionBot,
    HaciendaHospiceExpansionBotV3,
    HaciendaHospiceExpansionBotV4,
    QuarryBuildingBot,
    QuarryBuildingBotV3,
    QuarryBuildingBotV4,
    SingleLuxuryDiversifiedBot,
    SingleLuxuryDiversifiedBotV3,
    SingleLuxuryDiversifiedBotV4,
)
from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.bots.strategic_heuristic_bot import (
    LegacyStrategicHeuristicBot,
    StrategicHeuristicBot,
)
from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.core.enums import EventType
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    configure_torch_threads,
    encode_policy_observation,
    load_checkpoint,
    require_torch,
    select_masked_action,
)

PlayerValueSelector = Callable[[dict[str, Any]], list[float]]


def load_ppo_config(path: str | Path) -> PPOConfig:
    """Load a JSON PPO config using the same tuple normalization as CLI tools."""

    payload: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


class PPOModelPolicy:
    """A deterministic fixed policy backed by one strictly loaded checkpoint."""

    def __init__(self, model: Any, device: str) -> None:
        self.model = model
        self.device = device
        self.model.eval()

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        del decision
        t = require_torch()
        encoded = encode_policy_observation(observation)
        tensor = t.as_tensor(encoded, dtype=t.float32, device=self.device).unsqueeze(0)
        mask = t.as_tensor(legal_action_mask, dtype=t.bool, device=self.device).unsqueeze(0)
        with t.inference_mode():
            logits, _value = self.model(tensor)
            action, _log_prob, _entropy = select_masked_action(logits, mask, deterministic=True)
        return int(action[0].item())


def load_model_policies(candidate_payloads: Sequence[dict[str, str]]) -> dict[str, PPOModelPolicy]:
    """Strictly load all frozen candidates for one evaluation worker."""

    t = require_torch()
    policies: dict[str, PPOModelPolicy] = {}
    for candidate in candidate_payloads:
        config = load_ppo_config(candidate["config"])
        configure_torch_threads(config.torch_num_threads)
        model = build_policy(config).to(config.device)
        optimizer = t.optim.Adam(model.parameters(), lr=config.learning_rate)
        load_checkpoint(candidate["checkpoint"], model, optimizer, config)
        policies[candidate["id"]] = PPOModelPolicy(model, config.device)
    return policies


def four_way_permutations(anchor: str) -> tuple[tuple[str, ...], ...]:
    """Return all 24 stable permutations of A, B, C and one anchor."""

    return tuple(permutations(("A", "B", "C", anchor)))


def strategic_calibration_assignments() -> tuple[tuple[str, ...], ...]:
    """Return four assignments with StrategicBot rotated through every seat."""

    assignments: list[tuple[str, ...]] = []
    for strategic_seat in range(4):
        labels = ["RandomBot0", "RandomBot1", "RandomBot2", "RandomBot3"]
        labels[strategic_seat] = "StrategicHeuristicBot"
        assignments.append(tuple(labels))
    return tuple(assignments)


def _group_for_label(label: str) -> str:
    if label in {
        "A",
        "B",
        "C",
        "D",
        "D0",
        "P0",
        "P1",
        "P2",
        "E",
        "E1",
        "E2",
        "E3",
        "BASELINE",
        "PREVIOUS",
    }:
        return label
    if label in {"R", "Random"} or label.startswith("RandomBot") or label == "RandomBot":
        return "RandomBot"
    if (
        label == "StrategicHeuristicBot"
        or label == "StrategicBot"
        or label.startswith("StrategicHeuristicBot")
        or label.startswith("StrategicBot")
    ):
        return "StrategicHeuristicBot"
    if label in {"SLD", "SingleLuxuryDiversifiedBot", "ExpertBot_01"} or label.startswith("SLD"):
        return "SLD"
    if label in {"QB", "QuarryBuildingBot", "ExpertBot_02"} or label.startswith("QB"):
        return "QB"
    if label in {
        "HHE",
        "HHEBot",
        "HaciendaHospiceExpansionBot",
        "ExpertBot_03",
    } or label.startswith("HHE"):
        return "HHE"
    raise ValueError(f"unknown table policy label {label!r}")


def _policy_for_label(
    label: str,
    *,
    seed: int,
    permutation_index: int,
    seat: int,
    model_policies: dict[str, PPOModelPolicy],
) -> Any:
    if label in model_policies:
        return model_policies[label]
    if label == "SLD_v3":
        return SingleLuxuryDiversifiedBotV4()
    if label == "SLD_v2":
        return SingleLuxuryDiversifiedBotV3()
    if label == "QB_v3":
        return QuarryBuildingBotV4()
    if label == "QB_v2":
        return QuarryBuildingBotV3()
    if label == "HHE_v3":
        return HaciendaHospiceExpansionBotV4()
    if label == "HHE_v2":
        return HaciendaHospiceExpansionBotV3()
    if _group_for_label(label) == "SLD":
        return SingleLuxuryDiversifiedBot()
    if _group_for_label(label) == "QB":
        return QuarryBuildingBot()
    if _group_for_label(label) == "HHE":
        return HaciendaHospiceExpansionBot()
    if _group_for_label(label) == "StrategicHeuristicBot":
        if "Legacy" in label or "Old" in label:
            return LegacyStrategicHeuristicBot()
        return StrategicHeuristicBot()
    random_seed = seed * 1_000_003 + (permutation_index + 1) * 10_007 + (seat + 1) * 97
    return RandomBot(seed=random_seed)


def _competition_ranks(groups: Sequence[Sequence[int]]) -> dict[int, int]:
    ranks: dict[int, int] = {}
    rank = 1
    for group in groups:
        for seat in group:
            ranks[seat] = rank
        rank += len(group)
    return ranks


def _player_behavior_metrics(state: Any, seat: int) -> dict[str, Any]:
    """Aggregate public event-derived behavior for one finished player."""

    produced = 0
    sold = 0
    shipped = 0
    shipping_vp = 0
    trading_income = 0
    role_frequencies: dict[str, int] = {}
    colonists_gained = 0
    for event in state.events:
        if event.event_type is EventType.GOODS_PRODUCED and event.player == seat:
            produced += sum(int(quantity) for _good, quantity in event.goods)
        elif event.event_type is EventType.GOOD_SOLD and event.player == seat:
            sold += 1
            trading_income += int(event.doubloons)
        elif event.event_type is EventType.GOODS_SHIPPED and event.player == seat:
            shipped += int(event.quantity)
            shipping_vp += int(event.victory_points)
        elif event.event_type is EventType.ROLE_CHOSEN and event.actor == seat:
            role = str(event.role.value)
            role_frequencies[role] = role_frequencies.get(role, 0) + 1
        elif event.event_type is EventType.COLONISTS_ALLOCATED and event.player == seat:
            colonists_gained += sum(int(amount) for _target, amount in event.placements)
    player = state.players[seat]
    return {
        "produced": produced,
        "sold": sold,
        "shipped": shipped,
        "shipping_vp": shipping_vp,
        "trading_income": trading_income,
        "terminal_goods": int(player.total_goods),
        "terminal_unused_money": int(player.doubloons),
        "unused_building_capacity": int(player.empty_building_slots),
        "building_count": len(player.buildings),
        "total_colonists": int(player.total_colonists),
        "colonists_gained": colonists_gained,
        "role_frequencies": role_frequencies,
    }


def play_assigned_game(
    *,
    seed: int,
    permutation_index: int,
    labels: tuple[str, ...],
    model_policies: dict[str, PPOModelPolicy],
) -> dict[str, Any]:
    """Play one complete game and retain tie-preserving per-player results."""

    if len(labels) != 4:
        raise ValueError("a four-player table requires exactly four labels")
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
    while not env.done:
        actor = env.agent_selection
        decision = env.state.pending_decision  # type: ignore[union-attr]
        if decision is None:
            raise RuntimeError("cross-play environment has no pending decision")
        observation = env.observe(actor)
        action = policies[actor].act(observation, decision, env.action_mask(actor))
        env.step(action)
    if not env.final_scores or not env.ranking_groups or env.state is None:
        raise RuntimeError("cross-play game ended without terminal ranking data")
    ranks = _competition_ranks(env.ranking_groups)
    top_group = set(env.ranking_groups[0])
    best_score = max(env.final_scores.values())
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
            "behavior": _player_behavior_metrics(env.state, seat),
        }
        for seat in range(4)
    ]
    return {
        "seed": seed,
        "permutation_index": permutation_index,
        "labels": list(labels),
        "ranking_groups": [list(group) for group in env.ranking_groups],
        "episode_length": len(env.state.semantic_actions),
        "rounds": int(env.state.round_index),
        "end_conditions": sorted(env.state.triggered_end_conditions),
        "players": players,
    }


def _run_chunk(
    seeds: tuple[int, ...],
    assignments: tuple[tuple[str, ...], ...],
    candidate_payloads: tuple[dict[str, str], ...],
) -> list[dict[str, Any]]:
    """Worker entry point; models are loaded once per process chunk."""

    model_policies = load_model_policies(candidate_payloads) if candidate_payloads else {}
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        for permutation_index, labels in enumerate(assignments):
            rows.append(
                play_assigned_game(
                    seed=seed,
                    permutation_index=permutation_index,
                    labels=labels,
                    model_policies=model_policies,
                )
            )
    return rows


def run_table(
    *,
    seeds: Sequence[int],
    assignments: Sequence[tuple[str, ...]],
    candidate_payloads: Sequence[dict[str, str]] = (),
    workers: int = 1,
) -> list[dict[str, Any]]:
    """Run a deterministic table, optionally parallelized by seed chunks."""

    if not seeds:
        raise ValueError("table evaluation requires at least one seed")
    if not assignments:
        raise ValueError("table evaluation requires at least one assignment")
    if workers <= 0:
        raise ValueError("workers must be positive")
    ordered_seeds = tuple(int(seed) for seed in seeds)
    ordered_assignments = tuple(tuple(item) for item in assignments)
    payloads = tuple(dict(item) for item in candidate_payloads)
    worker_count = min(workers, len(ordered_seeds))
    if worker_count == 1:
        rows = _run_chunk(ordered_seeds, ordered_assignments, payloads)
    else:
        chunks = tuple(tuple(ordered_seeds[index::worker_count]) for index in range(worker_count))
        rows = []
        with ProcessPoolExecutor(max_workers=worker_count) as executor:
            futures = [
                executor.submit(_run_chunk, chunk, ordered_assignments, payloads)
                for chunk in chunks
            ]
            for future in futures:
                rows.extend(future.result())
    rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
    return rows


def _quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("cannot calculate a quantile for an empty sample")
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _clustered_ci(
    rows: Sequence[dict[str, Any]],
    selector: PlayerValueSelector,
    *,
    replicates: int,
    seed: int,
) -> tuple[float, float]:
    if replicates <= 0:
        raise ValueError("bootstrap replicates must be positive")
    clusters: dict[int, tuple[float, int]] = {}
    for row in rows:
        values = selector(row)
        if not values:
            continue
        cluster_id = int(row["seed"])
        total, count = clusters.get(cluster_id, (0.0, 0))
        clusters[cluster_id] = (total + sum(values), count + len(values))
    if not clusters:
        raise ValueError("bootstrap selector matched no rows")
    cluster_ids = tuple(sorted(clusters))
    rng = random.Random(seed)
    samples: list[float] = []
    for _ in range(replicates):
        total = 0.0
        count = 0
        for _ in cluster_ids:
            cluster_id = rng.choice(cluster_ids)
            cluster_total, cluster_count = clusters[cluster_id]
            total += cluster_total
            count += cluster_count
        samples.append(total / count)
    return _quantile(samples, 0.025), _quantile(samples, 0.975)


def _metric_summary(
    rows: Sequence[dict[str, Any]],
    selector: PlayerValueSelector,
    *,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, float | list[float]]:
    values = [value for row in rows for value in selector(row)]
    if not values:
        raise ValueError("metric selector matched no players")
    point = sum(values) / len(values)
    low, high = _clustered_ci(
        rows,
        selector,
        replicates=bootstrap_replicates,
        seed=bootstrap_seed,
    )
    return {"value": point, "ci95": [low, high]}


def _group_selector(group: str, field: str, seat: int | None = None) -> PlayerValueSelector:
    def select(row: dict[str, Any]) -> list[float]:
        values: list[float] = []
        for player in row["players"]:
            if player["group"] != group or (seat is not None and player["seat"] != seat):
                continue
            values.append(float(player[field]))
        return values

    return select


def _pair_selector(left: str, right: str, outcome: str) -> PlayerValueSelector:
    def select(row: dict[str, Any]) -> list[float]:
        players = {player["group"]: player for player in row["players"]}
        if left not in players or right not in players:
            return []
        left_rank = int(players[left]["rank"])
        right_rank = int(players[right]["rank"])
        if outcome == "left":
            return [float(left_rank < right_rank)]
        if outcome == "tie":
            return [float(left_rank == right_rank)]
        if outcome == "right":
            return [float(right_rank < left_rank)]
        raise ValueError(f"unknown pairwise outcome {outcome!r}")

    return select


def _stable_metric_seed(base: int, *parts: str) -> int:
    value = base
    for part in parts:
        value += sum((index + 1) * ord(char) for index, char in enumerate(part))
    return value


def summarize_groups(
    rows: Sequence[dict[str, Any]],
    groups: Sequence[str],
    *,
    bootstrap_replicates: int,
    bootstrap_seed: int,
    include_pairwise: bool = True,
) -> dict[str, Any]:
    """Calculate point estimates and seed-clustered 95% bootstrap intervals."""

    fields = {
        "first_place": "first_place_rate",
        "joint_first": "joint_first_rate",
        "rank": "average_rank",
        "score": "average_vp",
        "score_margin": "average_score_margin",
    }
    agents: dict[str, Any] = {}
    per_seat: dict[str, Any] = {}
    for group in groups:
        metrics: dict[str, Any] = {"player_observations": 0}
        observation_count = len(
            [value for row in rows for value in _group_selector(group, "rank")(row)]
        )
        metrics["player_observations"] = observation_count
        for field, output_name in fields.items():
            selector = _group_selector(group, field)
            summary = _metric_summary(
                rows,
                selector,
                bootstrap_replicates=bootstrap_replicates,
                bootstrap_seed=_stable_metric_seed(bootstrap_seed, group, field),
            )
            metrics[output_name] = summary["value"]
            metrics[f"{output_name}_ci95"] = summary["ci95"]
        per_seat[group] = {}
        for seat in range(4):
            observation_count = len(
                [value for row in rows for value in _group_selector(group, "rank", seat)(row)]
            )
            seat_metrics: dict[str, Any] = {"player_observations": observation_count}
            for field, output_name in fields.items():
                selector = _group_selector(group, field, seat)
                values = [value for row in rows for value in selector(row)]
                if not values:
                    continue
                summary = _metric_summary(
                    rows,
                    selector,
                    bootstrap_replicates=bootstrap_replicates,
                    bootstrap_seed=_stable_metric_seed(bootstrap_seed, group, str(seat), field),
                )
                seat_metrics[output_name] = summary["value"]
                seat_metrics[f"{output_name}_ci95"] = summary["ci95"]
            if seat_metrics["player_observations"]:
                per_seat[group][str(seat)] = seat_metrics
        agents[group] = metrics

    result: dict[str, Any] = {
        "games": len(rows),
        "groups": list(groups),
        "agents": agents,
        "per_seat": per_seat,
        "bootstrap": {
            "method": "seed_clustered_percentile",
            "replicates": bootstrap_replicates,
            "seed": bootstrap_seed,
        },
    }
    if include_pairwise:
        pairwise: dict[str, Any] = {}
        pair_index = 0
        for index, left in enumerate(groups):
            for right in groups[index + 1 :]:
                available = [
                    row
                    for row in rows
                    if any(player["group"] == left for player in row["players"])
                    and any(player["group"] == right for player in row["players"])
                ]
                if not available:
                    continue
                counts = {
                    "left_better": sum(
                        int(value)
                        for row in available
                        for value in _pair_selector(left, right, "left")(row)
                    ),
                    "tie": sum(
                        int(value)
                        for row in available
                        for value in _pair_selector(left, right, "tie")(row)
                    ),
                    "right_better": sum(
                        int(value)
                        for row in available
                        for value in _pair_selector(left, right, "right")(row)
                    ),
                }
                total = sum(counts.values())
                record: dict[str, Any] = {
                    "left": left,
                    "right": right,
                    "games": total,
                    "counts": counts,
                }
                for outcome, count_key in (
                    ("left", "left_better"),
                    ("tie", "tie"),
                    ("right", "right_better"),
                ):
                    selector = _pair_selector(left, right, outcome)
                    summary = _metric_summary(
                        available,
                        selector,
                        bootstrap_replicates=bootstrap_replicates,
                        bootstrap_seed=_stable_metric_seed(
                            bootstrap_seed, "pair", str(pair_index), outcome
                        ),
                    )
                    record[f"{count_key}_rate"] = summary["value"]
                    record[f"{count_key}_rate_ci95"] = summary["ci95"]
                pairwise[f"{left}_vs_{right}"] = record
                pair_index += 1
        result["pairwise"] = pairwise
    return result


def nontransitivity_status(
    pairwise: dict[str, Any], candidates: Sequence[str] = ("A", "B", "C")
) -> dict[str, Any]:
    """Classify a strict A>B>C>A cycle while preserving uncertainty."""

    wins: dict[tuple[str, str], bool | None] = {}
    for left_index, left in enumerate(candidates):
        for right in candidates[left_index + 1 :]:
            key = f"{left}_vs_{right}"
            record = pairwise.get(key)
            if record is None:
                wins[(left, right)] = None
                wins[(right, left)] = None
                continue
            left_rate = float(record["left_better_rate"])
            right_rate = float(record["right_better_rate"])
            left_ci = record["left_better_rate_ci95"]
            right_ci = record["right_better_rate_ci95"]
            if left_ci[0] > 0.5:
                wins[(left, right)] = True
                wins[(right, left)] = False
            elif right_ci[0] > 0.5:
                wins[(left, right)] = False
                wins[(right, left)] = True
            elif left_rate > 0.5 and right_rate <= 0.5:
                wins[(left, right)] = True
                wins[(right, left)] = False
            elif right_rate > 0.5 and left_rate <= 0.5:
                wins[(left, right)] = False
                wins[(right, left)] = True
            else:
                wins[(left, right)] = None
                wins[(right, left)] = None
    cycles = []
    for first, second, third in (
        (candidates[0], candidates[1], candidates[2]),
        (candidates[0], candidates[2], candidates[1]),
    ):
        if (
            wins.get((first, second)) is True
            and wins.get((second, third)) is True
            and wins.get((third, first)) is True
        ):
            cycles.append([first, second, third, first])
    if cycles:
        status = "FOUND"
    elif any(value is None for value in wins.values()):
        status = "INCONCLUSIVE"
    else:
        status = "NOT FOUND"
    directed_edges = {f"{left}>{right}": value for (left, right), value in sorted(wins.items())}
    return {"status": status, "cycles": cycles, "directed_edges": directed_edges}


def validate_assignment_balance(
    assignments: Sequence[tuple[str, ...]], groups: Sequence[str]
) -> dict[str, dict[str, int]]:
    """Verify each requested group appears equally often in every seat."""

    counts = {group: {str(seat): 0 for seat in range(4)} for group in groups}
    for assignment in assignments:
        for seat, label in enumerate(assignment):
            group = _group_for_label(label)
            if group in counts:
                counts[group][str(seat)] += 1
    for group, seats in counts.items():
        if len(set(seats.values())) != 1:
            raise ValueError(f"group {group} is not seat-balanced: {seats}")
    return counts
