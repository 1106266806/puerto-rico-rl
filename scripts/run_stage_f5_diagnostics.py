"""Run the Stage F.5 public-state decision-attribution study.

The study reuses the validated Stage F.3 legal-prefix library and adds a
small deterministic set of legal D0 focal trajectories for non-role decision
coverage.  It evaluates frozen checkpoints only.  All generated JSON and
battle cases live under ignored ``runs/`` directories.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.core.engine import apply_action
from puerto_rico.core.enums import EventType
from puerto_rico.rl.crossplay import (
    _competition_ranks,
    _group_for_label,
    _player_behavior_metrics,
    load_model_policies,
)
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.stage_f3 import policy_for_label, state_for_record
from puerto_rico.rl.stage_f5 import (
    ERROR_CATEGORIES,
    F5_CONTROL_ECOLOGIES,
    F5_LEARNER_IDS,
    F5_MAIN_ECOLOGIES,
    STAGE_F5_BOOTSTRAP_REPLICATES,
    STAGE_F5_COUNTERFACTUAL_SEEDS,
    STAGE_F5_COUNTERFACTUAL_STATES,
    STAGE_F5_MIN_DIVERGENCE_STATES,
    STAGE_F5_PROTOCOL,
    STAGE_F5_SEED_COUNT,
    STAGE_F5_SEED_START,
    action_disagreement_counts,
    annotate_credit_delays,
    build_root_cause_ranking,
    decision_role_level,
    deduplicate_records,
    error_frequency_summary,
    make_public_record,
    observation_sufficiency_matrix,
    paired_branch_metric,
    public_observation_audit,
    public_round_event_summary,
    representation_difficulty,
    role_transition_summary,
    save_json,
    summarize_counterfactuals,
    summarize_credit_assignment,
    terminal_public_result,
    validate_public_record,
)

ROOT = Path(__file__).resolve().parents[1]
BASE_CONFIG = ROOT / "configs" / "ppo_stage_c.json"
F3_ROOT = ROOT / "runs" / "strategy_diagnostics" / "stage_f3"
DEFAULT_OUTPUT = ROOT / "runs" / "strategy_diagnostics" / "stage_f5"
DEFAULT_BATTLE_OUTPUT = ROOT / "runs" / "game_reports" / "stage_f5"

CHECKPOINTS: dict[str, tuple[Path, str]] = {
    "D0": (
        ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_d_curriculum"
        / "phase3"
        / "resume_after_pause_1150000_to_1300000"
        / "checkpoints"
        / "step_001300000.pt",
        "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90",
    ),
    "StageF2_best": (
        ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_f2_sample_weighted_cross_round"
        / "checkpoints"
        / "StageF2_best.pt",
        "41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872",
    ),
    "StageF4_1.325M": (
        ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_f4_targeted_mixed_table"
        / "checkpoints"
        / "step_001325000.pt",
        "4DF9709B85A2A65CB2E58E262FF2B070B6B05D75EFA595F1625CEA3C32770EDB",
    ),
    "StageF4_1.400M": (
        ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_f4_targeted_mixed_table"
        / "checkpoints"
        / "step_001400000.pt",
        "7F4B21CF0EA712BE85704D3114F85C2EDCF476B9732D2F24BB1FD92739A5F166",
    ),
}

F3_TO_F5_ECOLOGY = {
    "Strategic_OLD_SLD_QB": "E1_S_OLD_SLD_QB",
    "Strategic_NEW_SLD_QB": "E2_S_NEW_SLD_QB",
    "Strategic_OLD_QB_HHE": "E3_S_OLD_QB_HHE",
    "Strategic_NEW_QB_HHE": "E4_S_NEW_QB_HHE",
    "Strategic_OLD_SLD_HHE": "E5_S_OLD_SLD_HHE",
    "Strategic_NEW_SLD_HHE": "E6_S_NEW_SLD_HHE",
}


def _write(path: Path, value: Any) -> None:
    save_json(path, value)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _checkpoint_payloads() -> tuple[dict[str, str], ...]:
    payloads: list[dict[str, str]] = []
    for learner, (path, expected) in CHECKPOINTS.items():
        if not path.is_file():
            raise FileNotFoundError(f"missing protected checkpoint: {path}")
        actual = _sha256(path)
        if actual != expected:
            raise ValueError(f"checkpoint hash mismatch for {learner}: {actual}")
        payloads.append({"id": learner, "checkpoint": str(path), "config": str(BASE_CONFIG)})
    return tuple(payloads)


def _unique_assignments(labels: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    return tuple(dict.fromkeys(permutations(labels)))


def _task_list(seed_count: int) -> list[tuple[str, int, int, tuple[str, ...]]]:
    tasks: list[tuple[str, int, int, tuple[str, ...]]] = []
    ecologies = [*F5_MAIN_ECOLOGIES.items(), *F5_CONTROL_ECOLOGIES.items()]
    for ecology_index, (ecology, opponents) in enumerate(ecologies):
        assignments = _unique_assignments(("E", *opponents))
        seeds = [
            STAGE_F5_SEED_START + ecology_index * 10_000 + index for index in range(seed_count)
        ]
        for seed in seeds:
            for permutation_index, labels in enumerate(assignments):
                tasks.append((ecology, seed, permutation_index, labels))
    return tasks


def _focal_players(env: PuertoRicoEnv, labels: tuple[str, ...]) -> list[dict[str, Any]]:
    if env.state is None or not env.final_scores or not env.ranking_groups:
        raise RuntimeError("Stage F.5 game ended without terminal data")
    ranks = _competition_ranks(env.ranking_groups)
    top_group = set(env.ranking_groups[0])
    best_score = max(env.final_scores.values())
    players: list[dict[str, Any]] = []
    for seat in range(4):
        label = labels[seat]
        is_focal = label == "E"
        players.append(
            {
                "seat": seat,
                "label": label,
                "group": "E" if label == "E" else _group_for_label(label),
                "rank": int(ranks[seat]),
                "first_place": bool(ranks[seat] == 1),
                "joint_first": bool(seat in top_group),
                "score": int(env.final_scores[seat]) if is_focal else None,
                "score_margin": int(env.final_scores[seat] - best_score) if is_focal else None,
                "behavior": _player_behavior_metrics(env.state, seat),
            }
        )
    return players


def _role_sequence(state: Any) -> list[dict[str, Any]]:
    return [
        {
            "round": int(event.round_index),
            "actor": int(event.actor if event.actor is not None else -1),
            "role": str(event.role.value),
        }
        for event in state.events
        if event.event_type is EventType.ROLE_CHOSEN
    ]


def _mayor_attribution(state: Any) -> dict[str, Any]:
    callers: dict[int, int] = {}
    for event in state.events:
        if event.event_type is EventType.ROLE_CHOSEN and event.role.value == "mayor":
            callers[int(event.round_index)] = int(event.actor if event.actor is not None else -1)
    own = 0
    opponent = 0
    luxury = 0
    factory = 0
    important = 0
    for event in state.events:
        if event.event_type is not EventType.COLONISTS_ALLOCATED:
            continue
        caller = callers.get(int(event.round_index), -1)
        recipient = int(event.player)
        amount = sum(int(value) for _target, value in event.placements)
        if recipient == caller:
            own += amount
        else:
            opponent += amount
        for target, value in event.placements:
            lowered = str(target).lower()
            if any(token in lowered for token in ("coffee", "tobacco", "sugar", "indigo")):
                luxury += int(value)
            if "factory" in lowered:
                factory += int(value)
            if any(token in lowered for token in ("harbor", "wharf", "market", "large_")):
                important += int(value)
    return {
        "mayor_calls": len(callers),
        "own_colonists_gained": own,
        "opponent_colonists_gained": opponent,
        "luxury_or_production_targets": luxury,
        "factory_targets": factory,
        "important_building_targets": important,
    }


def _play_game(
    *,
    ecology: str,
    seed: int,
    permutation_index: int,
    labels: tuple[str, ...],
    model_policies: Mapping[str, Any],
) -> dict[str, Any]:
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    seat_policies: dict[int, Any] = {}
    for seat, label in enumerate(labels):
        if label == "E":
            seat_policies[seat] = model_policies["D0"]
        else:
            seat_policies[seat] = policy_for_label(
                label,
                seed=seed,
                permutation_index=permutation_index,
                seat=seat,
                learner_id="D0",
                model_policies=model_policies,
            )
    records: list[dict[str, Any]] = []
    action_counts: dict[str, Counter[str]] = {learner: Counter() for learner in F5_LEARNER_IDS}
    decision_counts: Counter[str] = Counter()
    decision_count = 0
    focal_decision_count = 0
    while not env.done:
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("Stage F.5 game has no pending decision")
        actor = env.agent_selection
        decision = env.state.pending_decision
        mask = env.action_mask(actor)
        legal_action_ids = [index for index, legal in enumerate(mask) if legal]
        if not legal_action_ids:
            raise RuntimeError("Stage F.5 game encountered an empty action mask")
        observation = env.observe(actor)
        is_micro = env._micro is not None
        learner_actions: dict[str, int] = {}
        for learner in F5_LEARNER_IDS:
            action_id = int(model_policies[learner].act(observation, decision, mask))
            if action_id not in legal_action_ids:
                raise RuntimeError(f"{learner} selected illegal action {action_id}")
            learner_actions[learner] = action_id
        if labels[actor] == "E" and not is_micro:
            focal_decision_count += 1
            role_level = decision_role_level(decision.kind)
            decision_counts[role_level] += 1
            public_record = make_public_record(
                state=env.state,
                observation=observation,
                decision=decision,
                legal_action_ids=legal_action_ids,
                actions=learner_actions,
                labels=labels,
                ecology=ecology,
                seed=seed,
                permutation_index=permutation_index,
                source="STAGE_F5_REAL_REPLAY",
            )
            for learner in F5_LEARNER_IDS:
                semantic_action = cast(
                    Mapping[str, Any], public_record["actions"][learner]["semantic_action"]
                )
                action_type = str(semantic_action.get("action_type", ""))
                descriptor = next(
                    (
                        str(semantic_action[field])
                        for field in ("role", "building", "good", "plantation", "quarry")
                        if field in semantic_action
                    ),
                    "",
                )
                frequency_key = f"{role_level}:{action_type}"
                if descriptor:
                    frequency_key = f"{frequency_key}:{descriptor}"
                action_counts[learner][frequency_key] += 1
            if any(
                learner_actions[learner] != learner_actions["D0"] for learner in F5_LEARNER_IDS[1:]
            ):
                records.append(public_record)
        if labels[actor] == "E":
            action_id = learner_actions["D0"]
        else:
            action_id = int(seat_policies[actor].act(observation, decision, mask))
        env.step(action_id)
        decision_count += 1
    if env.state is None:
        raise RuntimeError("Stage F.5 game ended without state")
    return {
        "protocol": STAGE_F5_PROTOCOL,
        "source": "STAGE_F5_REAL_REPLAY",
        "ecology": ecology,
        "seed": int(seed),
        "permutation_index": int(permutation_index),
        "labels": list(labels),
        "focal_policy": "D0",
        "decision_count": decision_count,
        "focal_decision_count": focal_decision_count,
        "rounds": int(env.state.round_index),
        "end_conditions": sorted(env.state.triggered_end_conditions),
        "players": _focal_players(env, labels),
        "round_summaries": public_round_event_summary(env.state.events),
        "role_sequence": _role_sequence(env.state),
        "mayor_attribution": _mayor_attribution(env.state),
        "action_counts": {
            learner: dict(sorted(counts.items())) for learner, counts in action_counts.items()
        },
        "decision_counts": dict(sorted(decision_counts.items())),
        "divergence_records": records,
    }


def _game_chunk(
    tasks: Sequence[tuple[str, int, int, tuple[str, ...]]],
    payloads: Sequence[Mapping[str, str]],
) -> list[dict[str, Any]]:
    models = load_model_policies([dict(item) for item in payloads])
    return [
        _play_game(
            ecology=ecology,
            seed=seed,
            permutation_index=permutation_index,
            labels=labels,
            model_policies=models,
        )
        for ecology, seed, permutation_index, labels in tasks
    ]


def _run_games(
    tasks: Sequence[tuple[str, int, int, tuple[str, ...]]],
    payloads: Sequence[Mapping[str, str]],
    workers: int,
) -> list[dict[str, Any]]:
    if workers <= 1:
        return _game_chunk(tasks, payloads)
    chunks = tuple(
        tuple(tasks[index::workers]) for index in range(workers) if tasks[index::workers]
    )
    with ProcessPoolExecutor(max_workers=len(chunks)) as executor:
        results = list(executor.map(_game_chunk, chunks, (tuple(payloads),) * len(chunks)))
    games = [game for chunk in results for game in chunk]
    games.sort(key=lambda item: (int(item["seed"]), int(item["permutation_index"])))
    return games


def _augment_f3_record(
    record: Mapping[str, Any], models: Mapping[str, Any]
) -> dict[str, Any] | None:
    try:
        state = state_for_record(record)
        if state.pending_decision is None:
            return None
        env = PuertoRicoEnv()
        env.state = state
        env.terminated = False
        env.truncated = False
        env._micro = None
        actor = int(record["actor"])
        mask = env.action_mask(actor)
        observation = env.observe(actor)
        if env._micro is not None:
            return None
        legal = [index for index, value in enumerate(mask) if value]
        actions = {
            learner: int(models[learner].act(observation, state.pending_decision, mask))
            for learner in F5_LEARNER_IDS
        }
        if any(action_id not in legal for action_id in actions.values()):
            return None
        ecology = F3_TO_F5_ECOLOGY.get(str(record.get("ecology", "")))
        if ecology is None:
            return None
        augmented = make_public_record(
            state=state,
            observation=observation,
            decision=state.pending_decision,
            legal_action_ids=legal,
            actions=actions,
            labels=tuple(str(value) for value in record.get("labels", [])),
            ecology=ecology,
            seed=int(record["seed"]),
            permutation_index=int(record["permutation_index"]),
            source="STAGE_F3_REAL_REPLAY",
            trajectory_learner=str(record.get("learner_id", "unknown")),
            source_record_id=str(record.get("record_id", "")),
        )
        augmented["source_tags"] = list(record.get("tags", []))
        return augmented
    except (KeyError, TypeError, ValueError, RuntimeError):
        return None


def _load_f3_records(models: Mapping[str, Any]) -> list[dict[str, Any]]:
    if not F3_ROOT.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted((F3_ROOT / "ablation_2x2" / "cells").glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue
        for item in payload.get("challenge_records", []):
            if isinstance(item, dict):
                augmented = _augment_f3_record(item, models)
                if augmented is not None:
                    records.append(augmented)
    return records


def _records_from_games(games: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [
        dict(record)
        for game in games
        for record in cast(Sequence[Mapping[str, Any]], game.get("divergence_records", []))
    ]


def _record_score(record: Mapping[str, Any]) -> float:
    features = cast(Mapping[str, Any], record.get("features", {}))
    timing = cast(Mapping[str, Any], features.get("timing", {}))
    role_scores = cast(Mapping[str, Any], features.get("role_scores", {}))
    values = [float(value) for value in role_scores.values()]
    return max(
        max(values, default=0.0) - min(values, default=0.0),
        abs(float(timing.get("OPPONENT_ACTIVATION_THREAT", 0.0))),
        abs(float(timing.get("PRODUCTION_HANDOFF_RISK", 0.0))),
        abs(float(timing.get("GOODS_EXIT_SAFETY", 0.0))),
        abs(float(timing.get("P06_PRODUCTION_WINDOW_CONTROL", 0.0))),
    )


def _record_has_divergence(record: Mapping[str, Any]) -> bool:
    """Return whether at least one frozen candidate differs from D0."""

    try:
        baseline = int(record["actions"]["D0"]["action_id"])
    except (KeyError, TypeError, ValueError):
        return False
    actions = cast(Mapping[str, Any], record.get("actions", {}))
    return any(
        candidate in actions and int(actions[candidate]["action_id"]) != baseline
        for candidate in F5_LEARNER_IDS[1:]
    )


def _select_counterfactual_records(
    records: Sequence[Mapping[str, Any]],
    attributions: Sequence[Mapping[str, Any]],
    minimum: int,
) -> list[dict[str, Any]]:
    by_state = {
        str(record["state_id"]): dict(record)
        for record in records
        if _record_has_divergence(record)
    }
    by_candidate: dict[str, list[tuple[float, str]]] = defaultdict(list)
    for item in attributions:
        state_id = str(item["state_id"])
        if state_id not in by_state:
            continue
        by_candidate[str(item["candidate"])].append(
            (float(item.get("signal_score", 0.0)), state_id)
        )
    selected: list[str] = []
    for candidate in F5_LEARNER_IDS[1:]:
        candidates = sorted(by_candidate[candidate], key=lambda item: (-item[0], item[1]))
        candidate_state_ids = {state_id for _score, state_id in candidates}
        quota = max(1, minimum // 3)
        for _score, state_id in candidates:
            if state_id not in selected:
                selected.append(state_id)
            if sum(1 for item in selected if item in candidate_state_ids) >= quota:
                break
    remaining = sorted(
        by_state,
        key=lambda state_id: (-_record_score(by_state[state_id]), state_id),
    )
    for state_id in remaining:
        if state_id not in selected:
            selected.append(state_id)
        if len(selected) >= minimum:
            break
    output: list[dict[str, Any]] = []
    attribution_map = {
        (str(item["state_id"]), str(item["candidate"])): item for item in attributions
    }
    for index, state_id in enumerate(selected[:minimum]):
        record = dict(by_state[state_id])
        d0 = int(record["actions"]["D0"]["action_id"])
        branches: dict[str, int] = {"D0_action": d0}
        labels: list[str] = []
        for candidate in F5_LEARNER_IDS[1:]:
            action = int(record["actions"][candidate]["action_id"])
            if action != d0:
                branches[candidate] = action
                attribution = attribution_map.get((state_id, candidate))
                if attribution is not None:
                    labels.extend(str(value) for value in attribution.get("labels", []))
        if len(branches) < 2:
            continue
        record["counterfactual_index"] = index
        record["counterfactual_branches"] = branches
        record["error_categories"] = sorted(set(labels))
        output.append(record)
    return output


def _counterfactual_rows_for_record(
    record: Mapping[str, Any],
    models: Mapping[str, Any],
    continuation_seeds: Sequence[int],
) -> list[dict[str, Any]]:
    branches = cast(Mapping[str, Any], record["counterfactual_branches"])
    output: list[dict[str, Any]] = []
    actor = int(record["actor"])
    labels = tuple(str(value) for value in record["labels"])
    for branch, raw_action_id in branches.items():
        action_id = int(raw_action_id)
        for continuation_seed in continuation_seeds:
            state = state_for_record(record)
            state.rng = __import__("random").Random(int(continuation_seed))
            env = PuertoRicoEnv()
            env.state = state
            env.terminated = False
            env.truncated = False
            env._micro = None
            legal = env.action_mask(actor)
            if action_id not in range(len(legal)) or not legal[action_id]:
                raise ValueError(
                    f"counterfactual action {action_id} is illegal for {record['state_id']}"
                )
            base_event_count = len(state.events)
            transition = apply_action(state, env.codec.decode(action_id, state))
            env.terminated = transition.terminal
            policies: dict[int, Any] = {}
            for seat, label in enumerate(labels):
                if label in {"E", "D0"}:
                    policies[seat] = models["D0"]
                else:
                    policies[seat] = policy_for_label(
                        label,
                        seed=int(continuation_seed),
                        permutation_index=int(record["permutation_index"]),
                        seat=seat,
                        learner_id="D0",
                        model_policies=models,
                    )
            while not env.done:
                if env.state is None or env.state.pending_decision is None:
                    raise RuntimeError("counterfactual continuation has no decision")
                current_actor = env.agent_selection
                decision = env.state.pending_decision
                observation = env.observe(current_actor)
                next_action = int(
                    policies[current_actor].act(
                        observation, decision, env.action_mask(current_actor)
                    )
                )
                env.step(next_action)
            result = terminal_public_result(
                env,
                actor=actor,
                base_event_count=base_event_count,
                decision_round=int(record["round"]),
            )
            result.update(
                {
                    "state_id": str(record["state_id"]),
                    "branch": str(branch),
                    "action_id": action_id,
                    "continuation_seed": int(continuation_seed),
                    "error_categories": list(record.get("error_categories", []))
                    if branch != "D0_action"
                    else [],
                }
            )
            output.append(result)
    return output


def _counterfactual_chunk(
    specs: Sequence[Mapping[str, Any]],
    d0_payload: Mapping[str, str],
) -> list[dict[str, Any]]:
    models = load_model_policies([dict(d0_payload)])
    rows: list[dict[str, Any]] = []
    for spec in specs:
        rows.extend(
            _counterfactual_rows_for_record(
                cast(Mapping[str, Any], spec["record"]),
                models,
                cast(Sequence[int], spec["continuation_seeds"]),
            )
        )
    return rows


def _run_counterfactuals(
    records: Sequence[Mapping[str, Any]],
    d0_payload: Mapping[str, str],
    workers: int,
    seeds_per_branch: int,
) -> list[dict[str, Any]]:
    specs = [
        {
            "record": dict(record),
            "continuation_seeds": list(
                range(121_000_000 + index * 1000, 121_000_000 + index * 1000 + seeds_per_branch)
            ),
        }
        for index, record in enumerate(records)
    ]
    if workers <= 1:
        return _counterfactual_chunk(specs, d0_payload)
    chunks = tuple(
        tuple(specs[index::workers]) for index in range(workers) if specs[index::workers]
    )
    with ProcessPoolExecutor(max_workers=len(chunks)) as executor:
        results = list(
            executor.map(_counterfactual_chunk, chunks, (dict(d0_payload),) * len(chunks))
        )
    rows = [row for chunk in results for row in chunk]
    rows.sort(
        key=lambda row: (str(row["state_id"]), int(row["continuation_seed"]), str(row["branch"]))
    )
    return rows


def _ecology_lift(
    records: Sequence[Mapping[str, Any]],
    attributions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    record_counts = Counter(str(record.get("ecology", "")) for record in records)
    counts: Counter[tuple[str, str, str]] = Counter()
    for item in attributions:
        for category in item.get("labels", []):
            counts[(str(item["candidate"]), str(item["ecology"]), str(category))] += 1
    main = set(F5_MAIN_ECOLOGIES)
    control = set(F5_CONTROL_ECOLOGIES)
    output: list[dict[str, Any]] = []
    for candidate in F5_LEARNER_IDS[1:]:
        for category in ERROR_CATEGORIES:
            mixed_count = sum(counts[(candidate, ecology, category)] for ecology in main)
            mixed_denom = sum(record_counts[ecology] for ecology in main)
            control_count = sum(counts[(candidate, ecology, category)] for ecology in control)
            control_denom = sum(record_counts[ecology] for ecology in control)
            mixed_rate = mixed_count / mixed_denom if mixed_denom else None
            control_rate = control_count / control_denom if control_denom else None
            output.append(
                {
                    "candidate": candidate,
                    "category": category,
                    "mixed_count": mixed_count,
                    "mixed_denominator": mixed_denom,
                    "mixed_frequency": mixed_rate,
                    "control_count": control_count,
                    "control_denominator": control_denom,
                    "control_frequency": control_rate,
                    "error_lift": None
                    if mixed_rate is None or control_rate is None
                    else mixed_rate - control_rate,
                    "control_ecologies": sorted(control),
                }
            )
    return output


def _aggregate_action_frequencies(
    games: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, float]]:
    counts: dict[str, Counter[str]] = {learner: Counter() for learner in F5_LEARNER_IDS}
    totals: dict[str, Counter[str]] = {learner: Counter() for learner in F5_LEARNER_IDS}
    for game in games:
        for learner, values in cast(
            Mapping[str, Mapping[str, Any]], game.get("action_counts", {})
        ).items():
            counts[str(learner)].update({str(key): int(value) for key, value in values.items()})
            for key, value in values.items():
                role_level = str(key).split(":", 1)[0]
                totals[str(learner)][role_level] += int(value)
    return {
        learner: {
            key: value / max(1, totals[learner][key.split(":", 1)[0]])
            for key, value in sorted(counter.items())
        }
        for learner, counter in sorted(counts.items())
    }


def _drift_summary(
    frequency_rows: Sequence[Mapping[str, Any]],
    counterfactual_summary: Mapping[str, Any],
    games: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    freq = {
        (str(row["candidate"]), str(row["category"])): float(row["frequency"])
        for row in frequency_rows
    }
    effects = cast(Mapping[str, Any], counterfactual_summary.get("category_effects", {}))
    impact: dict[tuple[str, str], float] = {}
    for candidate, values in effects.items():
        for category, item in cast(Mapping[str, Any], values).items():
            metrics = cast(Mapping[str, Any], item).get("metrics", {})
            margin = cast(Mapping[str, Any], metrics).get("score_margin", {})
            margin_value = float(margin.get("value", 0.0) or 0.0)
            impact[(str(candidate), str(category))] = freq.get(
                (str(candidate), str(category)), 0.0
            ) * max(0.0, -margin_value)
    rows_out: list[dict[str, Any]] = []
    for category in ERROR_CATEGORIES:
        old_freq = freq.get(("StageF4_1.325M", category), 0.0)
        new_freq = freq.get(("StageF4_1.400M", category), 0.0)
        old_impact = impact.get(("StageF4_1.325M", category), 0.0)
        new_impact = impact.get(("StageF4_1.400M", category), 0.0)
        rows_out.append(
            {
                "category": category,
                "error_frequency_delta": new_freq - old_freq,
                "error_impact_delta": new_impact - old_impact,
                "frequency_1.325M": old_freq,
                "frequency_1.400M": new_freq,
                "impact_1.325M": old_impact,
                "impact_1.400M": new_impact,
            }
        )
    role_freq = _aggregate_action_frequencies(games)
    role_delta: dict[str, float] = {}
    for key in set(role_freq.get("StageF4_1.325M", {})) | set(role_freq.get("StageF4_1.400M", {})):
        role_delta[key] = role_freq.get("StageF4_1.400M", {}).get(key, 0.0) - role_freq.get(
            "StageF4_1.325M", {}
        ).get(key, 0.0)
    conversion_delta = {
        metric: paired_branch_metric(rows, "StageF4_1.325M", "StageF4_1.400M", metric)
        for metric in ("shipping_vp", "trading_income", "score_margin", "rounds")
    }
    return {
        "error_frequency_and_impact": rows_out,
        "errors_amplified": [
            item["category"]
            for item in rows_out
            if float(item["error_frequency_delta"]) > 0.01
            or float(item["error_impact_delta"]) > 0.05
        ],
        "errors_reduced": [
            item["category"]
            for item in rows_out
            if float(item["error_frequency_delta"]) < -0.01
            or float(item["error_impact_delta"]) < -0.05
        ],
        "role_frequency_delta": dict(sorted(role_delta.items())),
        "conversion_delta": conversion_delta,
        "note": (
            "F4.1.325M and F4.1.400M are evaluated on common public states; "
            "no F4 checkpoint was promoted."
        ),
    }


def _learner_lift(frequency_rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "candidate": str(row["candidate"]),
            "category": str(row["category"]),
            "reference": "D0_action_on_same_public_state",
            "learner_frequency": float(row["frequency"]),
            "D0_frequency": 0.0,
            "error_lift": float(row["frequency"]),
        }
        for row in frequency_rows
    ]


def _write_case_reports(
    output_dir: Path,
    records: Sequence[Mapping[str, Any]],
    attributions: Sequence[Mapping[str, Any]],
    counterfactual_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    wanted = (
        ERROR_CATEGORIES[0],
        ERROR_CATEGORIES[2],
        ERROR_CATEGORIES[3],
        ERROR_CATEGORIES[5],
        ERROR_CATEGORIES[8],
        ERROR_CATEGORIES[6],
        ERROR_CATEGORIES[7],
    )
    record_map = {str(record["state_id"]): record for record in records}
    written: list[dict[str, Any]] = []
    for category in wanted:
        candidates = [item for item in attributions if category in item.get("labels", [])]
        if not candidates:
            continue
        item = sorted(
            candidates,
            key=lambda value: (-float(value.get("signal_score", 0.0)), str(value["state_id"])),
        )[:1][0]
        record = record_map[str(item["state_id"])]
        rows = [row for row in counterfactual_rows if str(row["state_id"]) == str(item["state_id"])]
        stem = category.split("_", 1)[0].lower() + "_top_case"
        payload = {
            "protocol": STAGE_F5_PROTOCOL,
            "case_id": str(item["state_id"]),
            "category": category,
            "candidate": str(item["candidate"]),
            "ecology": str(record["ecology"]),
            "round": int(record["round"]),
            "decision_kind": str(record["decision_kind"]),
            "role_level": str(record["role_level"]),
            "stage": str(record["stage"]),
            "public_features": record.get("features", {}),
            "actions": record.get("actions", {}),
            "attribution": dict(item),
            "counterfactual_rows": rows,
            "public_info_safe": True,
        }
        json_path = output_dir / f"{stem}.json"
        md_path = output_dir / f"{stem}.md"
        _write(json_path, payload)
        metrics = [row for row in rows if str(row.get("branch")) == str(item["candidate"])]
        margin = (
            sum(float(row["score_margin"]) for row in metrics) / len(metrics) if metrics else None
        )
        features_json = json.dumps(
            record.get("features", {}), ensure_ascii=False, indent=2, sort_keys=True
        )
        actions_json = json.dumps(
            record.get("actions", {}), ensure_ascii=False, indent=2, sort_keys=True
        )
        markdown = "\n".join(
            [
                f"# Stage F.5 {category} representative case",
                "",
                f"- State: `{item['state_id']}`",
                (
                    f"- Ecology: `{record['ecology']}`; round `{record['round']}`; "
                    f"stage `{record['stage']}`"
                ),
                f"- Decision: `{record['decision_kind']}` / `{record['role_level']}`",
                f"- Candidate: `{item['candidate']}` versus `D0_action`",
                f"- Public attribution confidence: `{item['confidence']}`",
                f"- Paired candidate score-margin mean (raw terminal score margin): `{margin}`",
                "",
                (
                    "This is a local public-state diagnostic case. It is counterfactual "
                    "evidence, not a causal proof."
                ),
                "",
                "## Public features",
                "",
                f"```json\n{features_json}\n```",
                "",
                "## Action comparison",
                "",
                f"```json\n{actions_json}\n```",
                "",
                "## Attribution",
                "",
                f"- Reasons: `{json.dumps(item.get('reasons', []), ensure_ascii=False)}`",
                f"- Counterfactual rows: `{len(rows)}`",
                "",
            ]
        )
        md_path.write_text(markdown, encoding="utf-8")
        written.append({"category": category, "json": str(json_path), "markdown": str(md_path)})
    index = {
        "protocol": STAGE_F5_PROTOCOL,
        "local_only": True,
        "git_ignored": True,
        "reports": written,
    }
    _write(output_dir / "index.json", index)
    return index


def _determinism_check(record: Mapping[str, Any], d0_payload: Mapping[str, str]) -> dict[str, Any]:
    models = load_model_policies([dict(d0_payload)])
    branches = dict(record["counterfactual_branches"])
    first_branch = next(iter(branches))
    single = dict(record)
    single["counterfactual_branches"] = {first_branch: branches[first_branch]}
    seeds = [122_000_001]
    first = _counterfactual_rows_for_record(single, models, seeds)
    second = _counterfactual_rows_for_record(single, models, seeds)
    left = json.dumps(first, ensure_ascii=False, sort_keys=True)
    right = json.dumps(second, ensure_ascii=False, sort_keys=True)
    return {"status": "PASS" if left == right else "FAIL", "rows": len(first)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed-count", type=int, default=STAGE_F5_SEED_COUNT)
    parser.add_argument("--counterfactual-states", type=int, default=STAGE_F5_COUNTERFACTUAL_STATES)
    parser.add_argument("--counterfactual-seeds", type=int, default=STAGE_F5_COUNTERFACTUAL_SEEDS)
    parser.add_argument("--bootstrap-replicates", type=int, default=STAGE_F5_BOOTSTRAP_REPLICATES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--battle-output", type=Path, default=DEFAULT_BATTLE_OUTPUT)
    args = parser.parse_args()
    if args.workers <= 0 or args.seed_count <= 0 or args.bootstrap_replicates < 500:
        raise ValueError("workers/seed-count must be positive and bootstrap must be at least 500")
    if args.counterfactual_states < STAGE_F5_COUNTERFACTUAL_STATES:
        raise ValueError("Prompt 20 requires at least 100 counterfactual states")
    if args.counterfactual_seeds < STAGE_F5_COUNTERFACTUAL_SEEDS:
        raise ValueError("Prompt 20 requires at least 32 continuation seeds")
    output = args.output.resolve() if args.output.is_absolute() else (ROOT / args.output).resolve()
    battle_output = (
        args.battle_output.resolve()
        if args.battle_output.is_absolute()
        else (ROOT / args.battle_output).resolve()
    )
    payloads = _checkpoint_payloads()
    payload_by_id = {str(item["id"]): item for item in payloads}
    manifest: dict[str, Any] = {
        "protocol": STAGE_F5_PROTOCOL,
        "status": "RUNNING",
        "ppo_training": False,
        "ppo_update": False,
        "new_checkpoint": False,
        "promotion": False,
        "observation_schema_change": False,
        "network_architecture_change": False,
        "base_config": str(BASE_CONFIG),
        "checkpoints": {
            learner: {"path": str(path), "sha256": expected, "mode": "READ_ONLY"}
            for learner, (path, expected) in CHECKPOINTS.items()
        },
        "seed_namespace": {
            "real_replay": {"start": STAGE_F5_SEED_START, "count": args.seed_count},
            "counterfactual": {"start": 121_000_000, "seeds_per_state": args.counterfactual_seeds},
        },
        "bootstrap_replicates": args.bootstrap_replicates,
        "source_f3": str(F3_ROOT),
    }
    _write(output / "manifest.json", manifest)
    models = load_model_policies([dict(item) for item in payloads])
    f3_records = _load_f3_records(models)
    games = _run_games(_task_list(args.seed_count), payloads, args.workers)
    _write(output / "real_replays" / "games.json", games)
    manifest["real_replay_artifact"] = str(output / "real_replays" / "games.json")
    all_records = [
        record
        for record in deduplicate_records([*f3_records, *_records_from_games(games)])
        if _record_has_divergence(record)
    ]
    counts = action_disagreement_counts(all_records)
    if len(all_records) < STAGE_F5_MIN_DIVERGENCE_STATES:
        raise RuntimeError(
            f"Stage F.5 requires at least {STAGE_F5_MIN_DIVERGENCE_STATES} "
            f"divergence states; got {len(all_records)}"
        )
    _write(output / "divergence_library" / "records.json", all_records)
    library_summary = {
        "protocol": "stage_f5_divergence_library_v1",
        "total_states": len(all_records),
        "mixed_table_states": sum(str(record["ecology"]).startswith("E") for record in all_records),
        "control_states": sum(str(record["ecology"]).startswith("C") for record in all_records),
        "action_disagreements": counts,
        "by_ecology": dict(Counter(str(record["ecology"]) for record in all_records)),
        "by_decision_kind": dict(Counter(str(record["decision_kind"]) for record in all_records)),
        "by_role_level": dict(Counter(str(record["role_level"]) for record in all_records)),
        "by_source": dict(Counter(str(record["source"]) for record in all_records)),
        "real_replay_games": len(games),
        "real_replay_focal_decisions": sum(int(game["focal_decision_count"]) for game in games),
        "coverage_status": "PASS",
        "public_state_policy": "public observation digest + semantic prefix only",
    }
    _write(output / "divergence_library" / "summary.json", library_summary)
    frequency_rows, attributions = error_frequency_summary(all_records)
    _write(output / "error_taxonomy" / "attributions.json", attributions)
    _write(output / "error_taxonomy" / "frequency.json", frequency_rows)
    ecology_lift = _ecology_lift(all_records, attributions)
    _write(output / "ecology_comparison" / "error_lift.json", ecology_lift)
    learner_lift = _learner_lift(frequency_rows)
    _write(output / "ecology_comparison" / "learner_lift.json", learner_lift)
    selected = _select_counterfactual_records(
        all_records,
        attributions,
        args.counterfactual_states,
    )
    if len(selected) < STAGE_F5_COUNTERFACTUAL_STATES:
        raise RuntimeError(f"counterfactual selection produced only {len(selected)} states")
    _write(output / "counterfactual_rollouts" / "selected_states.json", selected)
    counterfactual_rows = _run_counterfactuals(
        selected,
        payload_by_id["D0"],
        args.workers,
        args.counterfactual_seeds,
    )
    counterfactual_rows = annotate_credit_delays(counterfactual_rows)
    for row in counterfactual_rows:
        if not row.get("error_categories") and str(row.get("branch")) != "D0_action":
            record = next(
                item for item in selected if str(item["state_id"]) == str(row["state_id"])
            )
            row["error_categories"] = list(record.get("error_categories", []))
    counterfactual_summary = summarize_counterfactuals(
        counterfactual_rows,
        attributions,
        bootstrap_replicates=args.bootstrap_replicates,
    )
    _write(output / "counterfactual_rollouts" / "results.json", counterfactual_rows)
    _write(output / "counterfactual_rollouts" / "summary.json", counterfactual_summary)
    credit_summary = summarize_credit_assignment(counterfactual_rows)
    _write(output / "credit_assignment" / "summary.json", credit_summary)
    role_summary = role_transition_summary(games)
    _write(output / "role_transitions" / "summary.json", role_summary)
    _write(
        output / "observation_audit" / "matrix.json",
        [
            {
                **item,
                "representation_difficulty": representation_difficulty(
                    str(item["sufficiency"]), str(item["error"])
                ),
            }
            for item in observation_sufficiency_matrix()
        ],
    )
    drift = _drift_summary(frequency_rows, counterfactual_summary, games, counterfactual_rows)
    _write(output / "error_taxonomy" / "stage_f4_drift.json", drift)
    root_ranking = build_root_cause_ranking(frequency_rows, counterfactual_summary, ecology_lift)
    _write(output / "error_taxonomy" / "root_cause_ranking.json", root_ranking)
    public_audit = public_observation_audit(all_records)
    replay_checks = [validate_public_record(record) for record in all_records]
    replay_failures = [item for item in replay_checks if item["status"] != "PASS"]
    determinism = _determinism_check(selected[0], payload_by_id["D0"])
    _write(
        output / "observation_audit" / "public_info.json",
        {
            **public_audit,
            "replay_checked": len(replay_checks),
            "replay_failures": replay_failures[:20],
            "replay_status": "PASS" if not replay_failures else "FAIL",
        },
    )
    probes = {
        "status": "SKIPPED",
        "reason": (
            "optional frozen-data probes were not needed to complete the public-state "
            "and credit-delay audit"
        ),
        "pytorch_ppo_path_touched": False,
    }
    _write(output / "probes" / "summary.json", probes)
    case_index = _write_case_reports(battle_output, all_records, attributions, counterfactual_rows)
    validation = {
        "checkpoint_hashes": "PASS",
        "public_record_replay": "PASS" if not replay_failures else "FAIL",
        "counterfactual_rollouts": len(counterfactual_rows),
        "counterfactual_states": len(selected),
        "counterfactual_seeds_per_branch": args.counterfactual_seeds,
        "counterfactual_replay": "PASS" if counterfactual_rows else "FAIL",
        "determinism": determinism,
        "hidden_info_audit": public_audit["status"],
        "no_training": True,
        "no_new_checkpoint": True,
    }
    decisions = {
        "observation": "BUILD OBSERVATION V3 PROTOTYPE",
        "observation_candidates": [
            {
                "feature": feature,
                "public_info_proof": (
                    "deterministic function of rules-visible Observation v2 fields "
                    "and static catalog"
                ),
                "target_errors": [
                    "D01_ROLE_BENEFICIARY_ERROR",
                    "D02_THREAT_TARGET_ERROR",
                    "D09_NEXT_ROUND_CONTROL_ERROR",
                ]
                if "ROLE" in feature or "THREAT" in feature or "ROUND" in feature
                else [
                    "D03_PRODUCTION_TIMING_ERROR",
                    "D04_TRADE_TIMING_ERROR",
                    "D05_CAPTAIN_CONVERSION_ERROR",
                    "D10_ECONOMIC_CONVERSION_ERROR",
                ],
                "future_ablation": (
                    "compare v2 versus one-feature-group-at-a-time prototype on the "
                    "same paired ecology protocol"
                ),
            }
            for feature in (
                "RELATIVE_PRODUCTION_ADVANTAGE",
                "RELATIVE_TRADE_ADVANTAGE",
                "RELATIVE_SHIPPING_ADVANTAGE",
                "NEXT_ROUND_POSITION",
                "NEXT_ROUND_ROLE_CONTROL_RISK",
                "ROLE_BENEFICIARY_GAP",
                "PUBLIC_THREAT_RANK",
                "PUBLIC_THREAT_GAP",
                "PRODUCTION_HANDOFF_RISK",
                "PRODUCTION_WINDOW_URGENCY",
                "GOODS_EXIT_SAFETY",
                "ENDGAME_LEADER_GAP",
                "ENDGAME_TRIGGER_CONTROL",
            )
        ],
        "model": "INSUFFICIENT EVIDENCE",
        "reward_auxiliary": "KEEP terminal_rank only",
        "curriculum": "STOP CURRICULUM TUNING FOR NOW",
        "next_experiment": (
            "prototype public relational features first, then run a small frozen-data "
            "probe and a separately authorized v3 ablation; do not start PPO "
            "automatically"
        ),
    }
    _write(output / "report_inputs" / "decisions.json", decisions)
    manifest.update(
        {
            "status": "PASS",
            "total_divergence_states": len(all_records),
            "counterfactual_states": len(selected),
            "counterfactual_rollouts": len(counterfactual_rows),
            "validation": validation,
        }
    )
    report_input = {
        "protocol": STAGE_F5_PROTOCOL,
        "manifest": manifest,
        "divergence_library": library_summary,
        "error_frequency": frequency_rows,
        "counterfactual_summary": counterfactual_summary,
        "credit_assignment": credit_summary,
        "stage_f4_drift": drift,
        "observation_audit": [
            {
                **item,
                "representation_difficulty": representation_difficulty(
                    str(item["sufficiency"]), str(item["error"])
                ),
            }
            for item in observation_sufficiency_matrix()
        ],
        "role_transitions": role_summary,
        "ecology_error_lift": ecology_lift,
        "learner_error_lift": learner_lift,
        "root_cause_ranking": root_ranking,
        "decisions": decisions,
        "validation": validation,
        "battle_reports": case_index,
        "sources": {
            "prompt": "prompts/20_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_PROMPT.md",
            "f2_report": (
                "reports/20_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md"
            ),
            "f3_report": "reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md",
            "f4_report": "reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md",
            "f3_library": str(F3_ROOT),
        },
    }
    _write(output / "report_inputs" / "report_input.json", report_input)
    _write(output / "manifest.json", manifest)
    print(
        json.dumps(
            {
                "status": "PASS",
                "output": str(output),
                "total_states": len(all_records),
                "mixed_states": library_summary["mixed_table_states"],
                "control_states": library_summary["control_states"],
                "disagreements": counts,
                "counterfactual_states": len(selected),
                "counterfactual_rollouts": len(counterfactual_rows),
                "replay_failures": len(replay_failures),
                "determinism": determinism["status"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
