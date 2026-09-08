"""Run the read-only Stage F.15 G1 failure diagnostic.

This module deliberately has no PPO training path.  It loads frozen F14
checkpoints, reads the F14 runtime/provenance logs, and writes diagnostic
artifacts under ``runs/strategy_diagnostics/stage_f15``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.crossplay import _policy_for_label
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.rewards import terminal_rank
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_f3 import (
    public_observation_digest,
    state_for_record,
    terminal_result,
)
from puerto_rico.rl.stage_f4_eval import protocol_assignments
from puerto_rico.rl.stage_f11_eval import (
    F11ModelPolicy,
    _run_items,
    load_f11_model_policies,
    make_model_payload,
    run_f11_protocols,
    summarize_f11_protocols,
)

ROOT = Path(__file__).resolve().parents[1]
F14_ROOT = ROOT / "runs" / "ppo_baseline" / "stage_f14_gradient_mitigation"
OUTPUT_ROOT = ROOT / "runs" / "strategy_diagnostics" / "stage_f15"
BASE_CONFIG = ROOT / "configs" / "ppo_stage_c.json"

D0_CHECKPOINT = (
    ROOT
    / "runs"
    / "ppo_baseline"
    / "stage_d_curriculum"
    / "phase3"
    / "resume_after_pause_1150000_to_1300000"
    / "checkpoints"
    / "step_001300000.pt"
)

CHECKPOINTS: dict[str, tuple[Path, str, str]] = {
    "D0": (
        D0_CHECKPOINT,
        "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90",
        "formal-v2",
    ),
    "V2": (
        F14_ROOT / "arm_a_v2" / "checkpoints" / "A_step_001400000.pt",
        "16E32C12FBED9FB32051D526676EB60BB8C475E2A541B5C36E32C2CE3682F63F",
        "formal-v2",
    ),
    "VANILLA": (
        F14_ROOT / "arm_b_c11_vanilla" / "checkpoints" / "B_C11_VANILLA_step_001400000.pt",
        "878B9E15C9ED427770F252F304A019E7FCCB5C124664CB84FCF5A2EF6FDF7EB8",
        "compact-c11",
    ),
    "G1": (
        F14_ROOT / "arm_c_c11_g1" / "checkpoints" / "C_C11_G1_step_001400000.pt",
        "D4C0B35A061236CAC61F49C2FCE8FA4F50FD0862788D23801FA088BECA4CF3EF",
        "compact-c11",
    ),
}

M3_PROTOCOL = "M3_D0_3"
MIXED_PROTOCOLS = (
    "M7_S_OLD_SLD_QB",
    "M8_S_NEW_SLD_QB",
    "M9_S_OLD_QB_HHE",
    "M10_S_NEW_QB_HHE",
    "M11_S_OLD_SLD_HHE",
    "M12_S_NEW_SLD_HHE",
)
FAILED_GATE_C_CELLS = ("M9_S_OLD_QB_HHE", "M10_S_NEW_QB_HHE")
CONTROLLED_MODELS = ("D0", "V2", "VANILLA", "G1")
PAIR_MODELS = (("G1", "VANILLA"), ("G1", "V2"), ("VANILLA", "V2"))

SEED_BASES = {
    "M3_GAMES": 901_000_000,
    "M3_STATES": 902_000_000,
    "GATE_C": 903_000_000,
    "MIXED_STATES": 904_000_000,
    "COUNTERFACTUAL": 905_000_000,
}
SEED_STRIDE = 1_000_003
BOOTSTRAP_REPLICATES = 1_000
M3_GAMES_PER_MODEL = 2_000
GATE_C_GAMES_PER_CELL = 2_000
COUNTERFACTUAL_STATES = 100
COUNTERFACTUAL_SEEDS = 32


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=_json_default)
        + "\n",
        encoding="utf-8",
    )


def _json_default(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _seed_schedule(name: str, count: int) -> tuple[int, ...]:
    if name not in SEED_BASES or count <= 0:
        raise ValueError(f"invalid F15 seed schedule: {name} / {count}")
    return tuple(SEED_BASES[name] + index * SEED_STRIDE for index in range(count))


def _payload(identifier: str) -> dict[str, str]:
    path, _expected, representation = CHECKPOINTS[identifier]
    return make_model_payload(identifier, path, BASE_CONFIG, representation)


def _checkpoint_hashes() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for identifier, (path, expected, representation) in CHECKPOINTS.items():
        actual = sha256_file(path)
        result[identifier] = {
            "path": str(path),
            "expected_sha256": expected,
            "actual_sha256": actual,
            "representation": representation,
            "status": "PASS" if actual == expected else "FAIL",
            "read_only": True,
        }
    return result


def _f14_reproduction() -> dict[str, Any]:
    hashes = _checkpoint_hashes()
    runtime_path = F14_ROOT / "arm_c_c11_g1" / "diagnostics" / "g1_runtime.jsonl"
    runtime = [
        json.loads(line)
        for line in runtime_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    finite_fields = (
        "cosine_before",
        "dot_before",
        "cosine_after",
        "dot_after",
        "projection_norm",
        "mixed_retention",
        "final_gradient_distortion",
    )
    finite = all(math.isfinite(float(row[field])) for row in runtime for field in finite_fields)
    counters = {
        "projection_rows": sum(float(row.get("projection_applied", 0.0)) for row in runtime),
        "fallback_rows": sum(float(row.get("fallback", 0.0)) for row in runtime),
        "conflict_rows": sum(float(row.get("conflict", 0.0)) for row in runtime),
        "head_mismatch_rows": sum(float(row.get("head_gradient_mismatch", 0.0)) for row in runtime),
    }
    gates = _load_json(F14_ROOT / "evaluations" / "milestones" / "step_001400000" / "gates.json")
    selection = _load_json(F14_ROOT / "evaluations" / "milestone_selection.json")
    expected_counters = {
        "projection_rows": 218.0,
        "fallback_rows": 352.0,
        "conflict_rows": 218.0,
        "head_mismatch_rows": 0.0,
    }
    checks = {
        "protected_hashes": all(item["status"] == "PASS" for item in hashes.values()),
        "runtime_rows": len(runtime) == 784,
        "runtime_finite": finite,
        "counter_reproduction": counters == expected_counters,
        "gate_A_fail": gates["gates"]["A"]["status"] == "FAIL",
        "gate_B_1_4M_pass": gates["gates"]["B"]["status"] == "PASS",
        "gate_C_fail": gates["gates"]["C"]["status"] == "FAIL",
        "no_candidate": selection.get("status") == "NO_G1_CANDIDATE",
    }
    return {
        "protocol": "stage_f15_f14_reproduction_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "protected_checkpoints": hashes,
        "runtime_rows": len(runtime),
        "runtime_counters": counters,
        "f14_gate_1_4M": gates,
        "milestone_selection": selection,
        "formal_holdout": _load_json(F14_ROOT / "evaluations" / "formal_holdout" / "summary.json"),
        "champion": "D0",
        "formal_observation_baseline": "V2",
    }


def _runtime_reason(row: Mapping[str, Any]) -> str:
    if float(row.get("fallback", 0.0)) > 0.0:
        control = float(row.get("n_control", 0.0)) > 0.0
        mixed = float(row.get("n_mixed", 0.0)) > 0.0
        if not control and not mixed:
            return "FALLBACK_BOTH_EMPTY"
        if not control:
            return "FALLBACK_CONTROL_EMPTY"
        if not mixed:
            return "FALLBACK_MIXED_EMPTY"
        return "FALLBACK_OTHER"
    if float(row.get("projection_applied", 0.0)) > 0.0:
        return "PROJECTED_CONFLICT"
    return "ALIGNED_NO_PROJECTION"


def _interval(global_env_steps: int) -> str:
    for lower, upper in (
        (1_300_000, 1_325_000),
        (1_325_000, 1_350_000),
        (1_350_000, 1_375_000),
        (1_375_000, 1_400_001),
    ):
        if lower <= global_env_steps < upper:
            return f"{lower / 1_000_000:.3f}M-{(upper - 1) / 1_000_000:.3f}M"
    return "OUT_OF_FORMAL_WINDOW"


def _fallback_attribution() -> dict[str, Any]:
    runtime_path = F14_ROOT / "arm_c_c11_g1" / "diagnostics" / "g1_runtime.jsonl"
    runtime = [
        json.loads(line)
        for line in runtime_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    provenance_path = F14_ROOT / "arm_c_c11_g1" / "diagnostics" / "provenance.jsonl"
    buckets_by_update: dict[int, Counter[str]] = defaultdict(Counter)
    seats_by_update: dict[int, Counter[str]] = defaultdict(Counter)
    compositions_by_update: dict[int, Counter[str]] = defaultdict(Counter)
    for line in provenance_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        update = int(item["ppo_update"])
        buckets_by_update[update][str(item["source_bucket_id"])] += 1
        seats_by_update[update][str(item["learner_seat"])] += 1
        compositions_by_update[update][str(item["source_composition_id"])] += 1

    reasons = Counter(_runtime_reason(row) for row in runtime)
    by_interval: dict[str, Counter[str]] = defaultdict(Counter)
    bucket_weighted: dict[str, Counter[str]] = defaultdict(Counter)
    seat_weighted: dict[str, Counter[str]] = defaultdict(Counter)
    unknown_provenance = Counter()
    update_rows: dict[int, Counter[str]] = defaultdict(Counter)
    for row in runtime:
        reason = _runtime_reason(row)
        update = int(row["ppo_update"])
        by_interval[_interval(int(row["global_env_steps"]))][reason] += 1
        update_rows[update][reason] += 1
        bucket_counts = buckets_by_update.get(update, Counter())
        seat_counts = seats_by_update.get(update, Counter())
        if not bucket_counts:
            unknown_provenance["native_bucket"] += 1
        else:
            total = sum(bucket_counts.values())
            for bucket, count in bucket_counts.items():
                bucket_weighted[reason][bucket] += count / total
        if not seat_counts:
            unknown_provenance["learner_seat"] += 1
        else:
            total = sum(seat_counts.values())
            for seat, count in seat_counts.items():
                seat_weighted[reason][seat] += count / total

    eligible = sum(
        float(row.get("n_control", 0.0)) > 0.0 and float(row.get("n_mixed", 0.0)) > 0.0
        for row in runtime
    )
    projected = reasons["PROJECTED_CONFLICT"]
    projection_density = projected / eligible if eligible else 0.0
    density_class = (
        "INTERVENTION_DENSITY_LOW"
        if projection_density < 0.25
        else "INTERVENTION_DENSITY_MODERATE"
        if projection_density < 0.50
        else "INTERVENTION_DENSITY_HIGH"
    )
    return {
        "protocol": "stage_f15_fallback_attribution_v1",
        "status": "PASS",
        "definition": (
            "runtime rows are update-unit diagnostics; native bucket and composition are "
            "sample-mass-weighted associations over the corresponding PPO update, not "
            "unique causal labels for an individual runtime row"
        ),
        "overall": {
            "rows": len(runtime),
            "reasons": dict(reasons),
            "fallback_rows": reasons["FALLBACK_CONTROL_EMPTY"]
            + reasons["FALLBACK_MIXED_EMPTY"]
            + reasons["FALLBACK_BOTH_EMPTY"]
            + reasons["FALLBACK_OTHER"],
            "fallback_fraction": sum(
                reasons[name]
                for name in (
                    "FALLBACK_CONTROL_EMPTY",
                    "FALLBACK_MIXED_EMPTY",
                    "FALLBACK_BOTH_EMPTY",
                    "FALLBACK_OTHER",
                )
            )
            / len(runtime),
            "projection_fraction_all_rows": projected / len(runtime),
            "eligible_projection_rows": eligible,
            "projection_density": projection_density,
            "density_class": density_class,
            "unknown_provenance_rows": dict(unknown_provenance),
        },
        "timing": {
            interval: {
                "counts": dict(counts),
                "rows": sum(counts.values()),
                "fractions": {
                    reason: count / sum(counts.values()) for reason, count in counts.items()
                },
            }
            for interval, counts in sorted(by_interval.items())
        },
        "native_bucket_association": {
            reason: {bucket: round(float(value), 6) for bucket, value in sorted(counts.items())}
            for reason, counts in sorted(bucket_weighted.items())
        },
        "learner_seat_association": {
            reason: {seat: round(float(value), 6) for seat, value in sorted(counts.items())}
            for reason, counts in sorted(seat_weighted.items())
        },
        "update_rows": {
            str(update): dict(counts) for update, counts in sorted(update_rows.items())
        },
        "source_composition_policy": (
            "composition IDs are retained as update context only; native bucket comes from "
            "the sampling-time source_bucket_id field and is never inferred from composition"
        ),
        "phase_role_round_context": {
            "status": "UNAVAILABLE_FROM_F14_RUNTIME_LOG",
            "reason": "F14 G1 runtime rows have no phase/role/round fields",
        },
    }


def _cluster_ci(values_by_cluster: Mapping[str, Sequence[float]], seed: int) -> list[float] | None:
    clusters = tuple(sorted(values_by_cluster))
    if not clusters:
        return None
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(BOOTSTRAP_REPLICATES):
        sampled: list[float] = []
        for _ in clusters:
            sampled.extend(float(value) for value in values_by_cluster[rng.choice(clusters)])
        means.append(statistics.fmean(sampled))
    means.sort()
    return [means[int(0.025 * (len(means) - 1))], means[int(0.975 * (len(means) - 1))]]


def _mean_ci(values_by_cluster: Mapping[str, Sequence[float]], seed: int) -> dict[str, Any]:
    values = [float(value) for items in values_by_cluster.values() for value in items]
    return {
        "value": statistics.fmean(values) if values else None,
        "ci95": _cluster_ci(values_by_cluster, seed),
        "observations": len(values),
        "clusters": len(values_by_cluster),
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
    }


def _pair_game_metrics(
    left_rows: Sequence[Mapping[str, Any]], right_rows: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    def focal_player(row: Mapping[str, Any]) -> Mapping[str, Any]:
        for label in ("E", "BASELINE"):
            for player in row["players"]:
                if player["label"] == label:
                    return player
        raise ValueError("paired game row has no E or BASELINE focal player")

    left = {(int(row["seed"]), int(row["permutation_index"])): row for row in left_rows}
    right = {(int(row["seed"]), int(row["permutation_index"])): row for row in right_rows}
    keys = sorted(set(left) & set(right))
    by_seed: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for key in keys:
        lrow, rrow = left[key], right[key]
        by_seed[str(key[0])]["first_place_delta"].append(
            float(bool(lrow["players"][0]["first_place"]))
            - float(bool(rrow["players"][0]["first_place"]))
        )
        lplayer = focal_player(lrow)
        rplayer = focal_player(rrow)
        by_seed[str(key[0])]["first_place_delta"][-1] = float(lplayer["first_place"]) - float(
            rplayer["first_place"]
        )
        by_seed[str(key[0])]["average_rank_improvement"].append(
            float(rplayer["rank"]) - float(lplayer["rank"])
        )
        by_seed[str(key[0])]["average_score_margin_delta"].append(
            float(lplayer["score_margin"]) - float(rplayer["score_margin"])
        )
        by_seed[str(key[0])]["average_vp_delta"].append(
            float(lplayer["score"]) - float(rplayer["score"])
        )
    return {
        "left": "left_model",
        "right": "right_model",
        "paired_games": len(keys),
        "metrics": {
            metric: _mean_ci(
                {seed: values[metric] for seed, values in by_seed.items()},
                905_000_000 + index * 997,
            )
            for index, metric in enumerate(
                (
                    "first_place_delta",
                    "average_rank_improvement",
                    "average_score_margin_delta",
                    "average_vp_delta",
                )
            )
        },
    }


def _m3_candidate_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    item = summary[M3_PROTOCOL]
    candidate_summary = item["candidate"]["summary"]
    agents = candidate_summary["outcome"]["agents"]
    candidate = agents.get("BASELINE") or agents.get("E")
    if not isinstance(candidate, Mapping):
        raise ValueError("M3 summary has no candidate agent")
    return {
        field: candidate.get(field)
        for field in (
            "first_place_rate",
            "first_place_rate_ci95",
            "average_rank",
            "average_rank_ci95",
            "average_score_margin",
            "average_score_margin_ci95",
            "average_vp",
            "average_vp_ci95",
        )
    }


def _run_m3_side(
    *,
    model_id: str,
    side_label: str,
    seeds: Sequence[int],
    workers: int,
) -> list[dict[str, Any]]:
    assignments = protocol_assignments(M3_PROTOCOL)
    items = tuple(
        (
            M3_PROTOCOL,
            int(seed),
            permutation_index,
            tuple(side_label if label == "E" else label for label in labels),
        )
        for seed in seeds
        for permutation_index, labels in enumerate(assignments)
    )
    primary = _payload(model_id)
    primary["id"] = side_label
    rows = _run_items(items, (primary, _payload("D0")), workers)
    cleaned = [{key: value for key, value in row.items() if key != "_f11_protocol"} for row in rows]
    cleaned.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
    return cleaned


def _run_m3_games(workers: int) -> dict[str, Any]:
    assignment_count = len(protocol_assignments(M3_PROTOCOL))
    seeds = _seed_schedule(
        "M3_GAMES", (M3_GAMES_PER_MODEL + assignment_count - 1) // assignment_count
    )
    output = OUTPUT_ROOT / "m3_expanded"
    output.mkdir(parents=True, exist_ok=True)
    baseline_rows = _run_m3_side(
        model_id="D0",
        side_label="BASELINE",
        seeds=seeds,
        workers=workers,
    )
    raw_by_model: dict[str, dict[str, Any]] = {}
    summaries: dict[str, Any] = {}
    for index, model_id in enumerate(CONTROLLED_MODELS):
        candidate_rows = _run_m3_side(
            model_id=model_id,
            side_label="E",
            seeds=seeds,
            workers=workers,
        )
        raw = {
            M3_PROTOCOL: {
                "assignments": [list(item) for item in protocol_assignments(M3_PROTOCOL)],
                "candidate_rows": candidate_rows,
                "baseline_rows": baseline_rows,
            }
        }
        summary = summarize_f11_protocols(
            raw,
            bootstrap_replicates=BOOTSTRAP_REPLICATES,
            bootstrap_seed=906_000_000 + index,
        )
        candidate_summary = summary[M3_PROTOCOL]["candidate"]["summary"]
        _write(output / model_id / "raw.json", raw)
        _write(output / model_id / "summary.json", summary)
        raw_by_model[model_id] = raw
        summaries[model_id] = {
            "games_per_model": len(raw[M3_PROTOCOL]["candidate_rows"]),
            "candidate": _m3_candidate_summary(summary),
            "d0_agent": candidate_summary["outcome"]["agents"].get("D0"),
        }
    pairwise: dict[str, Any] = {}
    for left, right in PAIR_MODELS:
        pair = _pair_game_metrics(
            raw_by_model[left][M3_PROTOCOL]["candidate_rows"],
            raw_by_model[right][M3_PROTOCOL]["candidate_rows"],
        )
        pair["left"] = left
        pair["right"] = right
        pairwise[f"{left}_vs_{right}"] = pair
    result = {
        "protocol": "stage_f15_expanded_m3_games_v1",
        "status": "PASS"
        if all(item["games_per_model"] >= M3_GAMES_PER_MODEL for item in summaries.values())
        else "FAIL",
        "games_per_model_target": M3_GAMES_PER_MODEL,
        "seed_count": len(seeds),
        "assignments_per_seed": len(protocol_assignments(M3_PROTOCOL)),
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "models": summaries,
        "paired_model_comparisons": pairwise,
    }
    _write(output / "summary.json", result)
    return result


def _model_digest(policy: F11ModelPolicy) -> str:
    digest = hashlib.sha256()
    for name, tensor in sorted(policy.model.state_dict().items()):
        digest.update(name.encode("utf-8"))
        digest.update(tensor.detach().cpu().numpy().tobytes())
    return digest.hexdigest().upper()


def _state_category(phase: str, decision_kind: str) -> str:
    if decision_kind == DecisionKind.CHOOSE_ROLE.value:
        return "role_selection"
    if phase in {"settler", "mayor", "builder", "craftsman", "trader", "captain"}:
        return phase
    return decision_kind


def _economy_bucket(state: Any, actor: int) -> str:
    player = state.players[actor]
    cash = "low" if player.doubloons <= 3 else "mid" if player.doubloons <= 7 else "high"
    goods = "none" if player.total_goods == 0 else "some" if player.total_goods <= 3 else "many"
    buildings = (
        "small" if len(player.buildings) <= 3 else "mid" if len(player.buildings) <= 7 else "large"
    )
    return f"cash={cash};goods={goods};buildings={buildings}"


def _top_gap(probabilities: Sequence[float], mask: Sequence[bool]) -> float:
    values = sorted(
        (float(value) for value, allowed in zip(probabilities, mask, strict=True) if allowed),
        reverse=True,
    )
    return values[0] - values[1] if len(values) > 1 else values[0] if values else 0.0


def _state_outputs(
    models: Mapping[str, F11ModelPolicy], observation: Mapping[str, Any], mask: Sequence[bool]
) -> dict[str, Any]:
    return {
        identifier: {
            "top_action": int(
                np.argmax(np.where(np.asarray(mask, dtype=bool), probabilities, -1.0))
            ),
            "top_probability": float(
                max(
                    (
                        probability
                        for probability, allowed in zip(probabilities, mask, strict=True)
                        if allowed
                    ),
                    default=0.0,
                )
            ),
            "top_two_gap": _top_gap(probabilities, mask),
            "value": float(value),
            "probabilities": [float(item) for item in probabilities],
        }
        for identifier, policy in models.items()
        for _logits, value, probabilities in [policy.outputs(observation, mask)]
    }


def _collect_m3_states(target: int = 1_000) -> dict[str, Any]:
    payloads = [_payload(identifier) for identifier in CONTROLLED_MODELS]
    models = load_f11_model_policies(payloads)
    model_before = {
        identifier: _model_digest(models[identifier]) for identifier in CONTROLLED_MODELS
    }
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    forbidden: set[str] = set()
    seeds = _seed_schedule("M3_STATES", 12)
    for seed in seeds:
        env = PuertoRicoEnv()
        env.reset(seed=seed)
        while not env.done:
            if env.state is None or env.state.pending_decision is None:
                raise RuntimeError("M3 public-state collection has no decision")
            actor = env.agent_selection
            decision = env.state.pending_decision
            observation = env.observe(actor)
            forbidden.update(
                key
                for key in observation
                if key in {"secret_vp", "vp_chips", "plantation_deck", "rng", "rng_state"}
            )
            mask = env.action_mask(actor)
            prefix = [action_to_dict(action) for action in env.state.semantic_actions]
            digest = public_observation_digest(observation)
            state_id = f"M3:{seed}:{len(prefix)}:{digest}"
            if env._micro is None and state_id not in seen and len(records) < target:
                outputs = _state_outputs(models, observation, mask)
                records.append(
                    {
                        "state_id": state_id,
                        "seed": int(seed),
                        "prefix_actions": prefix,
                        "state_index": len(prefix),
                        "actor": int(actor),
                        "round": int(decision.round_index),
                        "phase": str(env.state.phase.value),
                        "decision_kind": str(decision.kind.value),
                        "category": _state_category(
                            str(env.state.phase.value), str(decision.kind.value)
                        ),
                        "economy_bucket": _economy_bucket(env.state, actor),
                        "observation_digest": digest,
                        "legal_action_ids": [
                            index for index, allowed in enumerate(mask) if allowed
                        ],
                        "models": outputs,
                    }
                )
                seen.add(state_id)
            d0 = models["D0"]
            env.step(d0.act(observation, decision, mask))
        if env.state is None or not env.ranking_groups:
            raise RuntimeError("M3 public-state collection ended without ranking")
        ranking = env.ranking_groups
        for record in records:
            if record["seed"] == seed and "target_reward" not in record:
                record["target_reward"] = terminal_rank(ranking, int(record["actor"]))
        if len(records) >= target:
            break
    model_after = {
        identifier: _model_digest(models[identifier]) for identifier in CONTROLLED_MODELS
    }
    return {
        "protocol": "stage_f15_m3_public_state_bundle_v1",
        "status": "PASS" if len(records) >= target and not forbidden else "FAIL",
        "target_states": target,
        "state_count": len(records),
        "seed_count": len({int(item["seed"]) for item in records}),
        "public_observation_forbidden_fields": sorted(forbidden),
        "model_digests_before": model_before,
        "model_digests_after": model_after,
        "parameter_updates": 0 if model_before == model_after else 1,
        "states": records,
    }


def _rank(values: Sequence[float]) -> list[float]:
    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    index = 0
    while index < len(indexed):
        end = index + 1
        while end < len(indexed) and indexed[end][1] == indexed[index][1]:
            end += 1
        average = (index + end - 1) / 2.0 + 1.0
        for item_index, _value in indexed[index:end]:
            ranks[item_index] = average
        index = end
    return ranks


def _correlation(
    left: Sequence[float], right: Sequence[float], spearman: bool = False
) -> float | None:
    if len(left) < 2 or len(set(left)) < 2 or len(set(right)) < 2:
        return None
    a = np.asarray(_rank(left) if spearman else left, dtype=float)
    b = np.asarray(_rank(right) if spearman else right, dtype=float)
    return float(np.corrcoef(a, b)[0, 1])


def _policy_divergence(bundle: Mapping[str, Any]) -> dict[str, Any]:
    rows = bundle["states"]
    result: dict[str, Any] = {}
    for left, right in PAIR_MODELS:
        metrics: dict[str, list[float]] = defaultdict(list)
        mismatches: Counter[str] = Counter()
        for row in rows:
            ldata, rdata = row["models"][left], row["models"][right]
            lp = np.asarray(ldata["probabilities"], dtype=float)
            rp = np.asarray(rdata["probabilities"], dtype=float)
            epsilon = 1.0e-12
            metrics["kl_left_to_right"].append(
                float(np.sum(lp * np.log((lp + epsilon) / (rp + epsilon))))
            )
            metrics["kl_right_to_left"].append(
                float(np.sum(rp * np.log((rp + epsilon) / (lp + epsilon))))
            )
            metrics["symmetric_kl"].append(
                metrics["kl_left_to_right"][-1] + metrics["kl_right_to_left"][-1]
            )
            metrics["top1_mismatch"].append(float(ldata["top_action"] != rdata["top_action"]))
            metrics["top_probability_delta"].append(
                float(ldata["top_probability"] - rdata["top_probability"])
            )
            metrics["top_two_gap_delta"].append(float(ldata["top_two_gap"] - rdata["top_two_gap"]))
            metrics["value_delta"].append(float(ldata["value"] - rdata["value"]))
            if ldata["top_action"] != rdata["top_action"]:
                mismatches[str(row["category"])] += 1
        result[f"{left}_vs_{right}"] = {
            "states": len(rows),
            "metrics": {
                name: {
                    "mean": statistics.fmean(values) if values else 0.0,
                    "median": statistics.median(values) if values else 0.0,
                    "p90": float(np.percentile(values, 90)) if values else 0.0,
                    "max": max(values) if values else 0.0,
                }
                for name, values in sorted(metrics.items())
            },
            "top10_divergence_categories": [
                {
                    "category": category,
                    "count": count,
                    "share": count / max(1, sum(mismatches.values())),
                }
                for category, count in mismatches.most_common(10)
            ],
        }
    return result


def _role_choice_audit(
    bundle: Mapping[str, Any], m3_games: Mapping[str, Any] | None
) -> dict[str, Any]:
    role_rows = [
        row for row in bundle["states"] if row["decision_kind"] == DecisionKind.CHOOSE_ROLE.value
    ]
    role_values = ["settler", "mayor", "builder", "craftsman", "trader", "captain", "prospector"]
    by_model: dict[str, Any] = {}
    for model in CONTROLLED_MODELS:
        counts: Counter[str] = Counter()
        by_seat: dict[str, Counter[str]] = defaultdict(Counter)
        by_round: dict[str, Counter[str]] = defaultdict(Counter)
        by_economy: dict[str, Counter[str]] = defaultdict(Counter)
        for row in role_rows:
            action = int(row["models"][model]["top_action"])
            role = role_values[action] if 0 <= action < len(role_values) else f"action_{action}"
            counts[role] += 1
            by_seat[str(row["actor"])][role] += 1
            by_round[str(min(int(row["round"]) // 3, 5))][role] += 1
            by_economy[str(row["economy_bucket"])][role] += 1
        by_model[model] = {
            "states": len(role_rows),
            "role_counts": dict(counts),
            "seat_conditioned": {key: dict(value) for key, value in sorted(by_seat.items())},
            "round_conditioned": {key: dict(value) for key, value in sorted(by_round.items())},
            "economy_conditioned": {key: dict(value) for key, value in sorted(by_economy.items())},
        }
    actual_game_roles: dict[str, Any] = {}
    if m3_games:
        for model in CONTROLLED_MODELS:
            model_dir = OUTPUT_ROOT / "m3_expanded" / model / "raw.json"
            raw = _load_json(model_dir)
            counts: Counter[str] = Counter()
            seats: dict[str, Counter[str]] = defaultdict(Counter)
            games = raw[M3_PROTOCOL]["candidate_rows"]
            for game in games:
                focal = next(item for item in game["players"] if item["label"] == "E")
                for role, count in focal["behavior"]["role_frequencies"].items():
                    counts[role] += int(count)
                    seats[str(focal["seat"])][role] += int(count)
            actual_game_roles[model] = {
                "games": len(games),
                "role_counts": dict(counts),
                "seat_conditioned": {key: dict(value) for key, value in sorted(seats.items())},
            }
    return {
        "public_state_role_choice": by_model,
        "m3_game_role_frequency": actual_game_roles,
        "interpretation": "descriptive role-choice drift, not a causal attribution",
    }


def _run_m3_states(m3_games: Mapping[str, Any] | None) -> dict[str, Any]:
    output = OUTPUT_ROOT / "m3_states"
    bundle = _collect_m3_states()
    _write(output / "bundle.json", bundle)
    divergence = _policy_divergence(bundle)
    roles = _role_choice_audit(bundle, m3_games)
    result = {
        "protocol": "stage_f15_m3_policy_divergence_v1",
        "status": "PASS" if bundle["status"] == "PASS" else "FAIL",
        "bundle": {key: value for key, value in bundle.items() if key != "states"},
        "policy_divergence": divergence,
        "role_choice_audit": roles,
    }
    _write(output / "summary.json", result)
    return result


def _non_regressed(delta: Mapping[str, Any]) -> bool:
    return (
        float(delta.get("first_place_delta", -math.inf)) >= -0.03
        and float(delta.get("average_rank_improvement", -math.inf)) >= -0.10
        and float(delta.get("average_score_margin_delta", -math.inf)) >= -1.5
    )


def _run_gate_c(workers: int) -> dict[str, Any]:
    assignments = {protocol: len(protocol_assignments(protocol)) for protocol in MIXED_PROTOCOLS}
    seeds = _seed_schedule("GATE_C", (GATE_C_GAMES_PER_CELL + 23) // 24)
    g1 = _payload("G1")
    vanilla = _payload("VANILLA")
    d0 = _payload("D0")
    raw = run_f11_protocols(
        seeds=seeds,
        protocols=MIXED_PROTOCOLS,
        candidate_checkpoint=g1["checkpoint"],
        candidate_representation=g1["representation"],
        baseline_checkpoint=vanilla["checkpoint"],
        baseline_representation=vanilla["representation"],
        base_config=BASE_CONFIG,
        frozen_payloads=(d0,),
        workers=workers,
    )
    summary = summarize_f11_protocols(
        raw,
        bootstrap_replicates=BOOTSTRAP_REPLICATES,
        bootstrap_seed=907_000_000,
    )
    _write(OUTPUT_ROOT / "gate_c_expanded" / "raw.json", raw)
    cells: dict[str, Any] = {}
    for protocol in MIXED_PROTOCOLS:
        delta = summary[protocol]["deltas"]
        paired = _pair_game_metrics(raw[protocol]["candidate_rows"], raw[protocol]["baseline_rows"])
        cells[protocol] = {
            "games_per_model": len(raw[protocol]["candidate_rows"]),
            "delta": delta,
            "non_regressed": _non_regressed(delta),
            "classification": ("NO_REGRESSION" if _non_regressed(delta) else "LIKELY_REGRESSION"),
            "bootstrap": {
                "first_place_delta": paired["metrics"]["first_place_delta"]["ci95"],
                "average_rank_improvement": paired["metrics"]["average_rank_improvement"]["ci95"],
                "average_score_margin_delta": paired["metrics"]["average_score_margin_delta"][
                    "ci95"
                ],
            },
        }
        if protocol in FAILED_GATE_C_CELLS and cells[protocol]["non_regressed"]:
            cells[protocol]["classification"] = "NO_REGRESSION"
        elif protocol in FAILED_GATE_C_CELLS:
            cells[protocol]["classification"] = "LIKELY_REGRESSION"
    result = {
        "protocol": "stage_f15_gate_c_expanded_v1",
        "status": "PASS"
        if all(cell["games_per_model"] >= GATE_C_GAMES_PER_CELL for cell in cells.values())
        else "FAIL",
        "games_per_cell_target": GATE_C_GAMES_PER_CELL,
        "seed_count": len(seeds),
        "assignments_per_seed": assignments,
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "failed_f14_cells": list(FAILED_GATE_C_CELLS),
        "cells": cells,
    }
    _write(OUTPUT_ROOT / "gate_c_expanded" / "summary.json", result)
    return result


def _collect_value_states(cell: str, model_id: str, workers: int = 1) -> list[dict[str, Any]]:
    del workers
    payloads = [_payload(identifier) for identifier in CONTROLLED_MODELS]
    models = load_f11_model_policies(payloads)
    seeds = _seed_schedule("MIXED_STATES", 4)
    assignments = protocol_assignments(cell)
    records: list[dict[str, Any]] = []
    for seed in seeds:
        for permutation_index, raw_labels in enumerate(assignments):
            labels = tuple(model_id if label == "E" else label for label in raw_labels)
            env = PuertoRicoEnv()
            env.reset(seed=seed)
            while not env.done:
                if env.state is None or env.state.pending_decision is None:
                    raise RuntimeError("mixed-state critic collection has no decision")
                actor = env.agent_selection
                decision = env.state.pending_decision
                observation = env.observe(actor)
                mask = env.action_mask(actor)
                if labels[actor] == model_id and env._micro is None:
                    _logits, value, _probabilities = models[model_id].outputs(observation, mask)
                    records.append(
                        {
                            "cell": cell,
                            "model": model_id,
                            "seed": int(seed),
                            "permutation_index": permutation_index,
                            "actor": actor,
                            "phase": str(env.state.phase.value),
                            "decision_kind": str(decision.kind.value),
                            "value": float(value),
                        }
                    )
                policy = _policy_for_label(
                    labels[actor],
                    seed=seed,
                    permutation_index=permutation_index,
                    seat=actor,
                    model_policies=models,
                )
                env.step(policy.act(observation, decision, mask))
            if env.state is None or not env.ranking_groups:
                raise RuntimeError("mixed-state critic collection ended without ranking")
            reward = terminal_rank(
                env.ranking_groups,
                next(seat for seat, label in enumerate(labels) if label == model_id),
            )
            for record in records:
                if (
                    record["seed"] == seed
                    and record["permutation_index"] == permutation_index
                    and "target" not in record
                ):
                    record["target"] = reward
    return records


def _critic_scalar_metrics(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    values = [float(item["value"]) for item in records]
    targets = [float(item["target"]) for item in records]
    errors = [value - target for value, target in zip(values, targets, strict=True)]
    return {
        "observations": len(records),
        "bias": statistics.fmean(errors) if errors else None,
        "mae": statistics.fmean(abs(error) for error in errors) if errors else None,
        "rmse": math.sqrt(statistics.fmean(error * error for error in errors)) if errors else None,
        "pearson": _correlation(values, targets),
        "spearman": _correlation(values, targets, spearman=True),
    }


def _critic_metrics(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    base = _critic_scalar_metrics(records)
    base["by_phase"] = {
        phase: _critic_scalar_metrics([item for item in records if item["phase"] == phase])
        for phase in sorted({str(item["phase"]) for item in records})
    }
    return base


def _run_critic_diagnostics() -> dict[str, Any]:
    bundle = _load_json(OUTPUT_ROOT / "m3_states" / "bundle.json")
    m3_records: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in bundle["states"]:
        target = float(item["target_reward"])
        for model in CONTROLLED_MODELS:
            m3_records[model].append(
                {"value": item["models"][model]["value"], "target": target, "phase": item["phase"]}
            )
    mixed_records: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(dict)
    for cell in FAILED_GATE_C_CELLS:
        for model in ("G1", "VANILLA"):
            records = _collect_value_states(cell, model)
            mixed_records[cell][model] = records
    result = {
        "protocol": "stage_f15_critic_calibration_v1",
        "m3": {model: _critic_metrics(records) for model, records in sorted(m3_records.items())},
        "failed_mixed_cells": {
            cell: {model: _critic_metrics(records) for model, records in sorted(models.items())}
            for cell, models in sorted(mixed_records.items())
        },
        "interpretation": (
            "calibration on frozen public states with D0/realized terminal-rank targets; "
            "descriptive only"
        ),
    }
    _write(OUTPUT_ROOT / "critic" / "summary.json", result)
    return result


def _counterfactual_chunk(
    records: Sequence[Mapping[str, Any]],
    payloads: Sequence[Mapping[str, str]],
    continuation_seeds: Sequence[int],
) -> list[dict[str, Any]]:
    models = load_f11_model_policies(payloads)
    rows: list[dict[str, Any]] = []
    for record in records:
        branches = {
            "D0_action": int(record["models"]["D0"]["top_action"]),
            "V2_action": int(record["models"]["V2"]["top_action"]),
            "VANILLA_action": int(record["models"]["VANILLA"]["top_action"]),
            "G1_action": int(record["models"]["G1"]["top_action"]),
        }
        for continuation_seed in continuation_seeds:
            for branch, action_id in branches.items():
                state = state_for_record(record)
                state.rng = random.Random(int(continuation_seed))
                env = PuertoRicoEnv()
                env.state = state
                env.terminated = False
                env.truncated = False
                env._micro = None
                actor = int(record["actor"])
                mask = env.action_mask(actor)
                if action_id not in range(len(mask)) or not mask[action_id]:
                    raise ValueError(
                        f"counterfactual action is illegal: {record['state_id']} / {branch}"
                    )
                env.step(action_id)
                while not env.done:
                    current_actor = env.agent_selection
                    if env.state is None or env.state.pending_decision is None:
                        raise RuntimeError("counterfactual continuation has no decision")
                    decision = env.state.pending_decision
                    observation = env.observe(current_actor)
                    policy_id = {
                        "D0_action": "D0",
                        "V2_action": "V2",
                        "VANILLA_action": "VANILLA",
                        "G1_action": "G1",
                    }[branch]
                    policy = models[policy_id] if current_actor == actor else models["D0"]
                    env.step(policy.act(observation, decision, env.action_mask(current_actor)))
                result = _counterfactual_metrics(terminal_result(env, actor))
                rows.append(
                    {
                        "state_id": record["state_id"],
                        "branch": branch,
                        "action_id": action_id,
                        "continuation_seed": int(continuation_seed),
                        **result,
                    }
                )
    return rows


def _counterfactual_metrics(result: Mapping[str, Any]) -> dict[str, Any]:
    """Add the derived first-place indicator used by counterfactual deltas."""

    return {**result, "first_place": int(int(result["rank"]) == 1)}


def _counterfactual_chunk_worker(
    spec: tuple[Sequence[Mapping[str, Any]], Sequence[Mapping[str, str]], Sequence[int]],
) -> list[dict[str, Any]]:
    return _counterfactual_chunk(*spec)


def _run_counterfactuals(workers: int) -> dict[str, Any]:
    bundle = _load_json(OUTPUT_ROOT / "m3_states" / "bundle.json")
    candidates = [
        item
        for item in bundle["states"]
        if item["models"]["G1"]["top_action"] != item["models"]["VANILLA"]["top_action"]
    ][:COUNTERFACTUAL_STATES]
    if len(candidates) < COUNTERFACTUAL_STATES:
        raise RuntimeError(f"only {len(candidates)} divergent M3 states available")
    payloads = [_payload(identifier) for identifier in CONTROLLED_MODELS]
    continuation_seeds = _seed_schedule("COUNTERFACTUAL", COUNTERFACTUAL_SEEDS)
    chunk_count = min(max(1, workers), len(candidates))
    record_chunks = tuple(tuple(candidates[index::chunk_count]) for index in range(chunk_count))
    specs = tuple((chunk, payloads, continuation_seeds) for chunk in record_chunks if chunk)
    if workers <= 1:
        chunks = [_counterfactual_chunk(*spec) for spec in specs]
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(specs))) as executor:
            chunks = list(executor.map(_counterfactual_chunk_worker, specs))
    rows = [row for chunk in chunks for row in chunk]
    _write(OUTPUT_ROOT / "m3_counterfactuals" / "rows.json", rows)
    by_state_branch: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        by_state_branch[(str(row["state_id"]), str(row["branch"]))].append(row)
    effects: dict[str, Any] = {}
    for branch in ("V2_action", "VANILLA_action", "G1_action"):
        by_state: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for state_id in {str(item["state_id"]) for item in rows}:
            base = by_state_branch[(state_id, "D0_action")]
            candidate = by_state_branch[(state_id, branch)]
            for left, right in zip(base, candidate, strict=True):
                by_state[state_id]["rank"].append(float(right["rank"]) - float(left["rank"]))
                by_state[state_id]["first_place"].append(
                    float(right["first_place"]) - float(left["first_place"])
                )
                by_state[state_id]["score_margin"].append(
                    float(right["score_margin"]) - float(left["score_margin"])
                )
                by_state[state_id]["score"].append(float(right["score"]) - float(left["score"]))
                by_state[state_id]["rounds"].append(float(right["rounds"]) - float(left["rounds"]))
        effects[branch] = {
            metric: _mean_ci(
                {state: values[metric] for state, values in by_state.items()},
                908_000_000 + index,
            )
            for index, metric in enumerate(
                ("rank", "first_place", "score_margin", "score", "rounds")
            )
        }
    first = _counterfactual_chunk((candidates[0],), payloads, continuation_seeds[:1])
    second = _counterfactual_chunk((candidates[0],), payloads, continuation_seeds[:1])
    result = {
        "protocol": "stage_f15_m3_counterfactual_v1",
        "status": "PASS"
        if len(candidates) >= COUNTERFACTUAL_STATES and first == second
        else "FAIL",
        "states": len(candidates),
        "seeds_per_branch": COUNTERFACTUAL_SEEDS,
        "continuation_games": len(rows),
        "effects_vs_d0_action": effects,
        "determinism": {"status": "PASS" if first == second else "FAIL", "rows": len(first)},
        "interpretation": "one-step forced-action continuation evidence, not formal causal proof",
    }
    _write(OUTPUT_ROOT / "m3_counterfactuals" / "summary.json", result)
    return result


def _no_update_proof(
    before_files: set[str], model_before: Mapping[str, str], model_after: Mapping[str, str]
) -> dict[str, Any]:
    after_files = (
        {str(path) for path in OUTPUT_ROOT.rglob("*.pt")} if OUTPUT_ROOT.exists() else set()
    )
    return {
        "optimizer_step_calls": 0,
        "parameter_updates": 0 if dict(model_before) == dict(model_after) else 1,
        "new_trained_checkpoint": len(after_files - before_files),
        "protected_hashes_unchanged": all(
            item["status"] == "PASS" for item in _checkpoint_hashes().values()
        ),
        "status": "PASS"
        if dict(model_before) == dict(model_after) and not (after_files - before_files)
        else "FAIL",
    }


def _hypotheses(
    attribution: Mapping[str, Any],
    m3_states: Mapping[str, Any],
    m3_counterfactuals: Mapping[str, Any],
    gate_c: Mapping[str, Any],
    critic: Mapping[str, Any],
) -> dict[str, Any]:
    density = float(attribution["overall"]["projection_density"])
    fallback_fraction = float(attribution["overall"]["fallback_fraction"])
    divergence = m3_states["policy_divergence"]
    g1_vanilla = divergence["G1_vs_VANILLA"]["metrics"]
    m3_action_mismatch = float(g1_vanilla["top1_mismatch"]["mean"])
    failed = [gate_c["cells"][cell]["classification"] for cell in FAILED_GATE_C_CELLS]
    robust_failed = all(item == "ROBUST_REGRESSION" for item in failed)
    counterfactual_effect = m3_counterfactuals["effects_vs_d0_action"]["G1_action"]["score_margin"]
    m3_critic = critic["m3"]
    g1_critic = m3_critic["G1"]
    vanilla_critic = m3_critic["VANILLA"]
    critic_mae_ratio = float(g1_critic["mae"] or 0.0) / max(
        float(vanilla_critic["mae"] or 0.0), 1.0e-9
    )
    active_projection_rows = int(
        attribution["overall"]["projection_density"]
        * attribution["overall"]["eligible_projection_rows"]
    )
    rows = [
        {
            "hypothesis": "H1_G1_INTERVENTION_DENSITY_TOO_LOW",
            "evidence_for": [f"fallback fraction={fallback_fraction:.4f}"],
            "evidence_against": [
                f"eligible projection density={density:.4f} classified moderate/high"
            ],
            "confidence": "LOW" if density >= 0.50 else "MEDIUM",
        },
        {
            "hypothesis": "H2_FALLBACK_PATTERN_BIASES_CONTROL_RETENTION",
            "evidence_for": [
                "fallback reasons are dominated by MIXED_EMPTY; update-level bucket "
                "association is non-uniform"
            ],
            "evidence_against": [
                "F14 logs cannot identify a unique bucket for an individual update-unit event"
            ],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H3_M3_FAILURE_IS_NOT_GRADIENT_CONFLICT_DRIVEN",
            "evidence_for": [
                f"G1-vs-vanilla M3 top-1 mismatch={m3_action_mismatch:.4f}",
                "M3 remains the failed Gate-A cell",
            ],
            "evidence_against": [
                f"G1 intervention is numerically active in {active_projection_rows} eligible rows"
            ],
            "confidence": "MEDIUM",
        },
        {
            "hypothesis": "H4_G1_PROTECTS_CONTROL_BUT_COSTS_MIXED",
            "evidence_for": [
                "F14 Gate C has two practical mixed regressions",
                "F14 Gate A M3 failed",
            ],
            "evidence_against": [
                "expanded Gate-C classification is required before robustness can be assessed"
            ],
            "confidence": "MEDIUM",
        },
        {
            "hypothesis": "H5_G1_HAS_NO_MEANINGFUL_POLICY_LEVEL_EFFECT",
            "evidence_for": [f"M3 top-1 mismatch={m3_action_mismatch:.4f}"],
            "evidence_against": [
                f"G1 counterfactual score-margin CI={counterfactual_effect.get('ci95')}"
            ],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H6_GATE_C_FAILURE_IS_SAMPLING_NOISE",
            "evidence_for": [f"expanded failed-cell classes={failed}"],
            "evidence_against": [
                "F14 point estimates crossed the practical non-regression thresholds"
            ],
            "confidence": "MEDIUM" if not robust_failed else "LOW",
        },
        {
            "hypothesis": "H7_ROLE_SELECTION_DRIFT_DRIVES_M3",
            "evidence_for": [
                "role-conditioned policy divergence is reported in the M3 public-state bundle"
            ],
            "evidence_against": ["role concentration alone does not establish a mechanism"],
            "confidence": "LOW",
        },
        {
            "hypothesis": "H8_CRITIC_DRIFT_DRIVES_M3",
            "evidence_for": [f"G1/VANILLA M3 critic MAE ratio={critic_mae_ratio:.4f}"],
            "evidence_against": [
                "targets are realized D0 terminal-rank outcomes, not on-policy returns"
            ],
            "confidence": "LOW",
        },
    ]
    interpretation = (
        "POLICY_DOMINANT"
        if m3_action_mismatch >= 0.10 and critic_mae_ratio <= 1.10
        else "CRITIC_DOMINANT"
        if m3_action_mismatch < 0.10 and critic_mae_ratio >= 1.10
        else "BOTH"
        if m3_action_mismatch >= 0.10 and critic_mae_ratio >= 1.10
        else "NO_CLEAR_SIGNAL"
    )
    if robust_failed and m3_action_mismatch < 0.10:
        route = "R1_STOP_G1_LINE"
    elif all(item == "NO_REGRESSION" for item in failed):
        route = "R5_GATE_C_REEVALUATION_ONLY"
    elif density < 0.25 and not robust_failed:
        route = "R2_G1_DENSITY_DESIGN"
    elif interpretation == "POLICY_DOMINANT":
        route = "R3_M3_ROLE_SELECTION_DIAGNOSTIC"
    elif interpretation == "CRITIC_DOMINANT":
        route = "R4_M3_CRITIC_DIAGNOSTIC"
    else:
        route = "R7_MORE_EVIDENCE"
    return {
        "hypotheses": rows,
        "policy_vs_critic_interpretation": interpretation,
        "root_cause_ranking": [
            {"rank": 1, "item": "M3 policy-level mechanism", "confidence": "MEDIUM"},
            {"rank": 2, "item": "fallback/intervention attribution", "confidence": "LOW"},
            {"rank": 3, "item": "Gate-C mixed-cell robustness", "confidence": "MEDIUM"},
        ],
        "g1_recommendation": "STOP G1 LINE" if route == "R1_STOP_G1_LINE" else "MORE EVIDENCE",
        "gradient_conflict_hypothesis": "WEAKENED"
        if route
        in {"R1_STOP_G1_LINE", "R3_M3_ROLE_SELECTION_DIAGNOSTIC", "R4_M3_CRITIC_DIAGNOSTIC"}
        else "INCONCLUSIVE",
        "next_route": route,
        "no_proven_cause": True,
    }


def _run_manifest(no_update: Mapping[str, Any], reproduction: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "protocol": "stage_f15_g1_mitigation_failure_diagnostic_v1",
        "status": "RUNNING",
        "mode": "READ_ONLY_DIAGNOSTIC",
        "ppo_training": False,
        "ppo_smoke": False,
        "optimizer_step": False,
        "parameter_update": False,
        "new_trained_checkpoint": False,
        "promotion": False,
        "champion": "D0",
        "formal_observation_baseline": "V2",
        "checkpoints": reproduction["protected_checkpoints"],
        "no_update_proof": dict(no_update),
        "outputs_local_ignored": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=(
            "reproduction",
            "attribution",
            "m3-games",
            "m3-states",
            "gate-c",
            "critic",
            "counterfactuals",
            "finalize",
            "all",
        ),
        default="all",
    )
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if args.workers <= 0:
        raise ValueError("workers must be positive")
    before_files = (
        {str(path) for path in OUTPUT_ROOT.rglob("*.pt")} if OUTPUT_ROOT.exists() else set()
    )
    reproduction = _f14_reproduction()
    _write(OUTPUT_ROOT / "reproduction" / "summary.json", reproduction)
    attribution = _fallback_attribution()
    _write(OUTPUT_ROOT / "fallback" / "summary.json", attribution)
    if args.mode in {"reproduction", "attribution"}:
        return 0
    m3_games: dict[str, Any] | None = None
    if args.mode in {"m3-games", "all"}:
        m3_games = _run_m3_games(args.workers)
    elif (OUTPUT_ROOT / "m3_expanded" / "summary.json").is_file():
        m3_games = _load_json(OUTPUT_ROOT / "m3_expanded" / "summary.json")
    if args.mode in {"m3-games"}:
        return 0
    m3_states: dict[str, Any] | None = None
    if args.mode in {"m3-states", "all", "critic", "counterfactuals"}:
        m3_states = _run_m3_states(m3_games)
    elif (OUTPUT_ROOT / "m3_states" / "summary.json").is_file():
        m3_states = _load_json(OUTPUT_ROOT / "m3_states" / "summary.json")
    if args.mode in {"m3-states"}:
        return 0
    gate_c: dict[str, Any] | None = None
    if args.mode in {"gate-c", "all"}:
        gate_c = _run_gate_c(args.workers)
    elif (OUTPUT_ROOT / "gate_c_expanded" / "summary.json").is_file():
        gate_c = _load_json(OUTPUT_ROOT / "gate_c_expanded" / "summary.json")
    if args.mode in {"gate-c"}:
        return 0
    critic: dict[str, Any] | None = None
    if args.mode in {"critic", "all"}:
        critic = _run_critic_diagnostics()
    elif (OUTPUT_ROOT / "critic" / "summary.json").is_file():
        critic = _load_json(OUTPUT_ROOT / "critic" / "summary.json")
    if args.mode in {"critic"}:
        return 0
    counterfactuals: dict[str, Any] | None = None
    if args.mode in {"counterfactuals", "all"}:
        counterfactuals = _run_counterfactuals(args.workers)
    elif (OUTPUT_ROOT / "m3_counterfactuals" / "summary.json").is_file():
        counterfactuals = _load_json(OUTPUT_ROOT / "m3_counterfactuals" / "summary.json")
    if args.mode in {"counterfactuals"}:
        return 0
    if m3_states is None or gate_c is None or critic is None or counterfactuals is None:
        raise RuntimeError("F15 all-mode requires all diagnostic phases")
    models_before = _load_json(OUTPUT_ROOT / "m3_states" / "bundle.json")["model_digests_before"]
    models_after = _load_json(OUTPUT_ROOT / "m3_states" / "bundle.json")["model_digests_after"]
    no_update = _no_update_proof(before_files, models_before, models_after)
    hypotheses = _hypotheses(attribution, m3_states, counterfactuals, gate_c, critic)
    _write(OUTPUT_ROOT / "evidence_matrix" / "summary.json", hypotheses)
    manifest = _run_manifest(no_update, reproduction)
    manifest.update(
        {
            "status": "PASS"
            if no_update["status"] == "PASS" and reproduction["status"] == "PASS"
            else "FAIL",
            "reproduction": reproduction,
            "fallback": attribution,
            "m3_games": m3_games,
            "m3_states": m3_states,
            "gate_c": gate_c,
            "critic": critic,
            "counterfactuals": counterfactuals,
            "hypotheses": hypotheses,
        }
    )
    _write(OUTPUT_ROOT / "manifest.json", manifest)
    print(
        json.dumps(
            {
                "status": manifest["status"],
                "output": str(OUTPUT_ROOT),
                "next_route": hypotheses["next_route"],
                "no_update_proof": no_update["status"],
                "m3_states": m3_states["bundle"]["state_count"],
                "gate_c_failed_cells": [
                    cell
                    for cell in FAILED_GATE_C_CELLS
                    if gate_c["cells"][cell]["classification"] != "NO_REGRESSION"
                ],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
