"""F21 endpoint-only paired evaluation with complete four-seat commits."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import traceback
from collections import Counter
from collections.abc import Mapping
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
from puerto_rico.core.actions import ChooseRole  # noqa: E402
from puerto_rico.core.enums import DecisionKind, EventType  # noqa: E402
from puerto_rico.core.events import GoodSold, GoodsProduced, GoodsShipped  # noqa: E402
from puerto_rico.core.replay import state_hash  # noqa: E402
from puerto_rico.rl.action_codec import ActionCodec  # noqa: E402
from puerto_rico.rl.crossplay import (  # noqa: E402
    _competition_ranks,
    _group_for_label,
    _player_behavior_metrics,
    _policy_for_label,
    load_model_policies,
)
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402
from puerto_rico.rl.observation import policy_observation  # noqa: E402
from puerto_rico.rl.ppo import configure_torch_threads  # noqa: E402
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts import train_stage_f21 as runner  # noqa: E402
from scripts.stage_f20 import (  # noqa: E402
    atomic_json,
    balanced_assignments,
    crossed_paired_ci,
    evidence_label,
    file_sha256,
    focal_policy_map,
)
from scripts.stage_f21 import (  # noqa: E402
    EXPECTED_SHARDS,
    MAX_UNIT_SECONDS,
    PILOT_SAMPLES,
    RUN_IDS,
    TARGET_SAMPLES,
    ProtocolViolation,
    WorkerJob,
    check_deadline,
    read_json,
    supervise_workers,
)
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402

PUBLIC_EVENTS = {
    EventType.PLANTATION_TAKEN,
    EventType.BUILDING_BUILT,
    EventType.COLONISTS_ALLOCATED,
    EventType.GOODS_PRODUCED,
    EventType.GOOD_SOLD,
    EventType.GOODS_SHIPPED,
    EventType.GAME_END_TRIGGERED,
}
MODEL_IDS = ("D0",) + RUN_IDS


def shard_path(root: Path, spec: Mapping[str, Any]) -> Path:
    return (
        root
        / "evaluation"
        / str(spec["split"])
        / str(spec["candidate_id"])
        / str(spec["protocol"])
        / f"seed_{int(spec['seed_index']):04d}.json"
    )


def evaluation_specs(root: Path, split: str) -> list[dict[str, Any]]:
    if split not in EXPECTED_SHARDS:
        raise ValueError("unknown F21 evaluation split")
    if split != "PILOT_EVAL":
        runner.validate_formal_ready(root)
    runner.verify_sources(root)
    namespaces = read_json(root / "seed_manifest.json")["namespaces"]
    candidates = ("r0A", "r0B") if split == "PILOT_EVAL" else MODEL_IDS
    count = int(namespaces[split]["count"])
    if count != {"PILOT_EVAL": 6, "DEV": 12, "HOLDOUT": 96}[split]:
        raise ValueError("F21 evaluation seed count differs")
    source_sha = file_sha256(root / "source_manifest.json")
    input_data = read_json(root / "input_manifest.json")
    specs = []
    for candidate in candidates:
        if candidate == "D0":
            model_path = ROOT / input_data["D0_path"]
            samples = 0
        else:
            samples = PILOT_SAMPLES if split == "PILOT_EVAL" else TARGET_SAMPLES
            run_dir = root / ("pilot" if split == "PILOT_EVAL" else "formal") / candidate
            seed_name = ("PILOT_TRAIN" if split == "PILOT_EVAL" else "TRAIN") + "_r" + candidate[1]
            train_seed = int(namespaces[seed_name]["base"])
            identity = runner.recovery_identity(
                root, candidate, "PILOT" if split == "PILOT_EVAL" else "FORMAL", train_seed
            )
            from scripts.stage_f21 import GenerationStore

            store = GenerationStore(run_dir, identity)
            if store.committed_samples() != samples:
                raise ValueError("F21 evaluation candidate has not reached endpoint")
            model_path = (
                store.committed_checkpoint()
                if split == "PILOT_EVAL"
                else run_dir / f"milestone_{samples:09d}.pt"
            )
            if model_path is None or not model_path.is_file():
                raise FileNotFoundError(f"F21 evaluation candidate missing: {candidate}")
        model_hash = file_sha256(model_path)
        for protocol in F4_PROTOCOL_TEMPLATES:
            for index in range(count):
                specs.append(
                    {
                        "split": split,
                        "candidate_id": candidate,
                        "checkpoint_samples": samples,
                        "protocol": protocol,
                        "seed_index": index,
                        "seed": int(namespaces[split]["base"]) + index,
                        "checkpoint": str(model_path),
                        "checkpoint_sha256": model_hash,
                        "source_manifest_hash": source_sha,
                        "opponent_registry_hash": input_data["opponent_registry_hash"],
                        "task_id": f"eval/{split}/{candidate}/{protocol}/{index:04d}",
                    }
                )
    keys = {
        (
            item["split"],
            item["candidate_id"],
            item["checkpoint_samples"],
            item["protocol"],
            item["seed_index"],
            item["seed"],
        )
        for item in specs
    }
    if len(specs) != EXPECTED_SHARDS[split] or len(keys) != len(specs):
        raise ValueError("F21 evaluation task inventory mismatch")
    return specs


def validate_complete_shard(rows: list[dict[str, Any]], spec: Mapping[str, Any]) -> None:
    if len(rows) != 4 or {int(row.get("focal", -1)) for row in rows} != {0, 1, 2, 3}:
        raise ValueError("F21 shard needs four distinct focal seats")
    assignments = balanced_assignments(
        F4_PROTOCOL_TEMPLATES[str(spec["protocol"])], int(spec["seed_index"])
    )
    keys = set()
    for row in rows:
        focal = int(row["focal"])
        expected = {
            key: spec[key]
            for key in (
                "split",
                "candidate_id",
                "checkpoint_samples",
                "protocol",
                "seed_index",
                "seed",
                "checkpoint_sha256",
                "source_manifest_hash",
                "opponent_registry_hash",
            )
        }
        expected.update(
            {"focal": focal, "permutation_index": focal, "labels": list(assignments[focal])}
        )
        if any(row.get(key) != value for key, value in expected.items()):
            raise ValueError("F21 shard identity/order differs")
        key = (
            spec["split"],
            spec["candidate_id"],
            spec["checkpoint_samples"],
            spec["protocol"],
            spec["seed_index"],
            spec["seed"],
            focal,
        )
        if key in keys:
            raise ValueError("F21 shard duplicate row key")
        keys.add(key)
        if (
            row.get("terminal_rank") not in (1, 2, 3, 4)
            or row.get("terminal") is not True
            or not isinstance(row.get("first_place"), bool)
            or not row.get("terminal_digest")
            or not np.isfinite(float(row.get("score_margin", float("nan"))))
            or not np.isfinite(float(row.get("terminal_score", float("nan"))))
        ):
            raise ValueError("F21 shard has nonterminal/nonfinite outcome")


def play_f21_game(
    *,
    seed: int,
    focal: int,
    labels: tuple[str, ...],
    policies: dict[str, Any],
    deadline_at: float,
    trace_enabled: bool = True,
) -> dict[str, Any]:
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    state = env.state
    if state is None:
        raise RuntimeError("F21 evaluation reset has no game state")
    seats = {
        seat: _policy_for_label(
            label, seed=seed, permutation_index=focal, seat=seat, model_policies=policies
        )
        for seat, label in enumerate(labels)
    }
    public_counts: Counter[str] = Counter()
    role_counts: Counter[str] = Counter()
    action_ids: list[int] = []
    while not env.done:
        check_deadline(deadline_at)
        actor = env.agent_selection
        decision = state.pending_decision
        if decision is None:
            raise ValueError("F21 evaluation has no pending decision")
        observation = env.observe(actor)
        mask = env.action_mask(actor)
        if not any(mask):
            raise ValueError("F21 evaluation has empty action mask")
        if trace_enabled and actor == focal and decision.kind is DecisionKind.CHOOSE_ROLE:
            capacity = theoretical_production(observation)
            supply = public_goods_supply(observation)
            public_counts["focal_role_opportunities"] += 1
            if any(int(value) > 0 for value in capacity.values()):
                public_counts["with_theoretical_capacity"] += 1
            if any(min(int(capacity[good]), int(supply[good])) > 0 for good in capacity):
                public_counts["with_public_token_upper_bound"] += 1
            if state.triggered_end_conditions:
                public_counts["after_end_trigger"] += 1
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
            if any(int(value) > 0 for value in capacity.values()) and not others_capable:
                public_counts["only_focal_has_theoretical_capacity"] += 1
        action = seats[actor].act(observation, decision, mask)
        if (
            not isinstance(action, (int, np.integer))
            or not 0 <= int(action) < len(mask)
            or not mask[int(action)]
        ):
            raise ValueError("F21 evaluation illegal action")
        if trace_enabled and actor == focal and decision.kind is DecisionKind.CHOOSE_ROLE:
            semantic = ActionCodec.decode(int(action), state)
            if not isinstance(semantic, ChooseRole):
                raise ValueError("F21 role codec mismatch")
            role_counts[str(semantic.role.value)] += 1
        before_events = len(state.events)
        action_ids.append(int(action))
        env.step(int(action))
        if trace_enabled:
            for event in state.events[before_events:]:
                if event.event_type in PUBLIC_EVENTS:
                    public_counts[f"event_{event.event_type.value}"] += 1
                    if getattr(event, "player", None) == focal:
                        public_counts[f"focal_event_{event.event_type.value}"] += 1
                        if isinstance(event, GoodsProduced):
                            public_counts["focal_actual_goods_produced"] += sum(
                                int(quantity) for _good, quantity in event.goods
                            )
                        elif isinstance(event, GoodSold):
                            public_counts["focal_trade_income"] += int(event.doubloons)
                        elif isinstance(event, GoodsShipped):
                            public_counts["focal_shipping_vp"] += int(event.victory_points)
    if not env.final_scores or not env.ranking_groups or env.state is None:
        raise ValueError("F21 evaluation did not reach terminal ranking")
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
            "behavior": _player_behavior_metrics(state, seat),
        }
        for seat in range(4)
    ]
    return {
        "players": players,
        "terminal_digest": state_hash(state),
        "action_digest": hashlib.sha256(json.dumps(action_ids).encode()).hexdigest(),
        "decisions": len(action_ids),
        "semantic_actions": len(state.semantic_actions),
        "rounds": int(state.round_index),
        "public_opportunities": dict(public_counts),
        "role_counts": dict(role_counts),
        "rng_state_digest": hashlib.sha256(repr(state.rng.getstate()).encode()).hexdigest(),
    }


def _eval_worker(conn: Any, root_text: str, split: str) -> None:
    try:
        root = Path(root_text)
        runner.verify_sources(root)
        if split == "INSTRUMENT":
            if read_json(root / "manifest.json").get("run_kind") != "INSTRUMENT":
                raise ProtocolViolation("instrument evaluation requires isolated root")
        elif split != "PILOT_EVAL":
            runner.validate_formal_ready(root)
        configure_torch_threads(1)
        source = runner.inputs()[1]
        frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
        cached_identity: tuple[str, str] | None = None
        policies: dict[str, Any] | None = None
        conn.send({"status": "READY"})
        while True:
            request = conn.recv()
            if request == "STOP":
                break
            if not isinstance(request, dict) or request.get("op") != "EVAL":
                raise ValueError("F21 eval worker command differs")
            spec = request["spec"]
            deadline = float(request["deadline"])
            if (
                spec["split"] != split
                or spec["source_manifest_hash"] != file_sha256(root / "source_manifest.json")
                or file_sha256(Path(spec["checkpoint"])) != spec["checkpoint_sha256"]
            ):
                raise ValueError("F21 eval worker identity differs")
            identity = (spec["checkpoint"], spec["checkpoint_sha256"])
            if cached_identity != identity:
                loaded = load_model_policies(
                    [
                        {
                            "id": "E",
                            "checkpoint": spec["checkpoint"],
                            "config": str(ROOT / "configs/ppo_stage_c.json"),
                        }
                    ]
                )
                policies = focal_policy_map(frozen, loaded["E"])
                cached_identity = identity
            if policies is None:
                raise ValueError("F21 candidate policy missing")
            assignments = balanced_assignments(
                F4_PROTOCOL_TEMPLATES[spec["protocol"]], spec["seed_index"]
            )
            rows = []
            started = time.perf_counter()
            for focal, labels in enumerate(assignments):
                check_deadline(deadline)
                result = play_f21_game(
                    seed=int(spec["seed"]),
                    focal=focal,
                    labels=labels,
                    policies=policies,
                    deadline_at=deadline,
                )
                player = result["players"][focal]
                row = {
                    key: spec[key]
                    for key in (
                        "split",
                        "candidate_id",
                        "checkpoint_samples",
                        "protocol",
                        "seed_index",
                        "seed",
                        "checkpoint_sha256",
                        "source_manifest_hash",
                        "opponent_registry_hash",
                    )
                }
                row.update(
                    {
                        "focal": focal,
                        "permutation_index": focal,
                        "labels": list(labels),
                        "terminal_rank": player["rank"],
                        "terminal": True,
                        "first_place": player["first_place"],
                        "joint_first": player["joint_first"],
                        "score_margin": player["score_margin"],
                        "terminal_score": player["score"],
                        "terminal_digest": result["terminal_digest"],
                        "action_digest": result["action_digest"],
                        "rng_state_digest": result["rng_state_digest"],
                        "behavior": player["behavior"],
                        "public_opportunities": result["public_opportunities"],
                        "role_counts": result["role_counts"],
                        "rounds": result["rounds"],
                        "decisions": result["decisions"],
                    }
                )
                rows.append(row)
            validate_complete_shard(rows, spec)
            seconds = time.perf_counter() - started
            output = shard_path(root, spec)
            check_deadline(deadline)
            if output.exists():
                raise ValueError("F21 eval shard was committed concurrently")
            atomic_json(
                output, {"identity": spec["task_id"], "rows": rows, "game_seconds": seconds}
            )
            conn.send(
                {
                    "status": "COMMITTED",
                    "task_id": spec["task_id"],
                    "path": str(output),
                    "sha256": file_sha256(output),
                    "seconds": seconds,
                    "protocol": spec["protocol"],
                    "rows": 4,
                }
            )
    except BaseException as error:
        try:
            conn.send(
                {
                    "status": "ERROR",
                    "error": str(error),
                    "error_type": type(error).__name__,
                    "traceback": traceback.format_exc()[-8000:],
                }
            )
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        conn.close()


def run_evaluation(root: Path, split: str, workers: int, phase_finish: float) -> dict[str, Any]:
    if not 1 <= workers <= 4:
        raise ValueError("F21 eval workers must be 1..4")
    if split == "INSTRUMENT":
        if read_json(root / "manifest.json").get("run_kind") != "INSTRUMENT":
            raise ProtocolViolation("instrument evaluation requires isolated root")
        specs = read_json(root / "instrument_eval_specs.json")["tasks"]
        if not specs or any(spec["split"] != split for spec in specs):
            raise ProtocolViolation("invalid instrument evaluation tasks")
    else:
        specs = evaluation_specs(root, split)
    if len({spec["task_id"] for spec in specs}) != len(specs):
        raise ProtocolViolation("duplicate evaluation tasks")
    directory = root / "evaluation" / split
    timing_path = directory / "timing.json"
    if timing_path.exists():
        timing = read_json(timing_path)
    else:
        timing = {"started_at": time.time(), "intervals": []}
        atomic_json(timing_path, timing)
    completed: dict[str, dict[str, Any]] = {}
    pending = []

    def record_for(spec: dict[str, Any]) -> dict[str, Any] | None:
        output = shard_path(root, spec)
        if not output.exists():
            return None
        record = read_json(output)
        if record.get("identity") != spec["task_id"]:
            raise ProtocolViolation("committed eval shard identity differs")
        validate_complete_shard(record["rows"], spec)
        seconds = float(record["game_seconds"])
        if not np.isfinite(seconds) or seconds <= 0:
            raise ProtocolViolation("committed eval timing invalid")
        return {
            "task_id": spec["task_id"],
            "sha256": file_sha256(output),
            "seconds": seconds,
            "protocol": spec["protocol"],
            "rows": 4,
        }

    for spec in specs:
        record = record_for(spec)
        if record is None:
            pending.append(spec)
        else:
            completed[spec["task_id"]] = record
    old_summary = directory / "summary.json"
    if old_summary.exists():
        old = read_json(old_summary)
        if (
            len(completed) != len(specs)
            or old.get("complete_shards") != len(specs)
            or old.get("games") != 4 * len(specs)
        ):
            raise ProtocolViolation("evaluation summary disagrees with committed shards")
        if old.get("artifact_hashes") != {key: row["sha256"] for key, row in completed.items()}:
            raise ProtocolViolation("evaluation summary artifact hashes differ")
        return old
    queue = iter(pending)

    def next_job(index: int) -> WorkerJob | None:
        spec = next(queue, None)
        if spec is None:
            return None
        deadline = min(time.time() + MAX_UNIT_SECONDS, phase_finish)
        return WorkerJob(
            spec["task_id"], {"op": "EVAL", "spec": spec, "deadline": deadline}, deadline
        )

    def lookup(job: WorkerJob) -> dict[str, Any] | None:
        return record_for(job.request["spec"])

    def on_commit(index: int, job: WorkerJob, receipt: dict[str, Any]) -> None:
        if job.task_id in completed and completed[job.task_id] != receipt:
            raise ProtocolViolation("conflicting evaluation completion")
        completed[job.task_id] = receipt
        atomic_json(
            directory / "progress.json",
            {
                "split": split,
                "complete_shards": len(completed),
                "total_shards": len(specs),
                "missing_shards": len(specs) - len(completed),
            },
        )

    if pending:
        began = time.time()
        interval = {"started_at": began, "ended_at": None}
        timing["intervals"].append(interval)
        atomic_json(timing_path, timing)
        try:
            supervise_workers(
                root=root,
                targets=[
                    (_eval_worker, (str(root), split)) for _ in range(min(workers, len(pending)))
                ],
                next_job=next_job,
                lookup_commit=lookup,
                on_commit=on_commit,
                done=lambda: len(completed) == len(specs),
                phase_finish=phase_finish,
                recovery_keys=[f"eval/{split}"] * min(workers, len(pending)),
                journal_path=directory / "worker_events.json",
                instrument=split == "INSTRUMENT",
            )
        finally:
            interval["ended_at"] = time.time()
            atomic_json(timing_path, timing)
    if len(completed) != len(specs):
        raise ValueError("F21 evaluation missing complete shards")
    by_protocol: dict[str, float] = {}
    for row in completed.values():
        by_protocol[row["protocol"]] = by_protocol.get(row["protocol"], 0.0) + row["seconds"]
    result = {
        "split": split,
        "complete_shards": len(specs),
        "games": len(specs) * 4,
        "wall_seconds": time.time() - float(timing["started_at"]),
        "worker_seconds": sum(row["seconds"] for row in completed.values()),
        "per_protocol_game_seconds": by_protocol,
        "artifact_hashes": {key: row["sha256"] for key, row in completed.items()},
    }
    atomic_json(old_summary, result)
    return result


def paired_gains(
    ranks: np.ndarray[Any, Any], first: np.ndarray[Any, Any]
) -> tuple[dict[str, np.ndarray[Any, Any]], dict[str, np.ndarray[Any, Any]]]:
    if ranks.shape != (7, 13, 96, 4) or first.shape != ranks.shape:
        raise ValueError("F21 holdout tensor shape differs")
    if not np.isfinite(ranks).all() or not np.isfinite(first).all():
        raise ValueError("F21 holdout outcomes nonfinite/missing")
    comparisons = {
        "B_minus_A": ((1, 3, 5), (2, 4, 6)),
        "A_minus_D0": ((0, 0, 0), (1, 3, 5)),
        "B_minus_D0": ((0, 0, 0), (2, 4, 6)),
    }
    rank_gain = {}
    first_gain = {}
    for name, (baseline, candidate) in comparisons.items():
        rank_gain[name] = np.stack(
            [(ranks[b] - ranks[c]).mean(axis=-1) for b, c in zip(baseline, candidate, strict=True)]
        )
        first_gain[name] = np.stack(
            [(first[c] - first[b]).mean(axis=-1) for b, c in zip(baseline, candidate, strict=True)]
        )
        if rank_gain[name].shape != (3, 13, 96) or first_gain[name].shape != (3, 13, 96):
            raise ValueError("F21 paired gain axes differ")
    return rank_gain, first_gain


def supported_primary(stat: tuple[float, tuple[float, float]]) -> bool:
    return stat[0] >= 0.10 and stat[1][0] > 0


def retained_control(
    rank_stat: tuple[float, tuple[float, float]], first_stat: tuple[float, tuple[float, float]]
) -> bool:
    return rank_stat[1][0] >= -0.10 and first_stat[1][0] >= -0.03


def summarize(root: Path = runner.RUN_ROOT) -> dict[str, Any]:
    plan = root / "frozen_plan.json"
    if not plan.exists():
        pilot = root / "pilot_summary.json"
        status = (
            "BUDGET_INSUFFICIENT"
            if pilot.exists() and read_json(pilot)["status"] == "BUDGET_INSUFFICIENT"
            else "INCOMPLETE"
        )
        return {
            "execution_status": status,
            "learning_evidence_status": "NOT_ASSESSED",
            "promotion_status": "NOT_AUTHORIZED",
            "missing": [str(plan)],
        }
    missing = []
    for run_id in RUN_IDS:
        if not (root / "formal" / run_id / f"milestone_{TARGET_SAMPLES:09d}.pt").is_file():
            missing.append(f"formal/{run_id}/endpoint")
    manifest = read_json(plan)["tasks"]["shards"]
    for split in ("DEV", "HOLDOUT"):
        for candidate, samples, protocol, index, seed in manifest[split]:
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
    g5 = root / "checkpoints/G5.json"
    if not g5.is_file() or read_json(g5).get("status") != "PASS":
        missing.append(str(g5))
    if missing:
        result = {
            "execution_status": "INCOMPLETE",
            "learning_evidence_status": "NOT_ASSESSED",
            "promotion_status": "NOT_AUTHORIZED",
            "missing_count": len(missing),
            "missing": missing,
        }
        atomic_json(root / "missing.json", {"items": missing})
        atomic_json(root / "summary.json", result)
        return result
    specs = evaluation_specs(root, "HOLDOUT")
    lookup = {(item["candidate_id"], item["protocol"], item["seed_index"]): item for item in specs}
    if len(lookup) != EXPECTED_SHARDS["HOLDOUT"]:
        raise ValueError("F21 duplicate holdout shard task")
    protocols = tuple(F4_PROTOCOL_TEMPLATES)
    ranks = np.full((7, 13, 96, 4), np.nan)
    first = np.full_like(ranks, np.nan)
    margins = np.full_like(ranks, np.nan)
    opportunities: Counter[tuple[str, str, str]] = Counter()
    opportunity_seeds: dict[tuple[str, str, str], set[int]] = {}
    roles: Counter[tuple[str, str, str]] = Counter()
    for model_index, candidate in enumerate(MODEL_IDS):
        for protocol_index, protocol in enumerate(protocols):
            for seed_index in range(96):
                spec = lookup[(candidate, protocol, seed_index)]
                record = read_json(shard_path(root, spec))
                if record.get("identity") != spec["task_id"]:
                    raise ValueError("F21 holdout shard task identity differs")
                rows = record["rows"]
                validate_complete_shard(rows, spec)
                for row in rows:
                    seat = int(row["focal"])
                    if np.isfinite(ranks[model_index, protocol_index, seed_index, seat]):
                        raise ValueError("F21 duplicate holdout seat")
                    ranks[model_index, protocol_index, seed_index, seat] = float(
                        row["terminal_rank"]
                    )
                    first[model_index, protocol_index, seed_index, seat] = float(row["first_place"])
                    margins[model_index, protocol_index, seed_index, seat] = float(
                        row["score_margin"]
                    )
                    for key, value in row["public_opportunities"].items():
                        identity = (candidate, protocol, key)
                        opportunities[identity] += int(value)
                        if int(value) > 0:
                            opportunity_seeds.setdefault(identity, set()).add(seed_index)
                    for role, count in row["role_counts"].items():
                        roles[(candidate, protocol, role)] += int(count)
    rank_gain, first_gain = paired_gains(ranks, first)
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
        raise ValueError("F21 protocol groups differ")
    primary = {name: crossed_paired_ci(values[:, mixed, :]) for name, values in rank_gain.items()}
    macro = {name: crossed_paired_ci(values) for name, values in rank_gain.items()}
    control_results: dict[str, Any] = {}
    control_pass: dict[str, bool] = {}
    for name, values in rank_gain.items():
        entries = {}
        for index in controls:
            rank_stat = crossed_paired_ci(values[:, index : index + 1, :])
            first_stat = crossed_paired_ci(first_gain[name][:, index : index + 1, :])
            entries[protocols[index]] = {
                "rank": rank_stat,
                "first_place": first_stat,
                "pass": retained_control(rank_stat, first_stat),
            }
        control_results[name] = entries
        control_pass[name] = all(item["pass"] for item in entries.values())
    bd = rank_gain["B_minus_D0"]
    ad = rank_gain["A_minus_D0"]
    ba_replicates = [float(rank_gain["B_minus_A"][index, mixed, :].mean()) for index in range(3)]
    gates = {
        "ba_primary": supported_primary(primary["B_minus_A"]),
        "bd_primary": supported_primary(primary["B_minus_D0"]),
        "ad_primary": supported_primary(primary["A_minus_D0"]),
        "b_consistency": sum(value > 0 for value in ba_replicates) >= 2
        and all(value >= -0.10 for value in ba_replicates),
        "b_retention": control_pass["B_minus_A"]
        and control_pass["B_minus_D0"]
        and all(float(bd[:, index, :].mean()) >= -0.10 for index in mixed)
        and macro["B_minus_D0"][1][0] >= 0,
        "a_retention": control_pass["A_minus_D0"]
        and all(float(ad[:, index, :].mean()) >= -0.10 for index in mixed)
        and macro["A_minus_D0"][1][0] >= 0,
    }
    result = {
        "execution_status": "COMPLETE",
        "learning_evidence_status": evidence_label("COMPLETE", **gates),
        "promotion_status": "NOT_AUTHORIZED",
        "main_comparisons": primary,
        "all_ecology_macro": macro,
        "controls": control_results,
        "gates": gates,
        "training_replicate_B_minus_A": ba_replicates,
        "holdout_games": EXPECTED_SHARDS["HOLDOUT"] * 4,
        "development_games": EXPECTED_SHARDS["DEV"] * 4,
        "role_counts": {":".join(key): count for key, count in roles.items()},
        "public_opportunity_descriptives": {
            ":".join(key): {
                "decision_count": count,
                "original_seed_count": len(opportunity_seeds.get(key, set())),
                "mechanism_inference_allowed": len(opportunity_seeds.get(key, set())) >= 50,
            }
            for key, count in opportunities.items()
        },
        "rank_tensor_shape": list(ranks.shape),
        "missing": [],
    }
    atomic_json(root / "missing.json", {"items": []})
    atomic_json(root / "summary.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("dev", "holdout", "summarize"), required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    root = runner.RUN_ROOT
    runner.validate_preparation()
    with runner.exclusive_controller_lock(root):
        previous = runner.validate_resume_status(root)
        if previous is not None:
            result = previous
        elif args.mode == "summarize":
            result = summarize(root)
        else:
            plan = read_json(root / "frozen_plan.json")
            budget = plan["budget"]
            finish = budget["dev_finish" if args.mode == "dev" else "holdout_finish"]
            result = run_evaluation(root, args.mode.upper(), args.workers, float(finish))
    print(json.dumps(result, ensure_ascii=False, default=str))
    return 0 if result.get("execution_status", "COMPLETE") == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
