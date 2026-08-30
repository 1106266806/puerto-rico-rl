"""Analyze Stage F.3 cell outputs and run public-state counterfactuals."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.bots.cross_round_planning import (
    OPPONENT_ACTIVATION_THREAT,
    score_cross_round_role,
)
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.engine import apply_action
from puerto_rico.core.enums import Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.stage_f3 import (
    AGREEMENT_LABELS,
    LEARNER_IDS,
    classify_p03_detector,
    paired_effect,
    policy_for_label,
    state_for_record,
    summarize_action_agreement,
    summarize_challenges,
    summarize_f3_rows,
    terminal_result,
    validate_challenge_records,
)

ROOT = Path(__file__).resolve().parents[1]
METRICS: tuple[str, ...] = ("first_place", "joint_first", "rank", "vp", "score_margin")
P03_BRANCH_SEEDS = 32
DIVERGENCE_BRANCH_SEEDS = 32


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected object JSON: {path}")
    return cast(dict[str, Any], payload)


def _load_cells(output: Path) -> dict[str, dict[str, Any]]:
    cells: dict[str, dict[str, Any]] = {}
    for directory in (output / "ablation_2x2" / "cells", output / "f9_expert_triple" / "cells"):
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            payload = _load_json(path)
            cell = payload.get("cell", {})
            cell_id = str(cell.get("cell_id", path.stem))
            cells[cell_id] = payload
    if not cells:
        raise FileNotFoundError(f"no F3 cell outputs found below {output}")
    return cells


def _load_p04_supplement(output: Path) -> dict[str, Any]:
    path = output / "supplemental_p04.json"
    if not path.is_file():
        return {}
    payload = _load_json(path)
    records = payload.get("records", [])
    if not isinstance(records, list):
        raise ValueError(f"P04 supplement records must be a list: {path}")
    return payload


def _has_tag(record: dict[str, Any], tag: str) -> bool:
    tags = record.get("tags", [])
    return str(record.get("tag")) == tag or (
        isinstance(tags, list) and tag in tags
    )


def _cell(
    cells: dict[str, dict[str, Any]], learner: str, strategic: str, pair: str, version: str
) -> dict[str, Any]:
    return cells[f"{learner}__Strategic_{strategic}_{pair}__{version}"]


def _f9_cell(cells: dict[str, dict[str, Any]], learner: str) -> dict[str, Any]:
    return cells[f"{learner}__EXPERT_TRIPLE__v3"]


def _mean_metric(summary: dict[str, Any], metric: str) -> float:
    agents = cast(dict[str, Any], summary["outcome"]["agents"])
    record = cast(dict[str, Any], agents["E"])
    return float(record[f"{metric}_rate"] if metric in {"first_place", "joint_first"} else record[{
        "rank": "average_rank",
        "vp": "average_vp",
        "score_margin": "average_score_margin",
    }[metric]])


def _independent_delta(left: dict[str, Any], right: dict[str, Any], metric: str) -> dict[str, Any]:
    return {
        "metric": metric,
        "direction": "right_minus_left",
        "left": _mean_metric(left["summary"], metric),
        "right": _mean_metric(right["summary"], metric),
        "delta": _mean_metric(right["summary"], metric) - _mean_metric(left["summary"], metric),
        "paired": False,
        "note": "F9 uses a disjoint seed namespace; this is a descriptive point comparison",
    }


def _interaction_effect(
    old_v2: list[dict[str, Any]],
    old_v3: list[dict[str, Any]],
    new_v2: list[dict[str, Any]],
    new_v3: list[dict[str, Any]],
    metric: str,
) -> dict[str, Any]:
    """Estimate the 2x2 interaction with a seed-clustered bootstrap CI."""

    def values(rows: list[dict[str, Any]]) -> dict[tuple[int, int], float]:
        result: dict[tuple[int, int], float] = {}
        for row in rows:
            key = (int(row["seed"]), int(row["permutation_index"]))
            for player in row.get("players", []):
                if str(player.get("group")) != "E":
                    continue
                if metric == "rank":
                    result[key] = float(player["rank"])
                elif metric == "first_place":
                    result[key] = float(bool(player["first_place"]))
                elif metric == "joint_first":
                    result[key] = float(bool(player["joint_first"]))
                elif metric == "vp":
                    result[key] = float(player["score"])
                elif metric == "score_margin":
                    result[key] = float(player["score_margin"])
                else:
                    raise ValueError(f"unknown interaction metric: {metric}")
                break
        return result

    maps = [values(rows) for rows in (old_v2, old_v3, new_v2, new_v3)]
    keys = sorted(set.intersection(*(set(item) for item in maps)))
    if not keys:
        raise ValueError("interaction effect has no matching seed/permutation keys")
    by_seed: dict[str, list[float]] = defaultdict(list)
    for key in keys:
        old_effect = maps[1][key] - maps[0][key]
        new_effect = maps[3][key] - maps[2][key]
        by_seed[str(key[0])].append(new_effect - old_effect)
    point_values = [value for values_for_seed in by_seed.values() for value in values_for_seed]
    bootstrap = _bootstrap_clustered(by_seed, 500, 166400)
    ordered = sorted(bootstrap)
    return {
        "metric": metric,
        "direction": "(D-C)-(B-A)",
        "value": sum(point_values) / len(point_values),
        "ci95": [
            ordered[int((len(ordered) - 1) * 0.025)],
            ordered[int((len(ordered) - 1) * 0.975)],
        ],
        "paired_observations": len(point_values),
        "seed_clusters": len(by_seed),
        "bootstrap_replicates": 500,
        "bootstrap_seed": 166400,
    }


def _unique_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    preferred: dict[tuple[str, str, int, int, int], dict[str, Any]] = {}
    priority = {
        "P03_MATCHED": 0,
        "DIVERGENCE": 1,
        "P02_NEXT_ROUND_POSITION": 2,
        "P03_AUDIT": 3,
    }
    for record in records:
        key = (
            str(record["learner_id"]),
            str(record["ecology"]),
            int(record["seed"]),
            int(record["permutation_index"]),
            len(record.get("prefix_actions", [])),
        )
        previous = preferred.get(key)
        if previous is None or priority.get(str(record["tag"]), 9) < priority.get(
            str(previous["tag"]), 9
        ):
            preferred[key] = record
    return list(preferred.values())


def _aggregate_full_challenges(cells: dict[str, dict[str, Any]]) -> dict[str, Any]:
    counts_by_learner: dict[str, Counter[str]] = defaultdict(Counter)
    p03_by_learner: dict[str, Counter[str]] = defaultdict(Counter)
    for payload in cells.values():
        cell = payload["cell"]
        if str(cell["ecology"]) == "EXPERT_TRIPLE_v3":
            continue
        learner = str(cell["learner_id"])
        counts_by_learner[learner].update(
            {str(key): int(value) for key, value in payload.get("challenge_counts", {}).items()}
        )
        p03_by_learner[learner].update(
            {str(key): int(value) for key, value in payload.get("p03_counts", {}).items()}
        )
    return {
        "challenge_counts_by_learner": {
            learner: dict(sorted(counter.items()))
            for learner, counter in sorted(counts_by_learner.items())
        },
        "p03_counts_by_learner": {
            learner: dict(sorted(counter.items()))
            for learner, counter in sorted(p03_by_learner.items())
        },
    }


def _threat_diagnostics(records: list[dict[str, Any]]) -> dict[str, Any]:
    selected = [
        record for record in records if _has_tag(record, "P02_NEXT_ROUND_POSITION")
    ]
    threats: list[float] = []
    gaps: list[float] = []
    mismatches = 0
    role_enabling = 0
    processed = 0
    for record in selected:
        try:
            state = state_for_record(record)
            env = PuertoRicoEnv()
            env.state = state
            env.terminated = False
            env.truncated = False
            env._micro = None
            actor = int(record["actor"])
            observation = env.observe(actor)
            legal = [index for index, value in enumerate(env.action_mask(actor)) if value]
            role_actions = {
                action_id: role
                for role in Role
                for action_id in (ActionCodec.encode(ChooseRole(role)),)
                if action_id in legal
            }
            scores = {
                role.value: score_cross_round_role(observation, role)
                for action_id, role in role_actions.items()
            }
            if not scores:
                continue
            selected_role = str(record.get("semantic_action", {}).get("role", ""))
            selected_score = float(scores.get(selected_role, 0.0))
            max_score = max(scores.values())
            gap = max_score - selected_score
            threat = float(record.get("signals", {}).get(OPPONENT_ACTIVATION_THREAT, 0.0))
            threats.append(threat)
            gaps.append(gap)
            if threat > 0.0 and selected_role not in {"craftsman", "trader", "captain"}:
                mismatches += 1
            if selected_score > 0.0:
                role_enabling += 1
            processed += 1
        except (KeyError, TypeError, ValueError, RuntimeError):
            continue
    return {
        "records": processed,
        "average_opponent_activation_threat": sum(threats) / len(threats) if threats else 0.0,
        "average_role_beneficiary_gap": sum(gaps) / len(gaps) if gaps else 0.0,
        "threat_target_mismatch_count": mismatches,
        "threat_target_mismatch_rate": mismatches / processed if processed else None,
        "role_enabling_count": role_enabling,
        "role_enabling_rate": role_enabling / processed if processed else None,
        "definitions": {
            "beneficiary_gap": "max legal cross-round role score minus selected role score",
            "target_mismatch": (
                "positive public activation threat while selected role is not "
                "Craftsman/Trader/Captain"
            ),
            "role_enabling": "selected legal role has positive cross-round score",
        },
    }


def _p03_sample_conversion(records: list[dict[str, Any]]) -> dict[str, Any]:
    matched = [record for record in records if _has_tag(record, "P03_MATCHED")]
    role_records = [
        record for record in records if _has_tag(record, "P02_NEXT_ROUND_POSITION")
    ]
    by_game: dict[tuple[str, str, int, int], list[dict[str, Any]]] = defaultdict(list)
    for record in role_records:
        by_game[
            (
                str(record["learner_id"]),
                str(record["ecology"]),
                int(record["seed"]),
                int(record["permutation_index"]),
            )
        ].append(record)
    converted = 0
    overlap = 0
    for record in matched:
        key = (
            str(record["learner_id"]),
            str(record["ecology"]),
            int(record["seed"]),
            int(record["permutation_index"]),
        )
        future = [item for item in by_game[key] if int(item["round"]) == int(record["round"]) + 1]
        if not future:
            continue
        overlap += 1
        if any(
            str(item.get("semantic_action", {}).get("role")) in {"craftsman", "trader", "captain"}
            for item in future
        ):
            converted += 1
    return {
        "matched_records": len(matched),
        "same_game_next_round_overlap": overlap,
        "converted_overlap": converted,
        "conversion_rate_on_overlap": converted / overlap if overlap else None,
        "definition": "sampled next-round role record, not a full-trace conversion denominator",
    }


def _p03_full_summary(counts: dict[str, int]) -> dict[str, Any]:
    detected = sum(counts.values())
    true_count = int(counts.get("TRUE", 0))
    false_count = int(counts.get("FALSE", 0))
    denominator = true_count + false_count
    return {
        "detected": detected,
        "categories": dict(sorted(counts.items())),
        "rule_proxy_precision": true_count / denominator if denominator else None,
        "rule_proxy_false_positive_rate": false_count / denominator if denominator else None,
        "ambiguous_rate": int(counts.get("AMBIGUOUS", 0)) / detected if detected else None,
        "definition": (
            "full decision-trace detector audit; FALSE includes non-role broad-detector hits, "
            "so this is a public-rule proxy rather than human ground truth"
        ),
    }


def _bootstrap_clustered(
    values_by_cluster: dict[str, list[float]], replicates: int, seed: int
) -> list[float]:
    if not values_by_cluster:
        return []
    clusters = tuple(sorted(values_by_cluster))
    rng = random.Random(seed)
    output: list[float] = []
    for _ in range(replicates):
        values: list[float] = []
        for _ in clusters:
            values.extend(values_by_cluster[rng.choice(clusters)])
        output.append(sum(values) / len(values))
    return output


def _counterfactual_task(spec: dict[str, Any]) -> dict[str, Any]:
    record = cast(dict[str, Any], spec["record"])
    payload = {
        "id": str(record["learner_id"]),
        "checkpoint": str(spec["checkpoint"]),
        "config": str(spec["config"]),
    }
    models = load_model_policies([payload])
    branches = cast(dict[str, int], spec["branches"])
    continuation_seeds = [int(value) for value in spec["continuation_seeds"]]
    output: list[dict[str, Any]] = []
    actor = int(record["actor"])
    labels = tuple(str(value) for value in record["labels"])
    for branch, action_id in branches.items():
        for continuation_seed in continuation_seeds:
            state = state_for_record(record)
            state.rng = random.Random(continuation_seed)
            env = PuertoRicoEnv()
            env.state = state
            env.terminated = False
            env.truncated = False
            env._micro = None
            legal = env.action_mask(actor)
            if action_id not in range(len(legal)) or not legal[action_id]:
                raise ValueError(f"branch action {action_id} is illegal for {record['record_id']}")
            transition = apply_action(state, ActionCodec().decode(action_id, state))
            env.terminated = transition.terminal
            policies = {
                seat: policy_for_label(
                    label,
                    seed=continuation_seed,
                    permutation_index=int(record["permutation_index"]),
                    seat=seat,
                    learner_id=str(record["learner_id"]),
                    model_policies=models,
                )
                for seat, label in enumerate(labels)
            }
            while not env.done:
                current_actor = env.agent_selection
                if env.state is None or env.state.pending_decision is None:
                    raise RuntimeError("counterfactual continuation has no decision")
                decision = env.state.pending_decision
                observation = env.observe(current_actor)
                next_action = policies[current_actor].act(
                    observation, decision, env.action_mask(current_actor)
                )
                env.step(next_action)
            result = terminal_result(env, actor)
            output.append(
                {
                    "state_id": str(record["record_id"]),
                    "learner_id": str(record["learner_id"]),
                    "branch": branch,
                    "action_id": int(action_id),
                    "continuation_seed": continuation_seed,
                    **result,
                }
            )
    return {"state_id": str(record["record_id"]), "results": output}


def _run_counterfactuals(
    records: list[dict[str, Any]],
    *,
    checkpoints: dict[str, dict[str, str]],
    branch_seeds_start: int,
    seeds_per_branch: int,
    workers: int,
) -> dict[str, Any]:
    specs: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        branch_map = cast(dict[str, int], record.get("counterfactual_branches", {}))
        if len(branch_map) < 2:
            continue
        learner = str(record["learner_id"])
        specs.append(
            {
                "record": record,
                "checkpoint": checkpoints[learner]["path"],
                "config": str(ROOT / "configs" / "ppo_stage_c.json"),
                "branches": branch_map,
                "continuation_seeds": list(
                    range(
                        branch_seeds_start + index * 1000,
                        branch_seeds_start + index * 1000 + seeds_per_branch,
                    )
                ),
            }
        )
    if not specs:
        return {"states": 0, "results": [], "status": "INSUFFICIENT_EVIDENCE"}
    outputs: list[dict[str, Any]] = []
    worker_count = min(max(1, workers), len(specs))
    if worker_count == 1:
        outputs = [_counterfactual_task(spec) for spec in specs]
    else:
        with ProcessPoolExecutor(max_workers=worker_count) as executor:
            futures = [executor.submit(_counterfactual_task, spec) for spec in specs]
            for future in as_completed(futures):
                outputs.append(future.result())
    rows = [row for payload in outputs for row in payload["results"]]
    branch_names = tuple(sorted({str(row["branch"]) for row in rows}))
    by_state: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        by_state[str(row["state_id"])][str(row["branch"])].append(float(row["score_margin"]))
    effect: dict[str, Any] = {"states": len(by_state), "branches": list(branch_names)}
    if len(branch_names) >= 2:
        left, right = branch_names[:2]
        values_by_state: dict[str, list[float]] = {}
        for state_id, values in by_state.items():
            if left in values and right in values:
                values_by_state[state_id] = [
                    right_value - left_value
                    for right_value, left_value in zip(values[right], values[left], strict=True)
                ]
        point_values = [value for values in values_by_state.values() for value in values]
        bootstrap = _bootstrap_clustered(values_by_state, 500, 165000 + branch_seeds_start)
        effect.update(
            {
                "left": left,
                "right": right,
                "score_margin_effect_right_minus_left": sum(point_values) / len(point_values)
                if point_values
                else None,
                "score_margin_ci95": [
                    sorted(bootstrap)[int(len(bootstrap) * 0.025)],
                    sorted(bootstrap)[min(len(bootstrap) - 1, int(len(bootstrap) * 0.975))],
                ]
                if bootstrap
                else None,
                "paired_observations": len(point_values),
                "seed_clusters": len(values_by_state),
                "bootstrap_replicates": 500,
            }
        )
    return {
        "states": len(specs),
        "seeds_per_branch": seeds_per_branch,
        "games": len(rows),
        "results": rows,
        "summary": effect,
        "status": "PASS" if len(specs) >= 20 and seeds_per_branch >= 32 else "WEAK",
    }


def _counterfactual_branches(
    records: list[dict[str, Any]],
    *,
    mode: str,
    limit: int,
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for record in records:
        if mode == "p03":
            branches = record.get("preferred_actions", {})
            left = branches.get("immediate")
            right = branches.get("reserve")
            if left is None or right is None or int(left) == int(right):
                continue
            if float(record.get("p03", {}).get("immediate_conversion_value", 0.0)) <= 0.0:
                continue
            if float(record.get("p03", {}).get("reserve_signal", 0.0)) <= 0.0:
                continue
            record = dict(record)
            record["counterfactual_branches"] = {
                "immediate_conversion": int(left),
                "governor_reserve": int(right),
            }
        else:
            actions = record.get("action_agreement", {})
            left = actions.get("D0")
            right = actions.get("StageF2_best")
            if left is None or right is None or int(left) == int(right):
                continue
            record = dict(record)
            record["counterfactual_branches"] = {
                "D0_action": int(left),
                "StageF2_action": int(right),
            }
        candidates.append(record)
        if len(candidates) >= limit:
            break
    return candidates


def _checkpoint_metadata() -> dict[str, dict[str, str]]:
    return {
        "D0": {
            "path": str(
                ROOT
                / "runs"
                / "ppo_baseline"
                / "stage_d_curriculum"
                / "phase3"
                / "resume_after_pause_1150000_to_1300000"
                / "checkpoints"
                / "step_001300000.pt"
            )
        },
        "StageF_best": {
            "path": str(
                ROOT
                / "runs"
                / "ppo_baseline"
                / "stage_f_retention_multiecology"
                / "checkpoints"
                / "StageF_best.pt"
            )
        },
        "StageF2_best": {
            "path": str(
                ROOT
                / "runs"
                / "ppo_baseline"
                / "stage_f2_sample_weighted_cross_round"
                / "checkpoints"
                / "StageF2_best.pt"
            )
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("runs/strategy_diagnostics/stage_f3"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--skip-counterfactuals", action="store_true")
    args = parser.parse_args()
    if args.workers <= 0:
        raise ValueError("workers must be positive")
    output = (ROOT / args.input).resolve() if not args.input.is_absolute() else args.input.resolve()
    cells = _load_cells(output)
    p04_supplement = _load_p04_supplement(output)
    full_challenges = _aggregate_full_challenges(cells)
    rows_by_cell = {
        cell_id: cast(list[dict[str, Any]], payload["rows"])
        for cell_id, payload in cells.items()
    }
    all_rows = [row for rows in rows_by_cell.values() for row in rows]
    all_records = [
        record
        for payload in cells.values()
        for record in cast(list[dict[str, Any]], payload.get("challenge_records", []))
    ]
    supplemental_records = cast(list[dict[str, Any]], p04_supplement.get("records", []))
    all_records.extend(supplemental_records)
    for field in ("challenge_counts_by_learner", "p03_counts_by_learner"):
        aggregate = cast(dict[str, dict[str, int]], full_challenges[field])
        for learner, counts in cast(
            dict[str, dict[str, int]], p04_supplement.get(field, {})
        ).items():
            target = aggregate.setdefault(str(learner), {})
            for key, value in counts.items():
                target[str(key)] = target.get(str(key), 0) + int(value)
    diagnostic_records = _unique_records(all_records)
    p03_records = [record for record in all_records if _has_tag(record, "P03_AUDIT")]
    p03_matched = [record for record in all_records if _has_tag(record, "P03_MATCHED")]
    p03_dedup = _unique_records(p03_matched)
    cell_summaries = {
        cell_id: payload["summary"] for cell_id, payload in sorted(cells.items())
    }
    learner_summaries: dict[str, Any] = {}
    for learner in LEARNER_IDS:
        learner_rows = [row for row in all_rows if str(row.get("learner_id")) == learner]
        learner_summaries[learner] = summarize_f3_rows(learner_rows, bootstrap_replicates=500)
    effects: dict[str, Any] = {
        "expert_version_new_minus_old": {},
        "strategic_new_minus_old": {},
        "interaction": {},
    }
    for learner in LEARNER_IDS:
        for pair in ("SLD_QB", "QB_HHE", "SLD_HHE"):
            for metric in METRICS:
                old_v2 = rows_by_cell[f"{learner}__Strategic_OLD_{pair}__v2"]
                old_v3 = rows_by_cell[f"{learner}__Strategic_OLD_{pair}__v3"]
                new_v2 = rows_by_cell[f"{learner}__Strategic_NEW_{pair}__v2"]
                new_v3 = rows_by_cell[f"{learner}__Strategic_NEW_{pair}__v3"]
                key = f"{learner}:{pair}:{metric}"
                effects["expert_version_new_minus_old"][key] = paired_effect(
                    old_v2, old_v3, metric=metric, bootstrap_seed=166000
                )
                effects["strategic_new_minus_old"][key] = paired_effect(
                    old_v2, new_v2, metric=metric, bootstrap_seed=166100
                )
                expert_old = paired_effect(old_v2, old_v3, metric=metric, bootstrap_seed=166200)
                expert_new = paired_effect(new_v2, new_v3, metric=metric, bootstrap_seed=166300)
                interaction = _interaction_effect(old_v2, old_v3, new_v2, new_v3, metric)
                effects["interaction"][key] = {
                    "metric": metric,
                    "definition": "(D-C)-(B-A); A=old/v2, B=old/v3, C=new/v2, D=new/v3",
                    "value": interaction["value"],
                    "ci95": interaction["ci95"],
                    "paired_observations": interaction["paired_observations"],
                    "seed_clusters": interaction["seed_clusters"],
                    "bootstrap_replicates": interaction["bootstrap_replicates"],
                    "bootstrap_seed": interaction["bootstrap_seed"],
                    "expert_old_effect_B_minus_A": expert_old,
                    "expert_new_effect_D_minus_C": expert_new,
                }
    f9_vs_pair: dict[str, Any] = {}
    for learner in LEARNER_IDS:
        f9 = _f9_cell(cells, learner)
        for pair in ("SLD_QB", "QB_HHE", "SLD_HHE"):
            v3 = _cell(cells, learner, "NEW", pair, "v3")
            f9_vs_pair[f"{learner}:F9_vs_{pair}_v3"] = {
                metric: _independent_delta(v3, f9, metric) for metric in METRICS
            }
    challenge_summary = summarize_challenges(all_records)
    challenge_summary["full_untruncated_counts"] = full_challenges
    challenge_summary["p03_sample_by_learner"] = {
        learner: classify_p03_detector(
            [record for record in p03_records if str(record["learner_id"]) == learner]
        )
        for learner in LEARNER_IDS
    }
    challenge_summary["p03_full_by_learner"] = {
        learner: _p03_full_summary(
            full_challenges["p03_counts_by_learner"].get(learner, {})
        )
        for learner in LEARNER_IDS
    }
    challenge_summary["p03_sample_conversion"] = _p03_sample_conversion(all_records)
    challenge_summary["required_coverage_checks"] = {
        "p03_old_detector_d0_at_least_100": sum(
            full_challenges["p03_counts_by_learner"].get("D0", {}).values()
        )
        >= 100,
        "p03_old_detector_stagef2_at_least_100": sum(
            full_challenges["p03_counts_by_learner"].get("StageF2_best", {}).values()
        )
        >= 100,
        "p02_position_sample_counts": challenge_summary.get("p02_next_round_position", {}),
        "p04_sample_count": challenge_summary.get("by_tag", {}).get("P04_MARKET_RESET", 0),
        "p05_sample_count": challenge_summary.get("by_tag", {}).get("P05_HANDOFF", 0),
        "p06_sample_count": challenge_summary.get("by_tag", {}).get("P06_PRODUCTION_WINDOW", 0),
        "p07_sample_count": challenge_summary.get("by_tag", {}).get("P07_SUPPLY_PRESSURE", 0),
    }
    validation = validate_challenge_records(diagnostic_records)
    forbidden = {
        "records_with_forbidden_top_level_fields": sum(
            bool({"secret_vp", "vp_chips", "plantation_deck", "rng"}.intersection(record))
            for record in diagnostic_records
        ),
        "observations_materialized": False,
    }
    agreement = summarize_action_agreement(diagnostic_records, AGREEMENT_LABELS)
    divergence_available = sum(
        1
        for record in diagnostic_records
        if record.get("action_agreement", {}).get("D0")
        != record.get("action_agreement", {}).get("StageF2_best")
    )
    threat = _threat_diagnostics(
        [
            record
            for record in all_records
            if _has_tag(record, "P02_NEXT_ROUND_POSITION")
        ]
    )
    divergence_records = _counterfactual_branches(
        [record for record in diagnostic_records if record.get("action_agreement")],
        mode="divergence",
        limit=20,
    )
    for record in divergence_records:
        record["counterfactual_branches"] = record["counterfactual_branches"]
    p03_counterfactual_records = _counterfactual_branches(p03_dedup, mode="p03", limit=30)
    counterfactuals: dict[str, Any] = {
        "p03_governor_reserve": {"states_selected": len(p03_counterfactual_records)},
        "fixed_prefix_divergence": {"states_selected": len(divergence_records)},
    }
    if not args.skip_counterfactuals:
        checkpoints = _checkpoint_metadata()
        counterfactuals["p03_governor_reserve"] = _run_counterfactuals(
            p03_counterfactual_records,
            checkpoints=checkpoints,
            branch_seeds_start=103_000_000,
            seeds_per_branch=P03_BRANCH_SEEDS,
            workers=args.workers,
        )
        counterfactuals["fixed_prefix_divergence"] = _run_counterfactuals(
            divergence_records,
            checkpoints=checkpoints,
            branch_seeds_start=103_100_000,
            seeds_per_branch=DIVERGENCE_BRANCH_SEEDS,
            workers=args.workers,
        )
    endgame: dict[str, Any] = {}
    for learner in LEARNER_IDS:
        rows = [row for row in all_rows if str(row.get("learner_id")) == learner]
        last_rounds = [
            item
            for row in rows
            for item in cast(list[dict[str, Any]], row.get("last_three_rounds", []))
        ]
        endgame[learner] = {
            "games": len(rows),
            "average_rounds": (
                sum(float(row["rounds"]) for row in rows) / len(rows) if rows else 0.0
            ),
            "last_three_round_event_average": {
                field: sum(float(item.get(field, 0.0)) for item in last_rounds) / len(last_rounds)
                if last_rounds
                else 0.0
                for field in (
                    "role_choices",
                    "produced",
                    "sold",
                    "shipped",
                    "shipping_vp",
                    "trading_income",
                )
            },
            "end_conditions": dict(
                Counter(condition for row in rows for condition in row.get("end_conditions", []))
            ),
        }
    manifest = _load_json(output / "manifest.json") if (output / "manifest.json").is_file() else {}
    result = {
        "protocol": "stage_f3_analysis_v1",
        "source_manifest": manifest,
        "cells": cell_summaries,
        "learner_summaries": learner_summaries,
        "two_by_two_effects": effects,
        "f9_vs_f10_f12": f9_vs_pair,
        "challenge_summary": challenge_summary,
        "challenge_validation": validation,
        "public_information_audit": forbidden,
        "action_agreement": agreement,
        "fixed_prefix_divergence_available": divergence_available,
        "public_threat_diagnostics": threat,
        "endgame_timing": endgame,
        "counterfactuals": counterfactuals,
        "sample_sizes": {
            "all_rows": len(all_rows),
            "all_challenge_records": len(all_records),
            "supplemental_p04_records": len(supplemental_records),
            "unique_challenge_states": len(diagnostic_records),
            "p03_audit_records": len(p03_records),
            "p03_matched_records": len(p03_matched),
        },
        "p04_supplement": {
            "included": bool(p04_supplement),
            "seed_namespace": p04_supplement.get("seed_namespace", {}),
            "games": int(p04_supplement.get("games", 0)),
            "records": len(supplemental_records),
            "status": p04_supplement.get("status"),
        },
        "interpretation_guard": (
            "P03 categories, threat mismatch, beneficiary gap, and role-enabling are "
            "public-rule proxies; "
            "they are not human-labelled ground truth or a formal P08 test."
        ),
    }
    _write(output / "analysis.json", result)
    print(
        json.dumps(
            {
                "status": "PASS" if validation["status"] == "PASS" else "FAIL",
                "output": str(output / "analysis.json"),
                "cells": len(cells),
                "rows": len(all_rows),
                "records": len(all_records),
                "validation": validation["status"],
            },
            sort_keys=True,
        )
    )
    return 0 if validation["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
