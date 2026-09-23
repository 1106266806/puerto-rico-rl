"""F19 frozen natural-chain tracing and continuation sensitivity; no training."""

from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import diagnose_stage_f18 as f18  # noqa: E402
from puerto_rico.bots.cross_round_planning import (  # noqa: E402
    public_goods_supply,
    theoretical_production,
)
from puerto_rico.core.actions import ChooseRole  # noqa: E402
from puerto_rico.core.catalog import BUILDING_CATALOG  # noqa: E402
from puerto_rico.core.enums import (  # noqa: E402
    BuildingKind,
    DecisionKind,
    EventType,
    Good,
    PlantationType,
    Role,
)
from puerto_rico.core.replay import event_to_dict, state_hash  # noqa: E402
from puerto_rico.rl.action_codec import ActionCodec  # noqa: E402
from puerto_rico.rl.observation import policy_observation  # noqa: E402
from puerto_rico.rl.stage_f3 import terminal_result  # noqa: E402

OLD = f18.OUT
OUT = ROOT / "runs/strategy_diagnostics/stage_f19"
TRACE_ECOLOGIES = ("M2_SSS", "M3_D0_3")
POLICIES = ("D0", "StrategicHeuristicBot")
METRICS = ("production", "trade_income", "shipping_vp")
RELEVANT_EVENTS = {
    EventType.PLANTATION_TAKEN,
    EventType.BUILDING_BUILT,
    EventType.COLONISTS_ALLOCATED,
    EventType.GOODS_PRODUCED,
    EventType.GOOD_SOLD,
    EventType.GOODS_SHIPPED,
    EventType.GAME_END_TRIGGERED,
}
ROLE_IDS = {role: ActionCodec.encode(ChooseRole(role)) for role in Role}
EXPECTED_COUNTS = {
    "comparison_states": 251,
    "trace_states": 120,
    "required_units": 540,
    "reused_units": 180,
    "executed_units": 360,
    "executed_rows": 15_808,
    "trace_rows": 10_720,
    "unique_rows": 23_392,
}
_WORK_DEADLINE = math.inf


def check_deadline() -> None:
    if time.time() >= _WORK_DEADLINE:
        raise TimeoutError("F19 work-unit deadline")


def validate_output_root(root: Path) -> None:
    """Reject historical directories and their ancestors before any error writes."""
    root = root.resolve()
    for stage in ("stage_f16", "stage_f17", "stage_f18"):
        protected = (ROOT / "runs/strategy_diagnostics" / stage).resolve()
        if root.is_relative_to(protected) or protected.is_relative_to(root):
            raise ValueError("F19 output cannot overlap protected historical directories")


def old_path(state_id: str, policy: str) -> Path:
    return f18.shard_path(OLD, "continuation", f"{state_id}:{policy}")


def comparable(record: Mapping[str, Any]) -> bool:
    choices = record["choices"]
    return (
        len(choices) >= 2
        and record["models"]["VANILLA"]["label"] in choices
        and record["models"]["G1"]["label"] in choices
    )


def frozen_records() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    selected = f18.read(OLD / "selected.json")
    all_rows: list[dict[str, Any]] = selected["rows"]
    if len(all_rows) != 300 or len({r["state_id"] for r in all_rows}) != 300:
        raise ValueError("F18 selected state count changed")
    comparisons = [r for r in all_rows if comparable(r)]
    traced = [r for r in all_rows if r["ecology"] in TRACE_ECOLOGIES]
    expected = {
        "M2_SSS": (51, 23, 30),
        "M3_D0_3": (50, 24, 40),
        "M9_S_OLD_QB_HHE": (50, 24, 34),
        "M10_S_NEW_QB_HHE": (50, 24, 34),
        "M11_S_OLD_SLD_HHE": (50, 22, 32),
    }
    for ecology, counts in expected.items():
        subset = [r for r in comparisons if r["ecology"] == ecology]
        observed = (
            len(subset),
            len({r["seed"] for r in subset}),
            sum(r["models"]["VANILLA"]["label"] != r["models"]["G1"]["label"] for r in subset),
        )
        if observed != counts:
            raise ValueError(f"F18 comparison population changed: {ecology}: {observed}")
    if len(comparisons) != 251 or len(traced) != 120:
        raise ValueError("F19 comparison or trace target changed")
    return comparisons, traced, selected


def unit_specs() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    comparisons, traced, selected = frozen_records()
    by_id = {r["state_id"]: r for r in comparisons + traced}
    compare_ids = {r["state_id"] for r in comparisons}
    trace_ids = {r["state_id"] for r in traced}
    specs = []
    for state_id in sorted(by_id):
        record = by_id[state_id]
        for policy in POLICIES:
            source = old_path(state_id, policy)
            exists = source.exists()
            if exists:
                shard = f18.read(source)
                if shard["key"] != f"{state_id}:{policy}" or shard["input_digest"] != f18.digest(
                    {"record": record, "focal_policy": policy}
                ):
                    raise ValueError(f"F18 continuation input mismatch: {source}")
            needs_trace = state_id in trace_ids
            specs.append(
                {
                    "key": f"{state_id}:{policy}",
                    "record": record,
                    "policy": policy,
                    "compare": state_id in compare_ids,
                    "trace": needs_trace,
                    "old_path": str(source.relative_to(ROOT)) if exists else None,
                    "old_sha256": f18.file_hash(source) if exists else None,
                    "execute": needs_trace or not exists,
                }
            )
    executed = [s for s in specs if s["execute"]]
    counts = {
        "comparison_states": len(comparisons),
        "trace_states": len(traced),
        "required_units": len(specs),
        "reused_units": len(specs) - len(executed),
        "executed_units": len(executed),
        "executed_rows": sum(len(s["record"]["choices"]) * len(f18.CF_SEEDS) for s in executed),
        "trace_rows": sum(
            len(s["record"]["choices"]) * len(f18.CF_SEEDS) for s in executed if s["trace"]
        ),
        "unique_rows": sum(len(s["record"]["choices"]) * len(f18.CF_SEEDS) for s in specs),
    }
    if counts != EXPECTED_COUNTS:
        raise ValueError(f"F19 frozen task count mismatch: {counts}")
    if len(selected["sensitivity_ids"]) != 60:
        raise ValueError("F18 sensitivity population changed")
    return specs, counts


def input_identity(specs: Sequence[Mapping[str, Any]], counts: Mapping[str, int]) -> dict[str, Any]:
    old_manifest = f18.read(OLD / "manifest.json")
    old_summary = f18.read(OLD / "summary.json")
    integrity = f18.read(OLD / "final_integrity.json")
    if (
        old_manifest["status"] != "COMPLETE"
        or old_summary["status"] != "COMPLETE"
        or integrity["status"] != "PASS"
    ):
        raise ValueError("F18 source run is not complete and verified")
    if f18.source_identity() != old_manifest["identity"]["sources"]:
        raise ValueError("F18 source changed")
    if f18.f17._checkpoint_hashes() != old_manifest["identity"]["checkpoints"]:
        raise ValueError("protected checkpoint changed")
    for name, old_hash in old_manifest["identity"]["historical_hashes"].items():
        if f18.file_hash(ROOT / name) != old_hash:
            raise ValueError(f"historical input changed: {name}")
    if list(f18.CF_SEEDS) != old_manifest["seed_audit"]["continuation_seeds"]:
        raise ValueError("continuation seeds changed")
    if f18.expert_pool_v4_manifest() != old_manifest["identity"]["expert_registry"]:
        raise ValueError("expert registry changed")
    return {
        "protocol": "f19-natural-chain-v1",
        "f18_inputs": {
            name: f18.file_hash(OLD / name)
            for name in ("manifest.json", "selected.json", "summary.json", "final_integrity.json")
        },
        "f18_sources": old_manifest["identity"]["sources"],
        "checkpoints": old_manifest["identity"]["checkpoints"],
        "opponents": old_manifest["identity"]["opponents"],
        "expert_registry": old_manifest["identity"]["expert_registry"],
        "continuation_seeds": list(f18.CF_SEEDS),
        "sampling": "F18 selected rows; start-state crop comparison only",
        "bootstrap_replicates": 10_000,
        "bootstrap_seed": 19_019,
        "coverage_floor": {"states": 50, "original_seeds": 12},
        "task_counts": dict(counts),
        "task_digest": f18.digest(
            [(s["key"], s["compare"], s["trace"], s["old_sha256"]) for s in specs]
        ),
        "source_sha256": f18.file_hash(Path(__file__)),
        "test_sha256": f18.file_hash(ROOT / "tests/training/test_stage_f19_diagnostics.py"),
        "model_updates": 0,
        "training_authorized": False,
    }


def preflight(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    validate_output_root(root)
    specs, counts = unit_specs()
    identity = input_identity(specs, counts)
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        manifest = f18.read(manifest_path)
        if manifest["identity"] != identity:
            raise ValueError("F19 source/input identity changed; cannot mix shards")
    else:
        started = time.time()
        manifest = {
            "identity": identity,
            "started_at": started,
            "dispatch_deadline": started + 3 * 3600,
            "hard_deadline": started + 4 * 3600,
            "execution_status": "INCOMPLETE",
            "training_authorized": False,
        }
        f18.write(manifest_path, manifest)
    f18.write(
        root / "task_manifest.json",
        {
            "counts": counts,
            "items": [{k: v for k, v in s.items() if k != "record"} for s in specs],
        },
    )
    return manifest, specs


def focal_public_observation(env: Any, focal: int) -> Mapping[str, Any]:
    """Read the public view without creating an adapter micro-decision."""
    zero_mask = (False,) * env.codec.action_space_size
    return policy_observation(env.state, focal, zero_mask)


def opportunity_snapshot(env: Any, focal: int) -> dict[str, Any]:
    obs = focal_public_observation(env, focal)
    theoretical = theoretical_production(obs)
    supply = public_goods_supply(obs)
    island = obs["island"]
    buildings = obs["buildings"]
    plantations = {
        kind.value: {
            "count": int(island[0, index, 0]),
            "occupied": int(island[0, index, 1]),
        }
        for index, kind in enumerate(PlantationType)
        if kind is not PlantationType.QUARRY
    }
    production_buildings = {
        kind.value: {
            "count": int(buildings[0, index, 0]),
            "occupied": int(buildings[0, index, 1]),
            "slots": int(buildings[0, index, 2]),
        }
        for index, kind in enumerate(BuildingKind)
        if BUILDING_CATALOG[kind].is_production
    }
    goods = {
        good.value: {
            "theoretical_capacity": int(theoretical[good]),
            "public_token_supply": int(supply[good]),
            "token_upper_bound": min(int(theoretical[good]), int(supply[good])),
            "inventory": int(obs["player_goods"][0, index]),
        }
        for index, good in enumerate(Good)
    }
    return {
        "round": int(env.state.round_index),
        "plantations": plantations,
        "production_buildings": production_buildings,
        "goods": goods,
        "triggered_end_conditions": bool(env.state.triggered_end_conditions),
    }


def role_opportunity(
    env: Any, actor: int, focal: int, action: int, decision_index: int
) -> dict[str, Any]:
    mask = env.action_mask(actor)
    decoded = ActionCodec.decode(action)
    if not isinstance(decoded, ChooseRole):
        raise ValueError("CHOOSE_ROLE action did not decode to ChooseRole")
    obs = focal_public_observation(env, focal)
    return {
        "decision_index": decision_index,
        "round": env.state.round_index,
        "actor": actor,
        "focal": focal,
        "focal_turn": actor == focal,
        "legal_roles": [role.value for role in Role if mask[ROLE_IDS[role]]],
        "role_bonuses": {
            role.value: int(obs["roles"][index, 1]) for index, role in enumerate(Role)
        },
        "chosen_role": decoded.role.value,
        "focal_public": opportunity_snapshot(env, focal),
    }


def step_with_trace(
    env: Any,
    action: int,
    focal: int,
    totals: dict[str, float],
    phases: set[str],
    trace: dict[str, Any] | None,
    decision_index: int,
) -> None:
    if trace is not None and env.state.pending_decision.kind is DecisionKind.CHOOSE_ROLE:
        trace["role_decisions"].append(
            role_opportunity(env, env.agent_selection, focal, action, decision_index)
        )
    before_events = len(env.state.events)
    f18.metrics_step(env, action, focal, totals, phases)
    if trace is None:
        return
    for event in env.state.events[before_events:]:
        if event.event_type in RELEVANT_EVENTS:
            trace["public_events"].append(
                {
                    "event": event_to_dict(event),
                    "focal_public_after": opportunity_snapshot(env, focal),
                    "snapshot_scope": "after_env_step_event_batch",
                }
            )


def continuation(
    record: Mapping[str, Any], crop: str, cf_seed: int, focal_policy: str, with_trace: bool
) -> dict[str, Any]:
    env = f18.env_for(record)
    focal = int(record["actor"])
    start_round = env.state.round_index
    deck_before = tuple(env.state.plantation_deck)
    env.state.rng = random.Random(cf_seed)
    if tuple(env.state.plantation_deck) != deck_before:
        raise ValueError("F19 changed pre-existing hidden deck")
    policies = f18.policies_for(record["labels"], int(record["seed"]), focal, focal_policy)
    totals = {
        k: 0.0
        for k in ("production", "trade_income", "shipping_vp", "factory_income", "sold", "shipped")
    }
    phases: set[str] = set()
    trace: dict[str, Any] | None = (
        {"role_decisions": [], "public_events": []} if with_trace else None
    )
    forced_action = f18.choices(env, focal)[crop]
    step_with_trace(env, forced_action, focal, totals, phases, trace, 0)
    if trace is not None:
        trace["initial_public_after_forced_crop"] = opportunity_snapshot(env, focal)
    windows = {"immediate": f18.window(env, focal, totals, phases)}
    decisions = 0
    while True:
        check_deadline()
        f18.capture_boundaries(env, focal, start_round, totals, phases, windows)
        if env.done:
            break
        actor = env.agent_selection
        obs, mask = env.observe(actor), env.action_mask(actor)
        if not any(mask):
            raise ValueError("empty F19 action mask")
        action = policies[actor].act(obs, env.state.pending_decision, mask)
        if not mask[action]:
            raise ValueError("illegal F19 frozen action")
        step_with_trace(env, action, focal, totals, phases, trace, decisions + 1)
        decisions += 1
        if decisions > 20_000:
            raise RuntimeError("F19 continuation decision limit")
    for name in ("current_round_end", "two_full_rounds"):
        windows.setdefault(name, {"available": False, "reason": "terminal_before_boundary"})
    windows["terminal"] = f18.window(env, focal, totals, phases)
    row = {
        "state_id": record["state_id"],
        "seed": record["seed"],
        "actor": focal,
        "ecology": record["ecology"],
        "crop": crop,
        "cf_seed": cf_seed,
        "focal_policy": focal_policy,
        "windows": windows,
        "terminal": terminal_result(env, focal),
        "terminal_digest": state_hash(env.state),
        "decisions": decisions,
    }
    if trace is not None:
        row["trace"] = trace
    return row


def verify_against_old(row: Mapping[str, Any], old_row: Mapping[str, Any]) -> None:
    compared = {k: v for k, v in row.items() if k != "trace"}
    if compared != old_row:
        raise ValueError(f"F19 tracing changed F18 trajectory: {row['state_id']}")


def old_rows(spec: Mapping[str, Any]) -> dict[tuple[str, int], dict[str, Any]]:
    if spec["old_path"] is None:
        return {}
    path = ROOT / spec["old_path"]
    if f18.file_hash(path) != spec["old_sha256"]:
        raise ValueError(f"F18 source shard changed: {path}")
    return {(r["crop"], int(r["cf_seed"])): r for r in f18.read(path)["result"]["rows"]}


def unit_result(spec: Mapping[str, Any]) -> dict[str, Any]:
    record = spec["record"]
    existing = old_rows(spec)
    rows = []
    for crop in sorted(record["choices"]):
        for cf_seed in f18.CF_SEEDS:
            check_deadline()
            row = continuation(record, crop, cf_seed, spec["policy"], spec["trace"])
            if existing:
                verify_against_old(row, existing[(crop, cf_seed)])
            rows.append(row)
    return {"state_id": record["state_id"], "policy": spec["policy"], "rows": rows}


def unit_worker(spec: Mapping[str, Any], hard_deadline: float) -> dict[str, Any]:
    global _WORK_DEADLINE
    started = time.time()
    _WORK_DEADLINE = min(time.time() + 900, hard_deadline)
    before = {name: f18.f17._model_digest(p) for name, p in f18.models().items()}
    torch = f18.require_torch()
    original_step = torch.optim.Adam.step

    def forbidden_step(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("F19 forbids optimizer updates")

    torch.optim.Adam.step = forbidden_step
    try:
        result = unit_result(spec)
    finally:
        torch.optim.Adam.step = original_step
    if before != {name: f18.f17._model_digest(p) for name, p in f18.models().items()}:
        raise RuntimeError("F19 frozen model parameters changed")
    result["runtime_seconds"] = time.time() - started
    return result


def pilot_worker(record: Mapping[str, Any], crop: str, seed: int, policy: str) -> dict[str, Any]:
    return continuation(record, crop, seed, policy, True)


def pilot(root: Path, specs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if (root / "pilot.json").exists():
        result = f18.read(root / "pilot.json")
        if result["status"] != "PASS":
            raise ValueError("prior pilot failed")
        return result
    by_ecology: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for spec in specs:
        r = spec["record"]
        if spec["compare"] and r["models"]["VANILLA"]["label"] != r["models"]["G1"]["label"]:
            by_ecology[r["ecology"]].append(r)
    cases = []
    for ecology in f18.ECOLOGIES:
        record = min(by_ecology[ecology], key=lambda r: r["state_id"])
        for policy in POLICIES:
            for crop in (record["models"]["VANILLA"]["label"], record["models"]["G1"]["label"]):
                for seed in f18.CF_SEEDS[:2]:
                    cases.append((record, crop, seed, policy))
    if len(cases) != 40:
        raise ValueError("pilot count is not 40")
    started = time.time()
    before_models = {n: f18.f17._model_digest(p) for n, p in f18.models().items()}
    outputs = []
    for record, crop, seed, policy in cases:
        row = continuation(record, crop, seed, policy, True)
        prior = old_path(record["state_id"], policy)
        if prior.exists():
            old = {(r["crop"], r["cf_seed"]): r for r in f18.read(prior)["result"]["rows"]}
            verify_against_old(row, old[(crop, seed)])
        verify_against_old(row, f18.continuation(record, crop, seed, policy))
        outputs.append(
            {
                "state_id": record["state_id"],
                "policy": policy,
                "crop": crop,
                "seed": seed,
                "terminal_digest": row["terminal_digest"],
                "trace_sha256": f18.digest(row["trace"]),
            }
        )
    # Two exact trace reproductions in fresh worker processes.
    with ProcessPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(pilot_worker, *case) for case in cases[:2]]
        for index, future in enumerate(futures):
            reproduced = future.result()
            if reproduced["terminal_digest"] != outputs[index]["terminal_digest"]:
                raise ValueError("cross-process pilot terminal mismatch")
            if f18.digest(reproduced["trace"]) != outputs[index]["trace_sha256"]:
                raise ValueError("cross-process pilot trace mismatch")
    if before_models != {n: f18.f17._model_digest(p) for n, p in f18.models().items()}:
        raise ValueError("pilot mutated model parameters")
    result = {
        "status": "PASS",
        "cases": len(cases),
        "cross_process_replays": 2,
        "seconds": time.time() - started,
        "outputs": outputs,
        "formal_rows_consumed": 0,
    }
    f18.write(root / "pilot.json", result)
    return result


def shard_path(root: Path, key: str) -> Path:
    return f18.shard_path(root, "units", key)


def shard_digest(spec: Mapping[str, Any]) -> str:
    return f18.digest(
        {
            "record": spec["record"],
            "policy": spec["policy"],
            "trace": spec["trace"],
            "cf_seeds": list(f18.CF_SEEDS),
            "old_sha256": spec["old_sha256"],
        }
    )


def validate_unit_shard(shard: Mapping[str, Any], spec: Mapping[str, Any]) -> None:
    if shard["key"] != spec["key"] or shard["input_digest"] != shard_digest(spec):
        raise ValueError(f"F19 shard input mismatch: {spec['key']}")
    result = shard["result"]
    expected = {(crop, seed) for crop in spec["record"]["choices"] for seed in f18.CF_SEEDS}
    actual = {(r["crop"], r["cf_seed"]) for r in result["rows"]}
    if result["state_id"] != spec["record"]["state_id"] or result["policy"] != spec["policy"]:
        raise ValueError(f"F19 shard identity mismatch: {spec['key']}")
    if len(result["rows"]) != len(expected) or actual != expected:
        raise ValueError(f"F19 shard is incomplete: {spec['key']}")
    for row in result["rows"]:
        if (
            row["state_id"] != spec["record"]["state_id"]
            or row["seed"] != spec["record"]["seed"]
            or row["ecology"] != spec["record"]["ecology"]
            or row["actor"] != spec["record"]["actor"]
            or row["focal_policy"] != spec["policy"]
        ):
            raise ValueError(f"F19 row identity mismatch: {spec['key']}")
    if spec["trace"] and any("trace" not in r for r in result["rows"]):
        raise ValueError(f"F19 trace missing: {spec['key']}")
    if any("trace" in r for r in result["rows"]) != bool(spec["trace"]):
        raise ValueError(f"F19 trace mode mismatch: {spec['key']}")


def dispatch(
    root: Path,
    specs: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    workers: int,
    trace_mode: bool,
) -> dict[str, Any]:
    applicable = [s for s in specs if s["execute"] and bool(s["trace"]) == trace_mode]
    pending = []
    for spec in applicable:
        path = shard_path(root, spec["key"])
        if path.exists():
            validate_unit_shard(f18.read(path), spec)
        else:
            pending.append(spec)
    complete = len(applicable) - len(pending)
    iterator = iter(pending)
    active: dict[Any, Mapping[str, Any]] = {}
    error = None
    with ProcessPoolExecutor(max_workers=workers) as pool:
        exhausted = False
        while active or not exhausted:
            while (
                len(active) < workers
                and not exhausted
                and time.time() < manifest["dispatch_deadline"]
            ):
                spec = next(iterator, None)
                if spec is None:
                    exhausted = True
                else:
                    active[pool.submit(unit_worker, spec, manifest["hard_deadline"])] = spec
            if time.time() >= manifest["dispatch_deadline"]:
                exhausted = True
            if not active:
                break
            finished, _ = wait(active, timeout=30, return_when=FIRST_COMPLETED)
            for future in finished:
                spec = active.pop(future)
                try:
                    result = future.result()
                    shard = {
                        "key": spec["key"],
                        "input_digest": shard_digest(spec),
                        "result": result,
                    }
                    validate_unit_shard(shard, spec)
                    f18.write(shard_path(root, spec["key"]), shard)
                    complete += 1
                    print(
                        json.dumps(
                            {
                                "phase": "trace" if trace_mode else "continuation",
                                "complete": complete,
                                "total": len(applicable),
                            }
                        ),
                        flush=True,
                    )
                except Exception as exc:
                    error = f"{spec['key']}: {type(exc).__name__}: {exc}"
                    exhausted = True
                    break
            if error:
                for future in active:
                    future.cancel()
                break
    missing = [s["key"] for s in applicable if not shard_path(root, s["key"]).exists()]
    status = "INVALID" if error else "COMPLETE" if not missing else "INCOMPLETE"
    progress = {
        "status": status,
        "phase": "trace" if trace_mode else "continuation",
        "total": len(applicable),
        "complete": len(applicable) - len(missing),
        "missing_keys": missing,
        "error": error,
    }
    f18.write(root / f"{progress['phase']}_progress.json", progress)
    if error:
        raise RuntimeError(error)
    return progress


def seed_clustered_ci(pairs: Sequence[tuple[int, float]]) -> dict[str, Any]:
    """Average within original game seeds before paired resampling."""
    groups: dict[int, list[float]] = defaultdict(list)
    for seed, value in pairs:
        if not math.isfinite(value):
            raise ValueError("nonfinite F19 statistic")
        groups[int(seed)].append(float(value))
    means = np.asarray([np.mean(values) for _, values in sorted(groups.items())], dtype=float)
    if not len(means):
        return {"n_original_seeds": 0, "n_observations": 0, "mean": None, "ci95": None}
    samples = np.random.default_rng(19_019).choice(means, size=(10_000, len(means)), replace=True)
    boot = samples.mean(axis=1)
    return {
        "n_original_seeds": len(means),
        "n_observations": len(pairs),
        "mean": float(means.mean()),
        "ci95": [float(x) for x in np.percentile(boot, [2.5, 97.5])],
    }


def read_unit_rows(root: Path, spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    if spec["execute"]:
        path = shard_path(root, spec["key"])
        shard = f18.read(path)
        validate_unit_shard(shard, spec)
        return shard["result"]["rows"]
    rows = list(old_rows(spec).values())
    validate_unit_shard(
        {
            "key": spec["key"],
            "input_digest": shard_digest(spec),
            "result": {
                "state_id": spec["record"]["state_id"],
                "policy": spec["policy"],
                "rows": rows,
            },
        },
        spec,
    )
    return rows


def trajectory_flags(row: Mapping[str, Any]) -> dict[str, bool]:
    trace = row["trace"]
    snapshots = [trace["initial_public_after_forced_crop"]]
    snapshots += [entry["focal_public"] for entry in trace["role_decisions"]]
    snapshots += [entry["focal_public_after"] for entry in trace["public_events"]]
    has_crop_and_building = False
    for snapshot in snapshots:
        for good in Good:
            planted = snapshot["plantations"][good.value]["count"] > 0
            building = good is Good.CORN or any(
                BUILDING_CATALOG[BuildingKind(kind)].production_good is good and value["count"] > 0
                for kind, value in snapshot["production_buildings"].items()
            )
            has_crop_and_building |= planted and building
    own_role = [d for d in trace["role_decisions"] if d["focal_turn"]]
    ready_craft = [
        d
        for d in own_role
        if Role.CRAFTSMAN.value in d["legal_roles"]
        and any(g["token_upper_bound"] > 0 for g in d["focal_public"]["goods"].values())
    ]
    focal_events = [
        x["event"] for x in trace["public_events"] if x["event"].get("player") == row["actor"]
    ]
    production_sequences = [
        e["sequence"] for e in focal_events if e["event_type"] == EventType.GOODS_PRODUCED.value
    ]
    first_production = min(production_sequences, default=math.inf)
    converted_after_production = any(
        e["event_type"] in (EventType.GOOD_SOLD.value, EventType.GOODS_SHIPPED.value)
        and e["sequence"] > first_production
        for e in focal_events
    )
    return {
        "crop_and_building_ever": has_crop_and_building,
        "occupied_capacity_ever": any(
            any(g["theoretical_capacity"] > 0 for g in s["goods"].values()) for s in snapshots
        ),
        "token_upper_bound_ever": any(
            any(g["token_upper_bound"] > 0 for g in s["goods"].values()) for s in snapshots
        ),
        "own_craft_legal_and_ready": any(
            Role.CRAFTSMAN.value in d["legal_roles"]
            and any(g["token_upper_bound"] > 0 for g in d["focal_public"]["goods"].values())
            for d in own_role
        ),
        "own_craft_ready_chose_other": any(
            d["chosen_role"] != Role.CRAFTSMAN.value for d in ready_craft
        ),
        "own_craft_ready_chose_craftsman": any(
            d["chosen_role"] == Role.CRAFTSMAN.value for d in ready_craft
        ),
        "own_captain_legal_with_inventory": any(
            Role.CAPTAIN.value in d["legal_roles"]
            and any(g["inventory"] > 0 for g in d["focal_public"]["goods"].values())
            for d in own_role
        ),
        "own_trader_legal_with_inventory": any(
            Role.TRADER.value in d["legal_roles"]
            and any(g["inventory"] > 0 for g in d["focal_public"]["goods"].values())
            for d in own_role
        ),
        "own_craft_chosen": any(d["chosen_role"] == Role.CRAFTSMAN.value for d in own_role),
        "other_craft_chosen": any(
            not d["focal_turn"] and d["chosen_role"] == Role.CRAFTSMAN.value
            for d in trace["role_decisions"]
        ),
        "craftsman_phase_reached": Role.CRAFTSMAN.value in row["windows"]["terminal"]["phases"],
        "actual_production": row["windows"]["terminal"]["metrics"]["production"] > 0,
        "trader_phase_reached": Role.TRADER.value in row["windows"]["terminal"]["phases"],
        "actual_trade_income": row["windows"]["terminal"]["metrics"]["trade_income"] > 0,
        "captain_phase_reached": Role.CAPTAIN.value in row["windows"]["terminal"]["phases"],
        "actual_shipping_vp": row["windows"]["terminal"]["metrics"]["shipping_vp"] > 0,
        "conversion_event_after_production": converted_after_production,
        "production_without_later_conversion_before_terminal": bool(production_sequences)
        and not converted_after_production,
        "terminal_before_two_full_rounds": not row["windows"]["two_full_rounds"]["available"],
    }


def comparison_gain(rows: Mapping[str, list[dict[str, Any]]], metric: str) -> float:
    vanilla = {r["cf_seed"]: r for r in rows["vanilla"]}
    g1 = {r["cf_seed"]: r for r in rows["g1"]}
    if vanilla.keys() != g1.keys() or len(vanilla) != len(f18.CF_SEEDS):
        raise ValueError("incomplete paired F19 result")
    values = []
    for seed in f18.CF_SEEDS:
        left = vanilla[seed]["terminal"][metric]
        right = g1[seed]["terminal"][metric]
        values.append(left - right if metric == "rank" else right - left)
    return float(np.mean(values))


def paired_interaction(
    records: Sequence[Mapping[str, Any]], metric: str
) -> list[tuple[int, float]]:
    return [
        (v["D0"]["seed"], v["StrategicHeuristicBot"][metric] - v["D0"][metric]) for v in records
    ]


def coverage_for(
    rows: Mapping[str, list[dict[str, Any]]], phase: str, metric: str
) -> dict[str, bool]:
    vanilla = {r["cf_seed"]: r for r in rows["vanilla"]}
    g1 = {r["cf_seed"]: r for r in rows["g1"]}
    paired = [
        (
            phase in vanilla[seed]["windows"]["terminal"]["phases"],
            phase in g1[seed]["windows"]["terminal"]["phases"],
            vanilla[seed]["windows"]["terminal"]["metrics"][metric] > 0,
            g1[seed]["windows"]["terminal"]["metrics"][metric] > 0,
        )
        for seed in f18.CF_SEEDS
    ]
    return {
        "vanilla_phase": any(v for v, _, _, _ in paired),
        "g1_phase": any(g for _, g, _, _ in paired),
        "same_seed_both_phase": any(v and g for v, g, _, _ in paired),
        "vanilla_positive": any(v for _, _, v, _ in paired),
        "g1_positive": any(g for _, _, _, g in paired),
        "same_seed_both_positive": any(v and g for _, _, v, g in paired),
    }


def summarize(root: Path, specs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if input_identity(specs, EXPECTED_COUNTS) != f18.read(root / "manifest.json")["identity"]:
        raise ValueError("F19 input/source identity changed before summary")
    missing = [s["key"] for s in specs if s["execute"] and not shard_path(root, s["key"]).exists()]
    if missing:
        result = {
            "execution_status": "INCOMPLETE",
            "evidence_status": "INSUFFICIENT",
            "training_authorized": False,
            "missing_keys": missing,
        }
        f18.write(root / "summary.json", result)
        return result
    for gate in ("instrument_tests.json", "pilot.json"):
        if not (root / gate).exists() or f18.read(root / gate)["status"] != "PASS":
            raise ValueError(f"required F19 gate is missing or failed: {gate}")
    by_state: dict[str, dict[str, Any]] = defaultdict(dict)
    role_values: dict[tuple[str, str, str, str, int], list[int]] = defaultdict(list)
    role_raw: dict[tuple[str, str, str], dict[str, Any]] = defaultdict(
        lambda: {"rows": 0, "positive": 0, "states": set(), "seeds": set()}
    )
    traced_rows = 0
    counts: Counter[str] = Counter()
    trajectory_keys: set[tuple[str, str, str, int]] = set()
    window_counts: Counter[str] = Counter()
    role_choices: dict[str, Counter[str]] = defaultdict(Counter)
    reference_pairs: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for spec in specs:
        rows = read_unit_rows(root, spec)
        record = spec["record"]
        counts["completed_units"] += 1
        counts["executed_units" if spec["execute"] else "reused_units"] += 1
        counts["executed_rows" if spec["execute"] else "reused_rows"] += len(rows)
        by_crop: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            key = (row["state_id"], row["focal_policy"], row["crop"], row["cf_seed"])
            if key in trajectory_keys:
                raise ValueError("duplicate F19 trajectory")
            trajectory_keys.add(key)
            for name, window in row["windows"].items():
                window_counts[f"{name}|{window['available']}"] += 1
            by_crop[row["crop"]].append(row)
            if spec["trace"]:
                traced_rows += 1
                flags = trajectory_flags(row)
                for flag, present in flags.items():
                    key = (record["ecology"], spec["policy"], flag)
                    group = role_raw[key]
                    group["rows"] += 1
                    group["positive"] += int(present)
                    if present:
                        group["states"].add(record["state_id"])
                        group["seeds"].add(record["seed"])
                    role_values[
                        (
                            record["ecology"],
                            spec["policy"],
                            flag,
                            record["state_id"],
                            record["seed"],
                        )
                    ].append(int(present))
                for decision in row["trace"]["role_decisions"]:
                    if not decision["focal_turn"]:
                        continue
                    goods = decision["focal_public"]["goods"].values()
                    ready = any(g["token_upper_bound"] > 0 for g in goods)
                    if ready and Role.CRAFTSMAN.value in decision["legal_roles"]:
                        role_choices[f"{record['ecology']}|{spec['policy']}|craft_legal_ready"][
                            decision["chosen_role"]
                        ] += 1
        if spec["compare"]:
            vanilla_label = record["models"]["VANILLA"]["label"]
            g1_label = record["models"]["G1"]["label"]
            branch = {"vanilla": by_crop[vanilla_label], "g1": by_crop[g1_label]}
            by_state[record["state_id"]][spec["policy"]] = {
                "seed": int(record["seed"]),
                "ecology": record["ecology"],
                "same_crop": vanilla_label == g1_label,
                "rank_gain": comparison_gain(branch, "rank"),
                "margin_gain": comparison_gain(branch, "score_margin"),
                "coverage": {
                    metric: coverage_for(branch, phase, metric)
                    for phase, metric in (
                        ("craftsman", "production"),
                        ("trader", "trade_income"),
                        ("captain", "shipping_vp"),
                    )
                },
            }
            for model in ("D0", "V2"):
                label = record["models"][model]["label"]
                if label in by_crop:
                    reference = {"vanilla": by_crop[vanilla_label], "g1": by_crop[label]}
                    for metric in ("rank", "score_margin"):
                        reference_pairs[
                            f"{record['ecology']}|{spec['policy']}|{model}|{metric}"
                        ].append((record["seed"], comparison_gain(reference, metric)))
    if (
        traced_rows != EXPECTED_COUNTS["trace_rows"]
        or len(by_state) != 251
        or len(trajectory_keys) != EXPECTED_COUNTS["unique_rows"]
        or any(
            counts[k] != EXPECTED_COUNTS[k]
            for k in ("executed_rows", "executed_units", "reused_units")
        )
        or counts["completed_units"] != EXPECTED_COUNTS["required_units"]
    ):
        raise ValueError("F19 summary population incomplete")
    comparisons = {}
    coverage = {}
    for ecology in f18.ECOLOGIES:
        records = [v for v in by_state.values() if v["D0"]["ecology"] == ecology]
        for metric in ("rank_gain", "margin_gain"):
            for policy in POLICIES:
                pairs = [(v[policy]["seed"], v[policy][metric]) for v in records]
                result = seed_clustered_ci(pairs)
                result.update(
                    n_states=len(records),
                    same_crop_states=sum(v[policy]["same_crop"] for v in records),
                )
                comparisons[f"{ecology}|{policy}|{metric}"] = result
            interaction = paired_interaction(records, metric)
            comparisons[f"{ecology}|interaction|{metric}"] = {
                **seed_clustered_ci(interaction),
                "n_states": len(records),
            }
        for policy in POLICIES:
            for metric in METRICS:
                for kind in (
                    "vanilla_phase",
                    "g1_phase",
                    "same_seed_both_phase",
                    "vanilla_positive",
                    "g1_positive",
                    "same_seed_both_positive",
                ):
                    present = [v for v in records if v[policy]["coverage"][metric][kind]]
                    coverage[f"{ecology}|{policy}|{metric}|{kind}"] = {
                        "states": len(present),
                        "original_seeds": len({v[policy]["seed"] for v in present}),
                        "sufficient": len(present) >= 50
                        and len({v[policy]["seed"] for v in present}) >= 12,
                    }
    role_summary = {}
    for (ecology, policy, flag), raw in role_raw.items():
        pairs = [
            (seed, float(np.mean(values)))
            for (e, p, f, _sid, seed), values in role_values.items()
            if (e, p, f) == (ecology, policy, flag)
        ]
        role_summary[f"{ecology}|{policy}|{flag}"] = {
            "trajectories": raw["rows"],
            "positive_trajectories": raw["positive"],
            "positive_states": len(raw["states"]),
            "positive_original_seeds": len(raw["seeds"]),
            "equal_seed_state_mean_rate": seed_clustered_ci(pairs),
        }
    candidates = []
    for ecology in f18.ECOLOGIES:
        effects = [comparisons[f"{ecology}|{p}|rank_gain"] for p in POLICIES]
        enough_chain = all(
            coverage[f"{ecology}|{p}|{m}|same_seed_both_phase"]["sufficient"]
            for p in POLICIES
            for m in METRICS
        )
        if enough_chain and all(
            e["n_states"] >= 50 and e["n_original_seeds"] >= 12 and e["ci95"][0] > 0
            for e in effects
        ):
            candidates.append(ecology)
    result = {
        "execution_status": "COMPLETE",
        "evidence_status": "FOLLOWUP_REPLICATION_CANDIDATE"
        if len(candidates) >= 2
        else "INSUFFICIENT",
        "training_authorized": False,
        **dict(counts),
        "unique_rows": len(trajectory_keys),
        "trace_rows": traced_rows,
        "comparison_states": len(by_state),
        "comparisons": comparisons,
        "coverage": coverage,
        "role_chain": role_summary,
        "role_choices_given_craft_opportunity": {k: dict(v) for k, v in role_choices.items()},
        "window_availability": dict(window_counts),
        "reference_comparisons": {k: seed_clustered_ci(v) for k, v in reference_pairs.items()},
        "replication_candidates": candidates,
        "interpretation": (
            "Exploratory natural continuation on F18 states; no causal role intervention"
        ),
    }
    f18.write(root / "summary.json", result)
    return result


def instrument_gate(root: Path) -> None:
    test_path = ROOT / "tests/training/test_stage_f19_diagnostics.py"
    if not test_path.exists():
        raise FileNotFoundError(test_path)
    run = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            str(test_path),
            "--basetemp",
            str(root / "instrument_test_tmp"),
            "-o",
            f"cache_dir={root / 'pytest_cache'}",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=900,
    )
    result = {
        "status": "PASS" if run.returncode == 0 and "skipped" not in run.stdout else "INVALID",
        "exit_code": run.returncode,
        "output_tail": run.stdout[-4000:],
        "error_tail": run.stderr[-2000:],
        "test_sha256": f18.file_hash(test_path),
    }
    f18.write(root / "instrument_tests.json", result)
    if result["status"] != "PASS":
        raise RuntimeError("F19 critical instrument tests failed or were skipped")


@contextmanager
def timed_phase(root: Path, phase: str) -> Any:
    started = time.time()
    status = "PASS"
    try:
        yield
    except BaseException:
        status = "INTERRUPTED_OR_INVALID"
        raise
    finally:
        ended = time.time()
        path = root / "timings.json"
        history = f18.read(path) if path.exists() else []
        history.append(
            {
                "phase": phase,
                "started_at": started,
                "ended_at": ended,
                "seconds": ended - started,
                "status": status,
            }
        )
        f18.write(path, history)


def checkpoint(root: Path, gate: str, status: str, evidence: str, next_step: str) -> None:
    path = root / "checkpoints.json"
    record = f18.read(path) if path.exists() else {}
    record[gate] = {
        "status": status,
        "evidence": evidence,
        "next_step": next_step,
        "recorded_at": time.time(),
    }
    f18.write(path, record)


def run_modes(root: Path, mode: str, workers: int) -> int:
    validate_output_root(root)
    if (root / "failure.json").exists():
        raise RuntimeError("Prior F19 failure requires inspection; cannot silently retry")
    with timed_phase(root, "preflight"):
        manifest, specs = preflight(root)
    checkpoint(root, "G0", "PASS", "manifest.json; task_manifest.json", "instrument tests")
    if mode in ("preflight", "all"):
        with timed_phase(root, "instrument_tests"):
            instrument_gate(root)
        checkpoint(root, "G1", "PASS", "instrument_tests.json", "pilot")
        print(
            json.dumps({"preflight": "PASS", "tasks": manifest["identity"]["task_counts"]}),
            flush=True,
        )
    if mode in ("pilot", "trace", "continuation", "all"):
        if not (root / "instrument_tests.json").exists():
            raise ValueError("F19 critical instrument tests must pass before dispatch")
        test_gate = f18.read(root / "instrument_tests.json")
        if test_gate["status"] != "PASS" or test_gate["test_sha256"] != f18.file_hash(
            ROOT / "tests/training/test_stage_f19_diagnostics.py"
        ):
            raise ValueError("F19 instrument test identity changed")
    if mode in ("pilot", "all"):
        with timed_phase(root, "pilot"):
            result = pilot(root, specs)
        checkpoint(root, "G2", result["status"], "pilot.json", "trace and continuation")
        print(json.dumps({"pilot": result["status"]}), flush=True)
    if mode in ("trace", "continuation", "all"):
        if not (root / "pilot.json").exists() or f18.read(root / "pilot.json")["status"] != "PASS":
            raise ValueError("F19 pilot must pass before dispatch")
    if mode in ("trace", "all"):
        with timed_phase(root, "trace"):
            progress = dispatch(root, specs, manifest, workers, True)
        checkpoint(root, "G3_trace", progress["status"], "trace_progress.json", "continuation")
        print(json.dumps(progress), flush=True)
    if mode in ("continuation", "all"):
        with timed_phase(root, "continuation"):
            progress = dispatch(root, specs, manifest, workers, False)
        checkpoint(
            root, "G3_continuation", progress["status"], "continuation_progress.json", "summarize"
        )
        print(json.dumps(progress), flush=True)
    if mode in ("summarize", "all"):
        with timed_phase(root, "summarize"):
            result = summarize(root, specs)
        manifest["execution_status"] = result["execution_status"]
        manifest["evidence_status"] = result["evidence_status"]
        if result["execution_status"] == "COMPLETE" and not manifest.get("completed_at"):
            manifest["completed_at"] = time.time()
        manifest["training_authorized"] = False
        f18.write(root / "manifest.json", manifest)
        checkpoint(root, "G3", result["execution_status"], "summary.json", "G4 verification")
        print(
            json.dumps(
                {
                    k: result[k]
                    for k in ("execution_status", "evidence_status", "training_authorized")
                }
            ),
            flush=True,
        )
        return 0 if result["execution_status"] == "COMPLETE" else 2
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("preflight", "pilot", "continuation", "trace", "summarize", "all"),
        default="all",
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--run-dir", type=Path, default=OUT)
    args = parser.parse_args()
    if not 1 <= args.workers <= 4:
        raise ValueError("workers must be 1..4")
    root = args.run_dir.resolve()
    validate_output_root(root)
    try:
        return run_modes(root, args.mode, args.workers)
    except Exception as exc:
        failure = {
            "execution_status": "INVALID",
            "evidence_status": "INSUFFICIENT",
            "training_authorized": False,
            "error": f"{type(exc).__name__}: {exc}",
            "at": time.time(),
        }
        f18.write(root / "failure.json", failure)
        f18.write(root / "summary.json", failure)
        path = root / "manifest.json"
        if path.exists():
            manifest = f18.read(path)
            manifest["execution_status"] = "INVALID"
            f18.write(path, manifest)
        print(json.dumps(failure), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
