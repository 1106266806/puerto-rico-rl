"""F20 G1 full-game smoke; formal dev/holdout scheduling follows after G1."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Mapping
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for import_path in (ROOT / "src", ROOT):
    if str(import_path) not in sys.path:
        sys.path.insert(0, str(import_path))

from puerto_rico.bots.cross_round_planning import (  # noqa: E402
    public_goods_supply,
    theoretical_production,
)
from puerto_rico.core.enums import DecisionKind  # noqa: E402
from puerto_rico.rl.crossplay import (  # noqa: E402  # noqa: E402
    PPOModelPolicy,
    _competition_ranks,
    _group_for_label,
    _player_behavior_metrics,
    _policy_for_label,
    load_model_policies,
    play_assigned_game,
)
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402
from puerto_rico.rl.observation import policy_observation  # noqa: E402
from puerto_rico.rl.ppo import (  # noqa: E402
    configure_torch_threads,
    encode_policy_observation,
    masked_categorical,
    require_torch,
)
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts import train_stage_f20 as runner  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    PILOT_SAMPLES,
    active_unit_deadline,
    atomic_json,
    balanced_assignments,
    can_dispatch,
    check_deadline,
    clock_seconds,
    crossed_paired_ci,
    evidence_label,
    expected_game_counts,
    file_sha256,
    focal_policy_map,
    read_json,
    validate_eval_shard,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402


def smoke(checkpoint: Path, seed: int = 0) -> dict[str, Any]:
    """Finish a frozen M4 game with a G1 checkpoint at the focal seat."""

    start = time.perf_counter()
    if not checkpoint.is_file():
        raise FileNotFoundError(checkpoint)
    source = runner._inputs()[1]
    model, _optimizer, _collector, _updater, config, _identity = runner._runtime(resume=checkpoint)
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    policies = focal_policy_map(frozen, PPOModelPolicy(model, config.device))
    labels = balanced_assignments(F4_PROTOCOL_TEMPLATES["M4_ABC"], 0)[0]
    result = play_assigned_game(
        seed=seed, permutation_index=0, labels=labels, model_policies=policies
    )
    if len(result["players"]) != 4 or not result["ranking_groups"]:
        raise RuntimeError("F20 G1 full-game smoke has incomplete terminal result")
    return {
        "status": "PASS",
        "checkpoint_sha256": runner._sha256(checkpoint),
        "seed": seed,
        "labels": list(labels),
        "focal_rank": result["players"][0]["rank"],
        "rounds": result["rounds"],
        "decisions": result["episode_length"],
        "seconds": time.perf_counter() - start,
    }


_FROZEN: dict[str, Any] | None = None
_CANDIDATES: dict[str, PPOModelPolicy] = {}


def _worker_policies(checkpoint: str, config_path: str) -> dict[str, Any]:
    global _FROZEN
    configure_torch_threads(1)
    if _FROZEN is None:
        source = runner._inputs()[1]
        _FROZEN, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    if checkpoint not in _CANDIDATES:
        loaded = load_model_policies([{"id": "E", "checkpoint": checkpoint, "config": config_path}])
        _CANDIDATES[checkpoint] = loaded["E"]
    return focal_policy_map(_FROZEN, _CANDIDATES[checkpoint])


def _tracked_game(
    *,
    seed: int,
    focal: int,
    labels: tuple[str, ...],
    policies: dict[str, Any],
    deadline_at: float,
) -> dict[str, Any]:
    """Match crossplay's action loop while checking time at each decision."""
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    state = env.state
    if state is None:
        raise RuntimeError("F20 evaluation reset has no game state")
    seats = {
        seat: _policy_for_label(
            label,
            seed=seed,
            permutation_index=focal,
            seat=seat,
            model_policies=policies,
        )
        for seat, label in enumerate(labels)
    }
    opportunities: Counter[str] = Counter()
    entropy_sum = 0.0
    while not env.done:
        check_deadline(deadline_at)
        actor = env.agent_selection
        decision = state.pending_decision
        if decision is None:
            raise RuntimeError("F20 evaluation has no pending decision")
        observation = env.observe(actor)
        mask = env.action_mask(actor)
        if not any(mask):
            raise ValueError("F20 evaluation has an empty action mask")
        if actor == focal and decision.kind is DecisionKind.CHOOSE_ROLE:
            capacity = theoretical_production(observation)
            supply = public_goods_supply(observation)
            opportunities["focal_role_opportunities"] += 1
            focal_capable = any(int(value) > 0 for value in capacity.values())
            if focal_capable:
                opportunities["with_theoretical_capacity"] += 1
            if any(min(int(capacity[good]), int(supply[good])) > 0 for good in capacity):
                opportunities["with_public_token_upper_bound"] += 1
            zero_mask = (False,) * env.codec.action_space_size
            others_capable = any(
                any(
                    int(value) > 0
                    for value in theoretical_production(
                        policy_observation(state, other, zero_mask)
                    ).values()
                )
                for other in range(4)
                if other != focal
            )
            if focal_capable and not others_capable:
                opportunities["only_focal_has_theoretical_capacity"] += 1
            if state.triggered_end_conditions:
                opportunities["after_end_trigger"] += 1
            torch = require_torch()
            encoded = encode_policy_observation(observation)
            tensor = torch.as_tensor(encoded, dtype=torch.float32).unsqueeze(0)
            mask_tensor = torch.as_tensor(mask, dtype=torch.bool).unsqueeze(0)
            with torch.inference_mode():
                logits, _value = policies["E"].model(tensor)
                entropy = float(masked_categorical(logits, mask_tensor).entropy()[0].item())
            if not np.isfinite(entropy):
                raise FloatingPointError("F20 evaluation role entropy is nonfinite")
            entropy_sum += entropy
        action = seats[actor].act(observation, decision, mask)
        if not 0 <= action < len(mask) or not mask[action]:
            raise ValueError("F20 evaluation policy selected illegal action")
        env.step(action)
    if not env.final_scores or not env.ranking_groups or env.state is None:
        raise RuntimeError("F20 evaluation lacks terminal ranking")
    ranks = _competition_ranks(env.ranking_groups)
    best = max(env.final_scores.values())
    players = [
        {
            "seat": seat,
            "label": labels[seat],
            "group": _group_for_label(labels[seat]),
            "score": int(env.final_scores[seat]),
            "rank": ranks[seat],
            "first_place": ranks[seat] == 1,
            "joint_first": seat in env.ranking_groups[0],
            "score_margin": int(env.final_scores[seat] - best),
            "behavior": _player_behavior_metrics(env.state, seat),
        }
        for seat in range(4)
    ]
    return {
        "seed": seed,
        "permutation_index": focal,
        "labels": list(labels),
        "ranking_groups": [list(group) for group in env.ranking_groups],
        "episode_length": len(env.state.semantic_actions),
        "rounds": int(env.state.round_index),
        "end_conditions": sorted(env.state.triggered_end_conditions),
        "players": players,
        "public_opportunities": {**dict(opportunities), "role_entropy_sum": entropy_sum},
    }


def shard_path(root: Path, spec: Mapping[str, Any]) -> Path:
    return (
        root
        / "evaluation"
        / str(spec["split"])
        / f"step_{int(spec['checkpoint_samples']):09d}"
        / str(spec["candidate_id"])
        / str(spec["protocol"])
        / f"seed_{int(spec['seed_index']):04d}.json"
    )


def _eval_unit(root_text: str, spec: dict[str, Any], deadline_at: float) -> dict[str, Any]:
    root = Path(root_text)
    loading_started = time.perf_counter()
    checkpoint = Path(spec["checkpoint"])
    actual_hash = file_sha256(checkpoint)
    if actual_hash != spec["model_sha256"]:
        raise ValueError("F20 evaluation checkpoint hash changed")
    policies = _worker_policies(str(checkpoint), str(ROOT / "configs/ppo_stage_c.json"))
    loading_seconds = time.perf_counter() - loading_started
    started = time.perf_counter()
    assignments = balanced_assignments(
        F4_PROTOCOL_TEMPLATES[str(spec["protocol"])], int(spec["seed_index"])
    )
    rows: list[dict[str, Any]] = []
    for focal, labels in enumerate(assignments):
        result = _tracked_game(
            seed=int(spec["seed"]),
            focal=focal,
            labels=labels,
            policies=policies,
            deadline_at=deadline_at,
        )
        row = {
            **{
                key: spec[key]
                for key in (
                    "split",
                    "candidate_id",
                    "checkpoint_samples",
                    "protocol",
                    "seed_index",
                    "seed",
                    "model_sha256",
                    "source_hashes",
                )
            },
            "focal": focal,
            "permutation_index": focal,
            "labels": list(labels),
            "terminal_rank": result["players"][focal]["rank"],
            "first_place": result["players"][focal]["first_place"],
            "joint_first": result["players"][focal]["joint_first"],
            "score_margin": result["players"][focal]["score_margin"],
            "behavior": result["players"][focal]["behavior"],
            "public_opportunities": result["public_opportunities"],
            "rounds": result["rounds"],
            "decisions": result["episode_length"],
        }
        rows.append(row)
    validate_eval_shard(
        rows,
        **{
            key: spec[key]
            for key in (
                "split",
                "candidate_id",
                "checkpoint_samples",
                "protocol",
                "seed_index",
                "seed",
                "model_sha256",
                "source_hashes",
            )
        },
    )
    output = shard_path(root, spec)
    elapsed = time.perf_counter() - started
    atomic_json(output, {"rows": rows, "game_seconds": elapsed})
    return {
        "path": str(output),
        "seconds": elapsed,
        "loading_seconds": loading_seconds,
        "protocol": spec["protocol"],
        "games": 4,
    }


def evaluation_specs(
    root: Path,
    split: str,
    checkpoint_samples: int,
) -> list[dict[str, Any]]:
    seeds = read_json(root / "seed_manifest.json")["namespaces"][split]
    plan = read_json(root / "frozen_plan.json") if split != "PILOT_EVAL" else None
    candidates: tuple[str, ...]
    if split == "PILOT_EVAL":
        candidates = ("r0A", "r0B")
    elif split == "DEV":
        if plan is None or checkpoint_samples not in (
            plan["target"] // 4,
            plan["target"] // 2,
            plan["target"],
        ):
            raise ValueError("F20 development milestone differs")
        candidates = (
            ("D0", "r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
            if checkpoint_samples == plan["target"] // 4
            else ("r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
        )
    elif split == "HOLDOUT":
        if plan is None or checkpoint_samples != plan["target"]:
            raise ValueError("F20 holdout endpoint differs")
        candidates = ("D0", "r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
    else:
        raise ValueError("invalid F20 evaluation split")
    if read_json(root / "source_manifest.json")["files"] != runner.formal_source_hashes():
        raise ValueError("F20 source changed before evaluation")
    source_hashes = runner.formal_source_hashes()
    specs = []
    for candidate_id in candidates:
        if candidate_id == "D0":
            checkpoint = ROOT / str(runner._inputs()[0]["starting_champion"]["checkpoint"])
            sample_id = 0
        elif split == "PILOT_EVAL":
            checkpoint = root / "pilot" / candidate_id / "latest.pt"
            sample_id = PILOT_SAMPLES
        else:
            checkpoint = root / "formal" / candidate_id / f"milestone_{checkpoint_samples:09d}.pt"
            sample_id = checkpoint_samples
        if not checkpoint.is_file():
            raise FileNotFoundError(checkpoint)
        model_hash = file_sha256(checkpoint)
        for protocol in F4_PROTOCOL_TEMPLATES:
            for seed_index in range(int(seeds["count"])):
                specs.append(
                    {
                        "split": split,
                        "candidate_id": candidate_id,
                        "checkpoint_samples": sample_id,
                        "protocol": protocol,
                        "seed_index": seed_index,
                        "seed": int(seeds["base"]) + seed_index,
                        "model_sha256": model_hash,
                        "checkpoint": str(checkpoint),
                        "source_hashes": source_hashes,
                    }
                )
    return specs


def run_evaluation(root: Path, split: str, checkpoint_samples: int, workers: int) -> dict[str, Any]:
    if not 1 <= workers <= 4:
        raise ValueError("F20 evaluation worker count must be 1..4")
    started_at, _deadline = clock_seconds(read_json(root / "manifest.json"))
    specs = evaluation_specs(root, split, checkpoint_samples)
    pending: list[dict[str, Any]] = []
    per_protocol_seconds: dict[str, float] = {}
    for spec in specs:
        output = shard_path(root, spec)
        if output.exists():
            cached = read_json(output)
            validate_eval_shard(
                cached["rows"],
                **{
                    key: spec[key]
                    for key in (
                        "split",
                        "candidate_id",
                        "checkpoint_samples",
                        "protocol",
                        "seed_index",
                        "seed",
                        "model_sha256",
                        "source_hashes",
                    )
                },
            )
            protocol = str(spec["protocol"])
            per_protocol_seconds[protocol] = per_protocol_seconds.get(protocol, 0.0) + float(
                cached.get("game_seconds", 0.0)
            )
        else:
            pending.append(spec)
    phase = "holdout" if split == "HOLDOUT" else "train"
    completed = len(specs) - len(pending)
    total_worker_seconds = 0.0
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        iterator = iter(pending)
        active: dict[Any, dict[str, Any]] = {}
        while True:
            while len(active) < workers and can_dispatch(phase, started_at, time.time()):
                item = next(iterator, None)
                if item is None:
                    break
                dispatch = time.time()
                deadline = active_unit_deadline(phase, started_at, dispatch)
                future = pool.submit(_eval_unit, str(root), item, deadline)
                active[future] = item
            if not active:
                break
            done, _waiting = wait(active, timeout=5, return_when=FIRST_COMPLETED)
            for future in done:
                spec = active.pop(future)
                result = future.result()
                completed += 1
                total_worker_seconds += result["seconds"]
                protocol = str(result["protocol"])
                per_protocol_seconds[protocol] = per_protocol_seconds.get(protocol, 0.0) + float(
                    result["seconds"]
                )
                if completed % 100 == 0:
                    print(
                        json.dumps(
                            {
                                "split": split,
                                "milestone": checkpoint_samples,
                                "complete_shards": completed,
                                "total_shards": len(specs),
                            }
                        ),
                        flush=True,
                    )
            if time.time() >= started_at + (11 if phase == "holdout" else 8.25) * 3600 and active:
                raise TimeoutError(f"F20 {split} active evaluation deadline passed")
    missing = [str(shard_path(root, spec)) for spec in specs if not shard_path(root, spec).exists()]
    result = {
        "split": split,
        "milestone": checkpoint_samples,
        "shards": len(specs),
        "complete_shards": completed,
        "games": completed * 4,
        "missing": missing,
        "wall_seconds": time.perf_counter() - started,
        "worker_seconds": total_worker_seconds,
        "per_protocol_game_seconds": dict(per_protocol_seconds),
    }
    atomic_json(
        root / "evaluation" / split / f"step_{checkpoint_samples:09d}" / "progress.json", result
    )
    return result


def _cluster_ci(
    values: np.ndarray[Any, Any], seed: int = 20020
) -> tuple[float, tuple[float, float]]:
    if values.shape != (96,) or not np.isfinite(values).all():
        raise ValueError("F20 original-seed cluster array differs")
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, 96, size=(10_000, 96))
    draws = values[indices].mean(axis=1)
    low, high = np.quantile(draws, [0.025, 0.975])
    return float(values.mean()), (float(low), float(high))


def summarize(root: Path = runner.FORMAL_ROOT) -> dict[str, Any]:
    """Classify only complete paired final games; preserve missing-task evidence."""
    began = time.perf_counter()
    plan_path = root / "frozen_plan.json"
    if not plan_path.exists():
        return {
            "execution_status": "BUDGET_INSUFFICIENT"
            if (
                (root / "pilot_summary.json").exists()
                and read_json(root / "pilot_summary.json").get("status") == "BUDGET_INSUFFICIENT"
            )
            else "INCOMPLETE",
            "learning_evidence_status": "NOT_ASSESSED",
            "promotion_status": "NOT_AUTHORIZED",
            "missing": [str(plan_path)],
        }
    plan = read_json(plan_path)
    target = int(plan["target"])
    expected = expected_game_counts()
    missing: list[str] = []
    for run_id in ("r0A", "r0B", "r1A", "r1B", "r2A", "r2B"):
        checkpoint = root / "formal" / run_id / f"milestone_{target:09d}.pt"
        progress = root / "formal" / run_id / "progress.json"
        if (
            not checkpoint.is_file()
            or not progress.is_file()
            or read_json(progress)["added_samples"] != target
        ):
            missing.append(str(checkpoint))
    for split, items in (
        ("DEV", plan["tasks"]["dev_shards"]),
        ("HOLDOUT", plan["tasks"]["holdout_shards"]),
    ):
        for candidate, samples, protocol, index, seed in items:
            spec = {
                "split": split,
                "candidate_id": candidate,
                "checkpoint_samples": samples,
                "protocol": protocol,
                "seed_index": index,
                "seed": seed,
            }
            if not shard_path(root, spec).is_file():
                missing.append(str(shard_path(root, spec)))
    if missing:
        result = {
            "execution_status": "INCOMPLETE",
            "learning_evidence_status": "NOT_ASSESSED",
            "promotion_status": "NOT_AUTHORIZED",
            "missing_count": len(missing),
            "missing": missing,
            "seconds": time.perf_counter() - began,
        }
        atomic_json(root / "missing.json", {"items": missing})
        atomic_json(root / "summary.json", result)
        return result
    g5_path = root / "checkpoints/G5.json"
    if not g5_path.is_file() or read_json(g5_path).get("status") != "PASS":
        result = {
            "execution_status": "INCOMPLETE",
            "learning_evidence_status": "NOT_ASSESSED",
            "promotion_status": "NOT_AUTHORIZED",
            "missing": [str(g5_path)],
            "completed_holdout_games": expected["holdout"],
            "seconds": time.perf_counter() - began,
        }
        atomic_json(root / "summary.json", result)
        return result
    holdout_specs = evaluation_specs(root, "HOLDOUT", target)
    if len(holdout_specs) != expected["holdout"] // 4:
        raise ValueError("F20 holdout task count differs")
    holdout_lookup = {
        (
            str(spec["candidate_id"]),
            str(spec["protocol"]),
            int(spec["seed_index"]),
        ): spec
        for spec in holdout_specs
    }
    if len(holdout_lookup) != len(holdout_specs):
        raise ValueError("F20 duplicate holdout task identity")
    protocols = tuple(F4_PROTOCOL_TEMPLATES)
    candidate_ids = ("D0", "r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
    ranks = np.full((7, 13, 96, 4), np.nan)
    firsts = np.full((7, 13, 96, 4), np.nan)
    margins = np.full((7, 13, 96, 4), np.nan)
    coverage: Counter[tuple[str, str]] = Counter()
    opportunity_totals: Counter[tuple[str, str, str]] = Counter()
    opportunity_seed_counts: Counter[tuple[str, str, str]] = Counter()
    opportunity_seeds: dict[tuple[str, str, str], set[int]] = {}
    for model_index, candidate in enumerate(candidate_ids):
        for ecology_index, protocol in enumerate(protocols):
            for seed_index in range(96):
                spec = holdout_lookup[(candidate, protocol, seed_index)]
                path = shard_path(root, spec)
                rows = read_json(path)["rows"]
                validate_eval_shard(
                    rows,
                    **{
                        key: spec[key]
                        for key in (
                            "split",
                            "candidate_id",
                            "checkpoint_samples",
                            "protocol",
                            "seed_index",
                            "seed",
                            "model_sha256",
                            "source_hashes",
                        )
                    },
                )
                for row in rows:
                    seat = int(row["focal"])
                    if (
                        not 0 <= seat < 4
                        or ranks[model_index, ecology_index, seed_index, seat]
                        == ranks[model_index, ecology_index, seed_index, seat]
                    ):
                        raise ValueError(f"F20 duplicate holdout seat: {path}")
                    ranks[model_index, ecology_index, seed_index, seat] = float(
                        row["terminal_rank"]
                    )
                    firsts[model_index, ecology_index, seed_index, seat] = float(row["first_place"])
                    margins[model_index, ecology_index, seed_index, seat] = float(
                        row["score_margin"]
                    )
                    coverage[(candidate, protocol)] += 1
                    for key, value in row["public_opportunities"].items():
                        if key == "role_entropy_sum":
                            continue
                        identity = (candidate, protocol, str(key))
                        opportunity_totals[identity] += int(value)
                        if int(value) > 0:
                            opportunity_seed_counts[identity] += 1
                            opportunity_seeds.setdefault(identity, set()).add(seed_index)
    if not (np.isfinite(ranks).all() and np.isfinite(firsts).all() and np.isfinite(margins).all()):
        raise ValueError("F20 holdout has nonfinite or missing results")
    if int(sum(coverage.values())) != expected["holdout"]:
        raise ValueError("F20 holdout count differs")
    pair: dict[str, np.ndarray[Any, Any]] = {}
    first_pair: dict[str, np.ndarray[Any, Any]] = {}
    for name, baseline, candidate in (
        ("B_minus_A", (1, 3, 5), (2, 4, 6)),
        ("B_minus_D0", (0, 0, 0), (2, 4, 6)),
        ("A_minus_D0", (0, 0, 0), (1, 3, 5)),
    ):
        pair[name] = np.stack(
            [
                (ranks[before] - ranks[after]).mean(axis=-1)
                for before, after in zip(baseline, candidate, strict=True)
            ]
        )
        first_pair[name] = np.stack(
            [
                (firsts[after] - firsts[before]).mean(axis=-1)
                for before, after in zip(baseline, candidate, strict=True)
            ]
        )
    mixed = [
        index
        for index, name in enumerate(protocols)
        if name.split("_")[0] in {"M7", "M8", "M9", "M10", "M11", "M12"}
    ]
    controls = [
        index
        for index, name in enumerate(protocols)
        if name.split("_")[0] in {"M1", "M2", "M3", "M4", "M13"}
    ]
    if len(mixed) != 6 or len(controls) != 5:
        raise ValueError("F20 mixed/control ecology membership differs")
    primary = {name: crossed_paired_ci(values[:, mixed, :]) for name, values in pair.items()}
    macro = {name: crossed_paired_ci(values) for name, values in pair.items()}
    controls_report: dict[str, Any] = {}
    retention: dict[str, bool] = {}
    for name, values in pair.items():
        entries = {}
        for index in controls:
            rank_stat = crossed_paired_ci(values[:, index : index + 1, :])
            first_stat = crossed_paired_ci(first_pair[name][:, index : index + 1, :])
            entries[protocols[index]] = {
                "rank": rank_stat,
                "first_place": first_stat,
                "pass": rank_stat[1][0] >= -0.10 and first_stat[1][0] >= -0.03,
            }
        controls_report[name] = entries
        retention[name] = all(item["pass"] for item in entries.values())
    bd = pair["B_minus_D0"]
    ad = pair["A_minus_D0"]
    b_retention = (
        retention["B_minus_A"]
        and retention["B_minus_D0"]
        and all(float(bd[:, index, :].mean()) >= -0.10 for index in mixed)
        and macro["B_minus_D0"][1][0] >= 0
    )
    a_retention = (
        retention["A_minus_D0"]
        and all(float(ad[:, index, :].mean()) >= -0.10 for index in mixed)
        and macro["A_minus_D0"][1][0] >= 0
    )
    ba_rep = [float(pair["B_minus_A"][index, mixed, :].mean()) for index in range(3)]
    gates = {
        "ba_primary": primary["B_minus_A"][0] >= 0.10 and primary["B_minus_A"][1][0] > 0,
        "bd_primary": primary["B_minus_D0"][0] >= 0.10 and primary["B_minus_D0"][1][0] > 0,
        "ad_primary": primary["A_minus_D0"][0] >= 0.10 and primary["A_minus_D0"][1][0] > 0,
        "b_consistency": sum(value > 0 for value in ba_rep) >= 2
        and all(value >= -0.10 for value in ba_rep),
        "b_retention": b_retention,
        "a_retention": a_retention,
    }
    result = {
        "execution_status": "COMPLETE",
        "learning_evidence_status": evidence_label("COMPLETE", **gates),
        "promotion_status": "NOT_AUTHORIZED",
        "main_comparisons": primary,
        "all_ecology_macro": macro,
        "controls": controls_report,
        "gates": gates,
        "training_replicate_B_minus_A": ba_rep,
        "per_replicate_seed_cluster_ci": {
            name: [
                _cluster_ci(values[index, mixed, :].mean(axis=0), seed=20020 + index)
                for index in range(3)
            ]
            for name, values in pair.items()
        },
        "holdout_games": expected["holdout"],
        "development_games": expected["dev"],
        "holdout_coverage": {
            f"{model}:{protocol}": count for (model, protocol), count in coverage.items()
        },
        "public_opportunity_descriptives": {
            ":".join(identity): {
                "decision_count": count,
                "game_count_with_event": opportunity_seed_counts[identity],
                "original_seed_count": len(opportunity_seeds.get(identity, set())),
            }
            for identity, count in opportunity_totals.items()
        },
        "seconds": time.perf_counter() - began,
    }
    atomic_json(root / "missing.json", {"items": []})
    atomic_json(root / "summary.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "dev", "holdout", "summarize"), default="smoke")
    parser.add_argument("--checkpoint", type=Path, default=runner.G1_ROOT / "g1_recovery.pt")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--root", type=Path, default=runner.FORMAL_ROOT)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--milestone", type=int, default=0)
    args = parser.parse_args()
    if args.mode == "smoke":
        result = smoke(args.checkpoint, args.seed)
    elif args.mode == "summarize":
        result = summarize(args.root)
    else:
        if args.milestone <= 0:
            raise ValueError("F20 dev/holdout evaluation requires --milestone")
        result = run_evaluation(args.root, args.mode.upper(), args.milestone, args.workers)
    print(json.dumps(result, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
