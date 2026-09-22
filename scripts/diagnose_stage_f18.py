"""F18 frozen plantation-position and downstream-value diagnostics; no training."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
import random
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import diagnose_stage_f17 as f17  # noqa: E402
from puerto_rico.core.catalog import BUILDING_CATALOG  # noqa: E402
from puerto_rico.core.enums import EventType  # noqa: E402
from puerto_rico.core.replay import action_to_dict, state_hash  # noqa: E402
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402
from puerto_rico.rl.expert_v4 import expert_pool_v4_manifest  # noqa: E402
from puerto_rico.rl.ppo import require_torch  # noqa: E402
from puerto_rico.rl.stage_f3 import (  # noqa: E402
    policy_for_label,
    public_observation_digest,
    state_for_record,
    terminal_result,
)
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402

OUT = ROOT / "runs/strategy_diagnostics/stage_f18"
OLD = ROOT / "runs/strategy_diagnostics/stage_f17"
MODELS = f17.CONTROLLED_MODELS
ECOLOGIES = ("M2_SSS", "M3_D0_3", "M9_S_OLD_QB_HHE", "M10_S_NEW_QB_HHE", "M11_S_OLD_SLD_HHE")
VERSION = "f18-plantation-diagnostic-v1"
SEED_BASE = 5_000_000_000
CF_SEEDS = tuple(SEED_BASE + 100_000 + i for i in range(16))
_MODEL_CACHE: dict[str, Any] = {}
_JOB_DEADLINE = math.inf


def check_deadline() -> None:
    if time.time() >= _JOB_DEADLINE:
        raise TimeoutError("F18 work-unit wall-clock limit")


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    os.replace(temp, path)


def models() -> dict[str, Any]:
    if not _MODEL_CACHE:
        torch = require_torch()
        torch.set_num_threads(1)
        _MODEL_CACHE.update(f17._load_models())

        for policy in _MODEL_CACHE.values():
            policy.model.eval()
            policy.model.requires_grad_(False)
    return _MODEL_CACHE


def env_for(record: Mapping[str, Any]) -> PuertoRicoEnv:
    state = state_for_record(record)
    env = PuertoRicoEnv(config=state.config)
    env.state = state
    expected = record.get("public_digest", record.get("observation_digest"))
    if expected and public_observation_digest(env.observe(int(record["actor"]))) != expected:
        raise ValueError("reconstructed public state differs")
    return env


def choices(env: PuertoRicoEnv, actor: int) -> dict[str, int]:
    """One representative legal action per crop; quarry/optional actions are separate."""
    mask = env.action_mask(actor)
    result: dict[str, int] = {}
    for i, crop in enumerate(env.state.face_up_plantations):
        if mask[17 + i]:
            result.setdefault(crop.value, 17 + i)
    return result


def action_label(env: PuertoRicoEnv, action: int) -> str:
    if 17 <= action <= 21:
        return env.state.face_up_plantations[action - 17].value
    return {16: "quarry", 112: "pass", 113: "hacienda", 123: "hospice"}.get(
        action, f"action_{action}"
    )


def crop_probabilities(env: PuertoRicoEnv, probs: Sequence[float]) -> dict[str, float]:
    output: dict[str, float] = defaultdict(float)
    for i, crop in enumerate(env.state.face_up_plantations):
        output[crop.value] += float(probs[17 + i])
    return dict(output)


def strata(env: PuertoRicoEnv, actor: int) -> dict[str, Any]:
    p = env.state.players[actor]
    return {
        "round_bucket": "early"
        if env.state.round_index <= 3
        else "mid"
        if env.state.round_index <= 6
        else "late",
        "production_buildings": sorted(
            b.kind.value for b in p.buildings if BUILDING_CATALOG[b.kind].is_production
        ),
        "staffing": sum(b.colonists for b in p.buildings),
        "island": sorted(t.kind.value for t in p.plantations),
    }


def snapshot(env: PuertoRicoEnv, actor: int) -> dict[str, Any]:
    features = f17.f16._public_features(env.state, actor)[0]
    if f17._public_info_violations(features):
        raise ValueError("forbidden public field")
    return {"round": env.state.round_index, "public_features": features}


def outputs(env: PuertoRicoEnv, actor: int) -> dict[str, Any]:
    obs, mask = env.observe(actor), env.action_mask(actor)
    result = {}
    for name, policy in models().items():
        _, value, probabilities = policy.outputs(obs, mask)
        action = int(np.argmax(probabilities))
        if not mask[action]:
            raise ValueError("illegal frozen action")
        result[name] = {
            "action": action,
            "label": action_label(env, action),
            "value": value,
            "crop_probabilities": crop_probabilities(env, probabilities),
        }
    return result


def permutations_for(market: Sequence[Any]) -> list[tuple[Any, ...]]:
    return sorted(set(itertools.permutations(market)), key=lambda seq: tuple(str(x) for x in seq))


def permutation_record(record: Mapping[str, Any]) -> dict[str, Any]:
    env = env_for(record)
    actor = int(record.get("actor", record.get("learner_seat")))
    if len(choices(env, actor)) < 2:
        return {"state_id": record["state_id"], "eligible": False}
    original = list(env.state.face_up_plantations)
    original_hash = state_hash(env.state)
    base = outputs(env, actor)
    variants = permutations_for(original)
    observations, masks = [], []
    for variant in variants:
        check_deadline()
        env.state.face_up_plantations[:] = variant
        observations.append(env.observe(actor))
        masks.append(env.action_mask(actor))
    results: dict[str, Any] = {}
    torch = require_torch()
    for name, policy in models().items():
        inputs = np.stack([policy.encode(obs) for obs in observations])
        with torch.inference_mode():
            logits, values = policy.model(torch.as_tensor(inputs, device=policy.device))
            masked = torch.where(
                torch.as_tensor(np.asarray(masks), device=policy.device), logits, -1e9
            )
            probs = torch.softmax(masked, dim=-1).cpu().numpy()
            vals = values.cpu().numpy()
        if not np.isfinite(probs).all() or not np.isfinite(vals).all():
            raise FloatingPointError("nonfinite permutation output")
        rows = []
        for i, variant in enumerate(variants):
            env.state.face_up_plantations[:] = variant
            top = int(np.argmax(probs[i]))
            if not masks[i][top]:
                raise ValueError("illegal permutation action")
            rows.append(
                {
                    "market": [c.value for c in variant],
                    "action": top,
                    "label": action_label(env, top),
                    "value": float(vals[i]),
                    "crop_probabilities": crop_probabilities(env, probs[i]),
                }
            )
        results[name] = {
            "baseline": base[name],
            "variants": rows,
            "semantic_switch_rate": sum(r["label"] != base[name]["label"] for r in rows)
            / len(rows),
        }
        identity = next(r for r in rows if r["market"] == [c.value for c in original])
        if abs(identity["value"] - base[name]["value"]) > 1e-5 or any(
            abs(identity["crop_probabilities"][c] - p) > 1e-5
            for c, p in base[name]["crop_probabilities"].items()
        ):
            raise ValueError("batched identity permutation changed frozen function")
    env.state.face_up_plantations[:] = original
    if state_hash(env.state) != original_hash:
        raise ValueError("market restoration changed state")
    return {
        "state_id": record["state_id"],
        "seed": record["seed"],
        "eligible": True,
        "strata": strata(env, actor),
        "permutations": len(variants),
        "models": results,
    }


def policies_for(
    labels: Sequence[str], seed: int, seat: int, continuation: str = "D0"
) -> list[Any]:
    return [
        policy_for_label(
            continuation if i == seat else label,
            seed=seed,
            permutation_index=seat,
            seat=i,
            learner_id="D0",
            model_policies=models(),
        )
        for i, label in enumerate(labels)
    ]


def assignment(ecology: str, focal: int, seed_index: int) -> list[str]:
    opponents = F4_PROTOCOL_TEMPLATES[ecology][1:]
    rotations = list(dict.fromkeys(itertools.permutations(opponents)))
    other = iter(rotations[seed_index % len(rotations)])
    return ["D0" if i == focal else next(other) for i in range(4)]


def collect_episode(spec: Mapping[str, Any]) -> dict[str, Any]:
    ecology, seed, seat = str(spec["ecology"]), int(spec["seed"]), int(spec["seat"])
    labels = assignment(ecology, seat, int(spec["seed_index"]))
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    policies = policies_for(labels, seed, seat)
    rows = []
    decisions = 0
    while not env.done:
        check_deadline()
        actor = int(env.agent_selection)
        if (
            actor == seat
            and env._micro is None
            and env.state.phase.value == "settler"
            and len(choices(env, actor)) >= 2
        ):
            row = {
                "state_id": f"{ecology}:{seed}:{seat}:{len(env.state.semantic_actions)}",
                "seed": seed,
                "actor": actor,
                "learner_seat": seat,
                "ecology": ecology,
                "labels": labels,
                "prefix_actions": [action_to_dict(a) for a in env.state.semantic_actions],
                "public_digest": public_observation_digest(env.observe(actor)),
                "strata": strata(env, actor),
                "choices": choices(env, actor),
                "models": outputs(env, actor),
            }
            rows.append(row)
        action = policies[actor].act(
            env.observe(actor), env.state.pending_decision, env.action_mask(actor)
        )
        env.step(action)
        decisions += 1
        if decisions > 20_000:
            raise RuntimeError("episode decision limit")
    return {
        "ecology": ecology,
        "seed": seed,
        "seat": seat,
        "labels": labels,
        "rows": rows,
        "decisions": decisions,
        "terminal": terminal_result(env, seat),
    }


def stratified_sample(rows: Sequence[Mapping[str, Any]], count: int, seed: int) -> list[Any]:
    """Marginal balancing, with original-game diversity ahead of other strata."""
    rng = random.Random(seed)
    pool = sorted(rows, key=lambda r: r["state_id"])
    rng.shuffle(pool)
    seen: set[str] = set()
    selected: list[Any] = []
    counts: Counter[Any] = Counter()

    def keys(row: Mapping[str, Any]) -> tuple[Any, ...]:
        return (
            ("seed", row["seed"]),
            ("seat", row["actor"]),
            ("period", row["strata"]["round_bucket"]),
            ("crop", row["models"]["VANILLA"]["label"]),
        )

    while len(selected) < min(count, len(pool)):
        available = [r for r in pool if r["state_id"] not in seen]
        chosen = min(
            available, key=lambda r: (counts[keys(r)[0]], sum(counts[k] for k in keys(r)[1:]))
        )
        selected.append(chosen)
        seen.add(chosen["state_id"])
        counts.update(keys(chosen))
    return selected


def metrics_step(
    env: PuertoRicoEnv, action: int, focal: int, totals: dict[str, float], phases: set[str]
) -> None:
    """Read real action deltas; Factory income is a residual, not a presence proxy."""
    before = env.state.players[focal].doubloons
    start = len(env.state.events)
    phases.add(env.state.phase.value)
    env.step(action)
    produced = False
    trade_income = 0
    for event in env.state.events[start:]:
        if event.event_type is EventType.ROLE_CHOSEN:
            phases.add(event.role.value)
        if getattr(event, "player", None) != focal:
            continue
        if event.event_type is EventType.GOODS_PRODUCED:
            produced = True
            totals["production"] += sum(q for _, q in event.goods)
        elif event.event_type is EventType.GOOD_SOLD:
            trade_income += int(event.doubloons)
            totals["trade_income"] += int(event.doubloons)
            totals["sold"] += 1
        elif event.event_type is EventType.GOODS_SHIPPED:
            totals["shipping_vp"] += int(event.victory_points)
            totals["shipped"] += int(event.quantity)
    if produced:
        factory = env.state.players[focal].doubloons - before - trade_income
        if factory < 0:
            raise ValueError("unexpected negative production cash delta")
        totals["factory_income"] += factory


def window(
    env: PuertoRicoEnv, actor: int, totals: Mapping[str, float], phases: set[str]
) -> dict[str, Any]:
    return {
        "available": True,
        "snapshot": snapshot(env, actor),
        "metrics": dict(totals),
        "phases": sorted(phases),
    }


def capture_boundaries(
    env: PuertoRicoEnv,
    actor: int,
    start_round: int,
    totals: Mapping[str, float],
    phases: set[str],
    windows: dict[str, Any],
) -> None:
    """Terminal is emitted at round end without incrementing round_index."""
    round_now = env.state.round_index
    if (round_now > start_round or env.done) and "current_round_end" not in windows:
        windows["current_round_end"] = window(env, actor, totals, phases)
    if (
        round_now >= start_round + 3 or (env.done and round_now >= start_round + 2)
    ) and "two_full_rounds" not in windows:
        windows["two_full_rounds"] = window(env, actor, totals, phases)


def continuation(
    record: Mapping[str, Any], crop: str, cf_seed: int, focal_policy: str
) -> dict[str, Any]:
    env = env_for(record)
    actor = int(record["actor"])
    start_round = env.state.round_index
    deck_before = list(env.state.plantation_deck)
    env.state.rng = random.Random(cf_seed)
    if env.state.plantation_deck != deck_before:
        raise ValueError("future RNG changed existing hidden deck")
    policies = policies_for(record["labels"], int(record["seed"]), actor, focal_policy)
    totals = {
        k: 0.0
        for k in ("production", "trade_income", "shipping_vp", "factory_income", "sold", "shipped")
    }
    phases: set[str] = set()
    metrics_step(env, choices(env, actor)[crop], actor, totals, phases)
    windows = {"immediate": window(env, actor, totals, phases)}
    decisions = 0
    while True:
        check_deadline()
        capture_boundaries(env, actor, start_round, totals, phases, windows)
        if env.done:
            break
        current = env.agent_selection
        action = policies[current].act(
            env.observe(current), env.state.pending_decision, env.action_mask(current)
        )
        metrics_step(env, action, actor, totals, phases)
        decisions += 1
        if decisions > 20_000:
            raise RuntimeError("continuation decision limit")
    for name in ("current_round_end", "two_full_rounds"):
        windows.setdefault(name, {"available": False, "reason": "terminal_before_boundary"})
    windows["terminal"] = window(env, actor, totals, phases)
    return {
        "state_id": record["state_id"],
        "seed": record["seed"],
        "actor": actor,
        "ecology": record["ecology"],
        "crop": crop,
        "cf_seed": cf_seed,
        "focal_policy": focal_policy,
        "windows": windows,
        "terminal": terminal_result(env, actor),
        "terminal_digest": state_hash(env.state),
        "decisions": decisions,
    }


def cf_record(spec: Mapping[str, Any]) -> dict[str, Any]:
    record = spec["record"]
    rows = [
        continuation(record, crop, seed, spec["focal_policy"])
        for crop in sorted(record["choices"])
        for seed in CF_SEEDS
    ]
    return {"record": record, "focal_policy": spec["focal_policy"], "rows": rows}


def clustered_ci(pairs: Sequence[tuple[int, float]], reps: int = 2000) -> dict[str, Any]:
    groups: dict[int, list[float]] = defaultdict(list)
    for seed, value in pairs:
        groups[int(seed)].append(float(value))
    means = np.asarray([np.mean(v) for _, v in sorted(groups.items())], dtype=float)
    if not len(means):
        return {"n_original_seeds": 0, "mean": None, "ci95": None}
    boot = (
        np.random.default_rng(18018)
        .choice(means, size=(reps, len(means)), replace=True)
        .mean(axis=1)
    )
    return {
        "n_original_seeds": len(means),
        "n_states": len(pairs),
        "mean": float(means.mean()),
        "ci95": [float(x) for x in np.percentile(boot, [2.5, 97.5])],
        "inference_valid": len(means) >= 12,
    }


def best_labels(values: Mapping[str, float], tolerance: float = 1e-9) -> list[str]:
    if not values:
        return []
    best = max(values.values())
    return sorted(
        k for k, v in values.items() if math.isclose(v, best, abs_tol=tolerance, rel_tol=0)
    )


def worker(kind: str, payload: Any, hard_deadline: float = math.inf) -> Any:
    global _JOB_DEADLINE
    _JOB_DEADLINE = min(time.time() + 900, hard_deadline)
    before = {name: f17._model_digest(p) for name, p in models().items()}
    torch = require_torch()
    original_step = torch.optim.Adam.step

    def forbidden_step(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("F18 forbids optimizer steps")

    torch.optim.Adam.step = forbidden_step
    try:
        if kind == "collect":
            result = collect_episode(payload)
        elif kind == "permutation":
            result = [permutation_record(r) for r in payload]
        elif kind == "continuation":
            result = cf_record(payload)
        else:
            raise ValueError(kind)
    finally:
        torch.optim.Adam.step = original_step
    if before != {name: f17._model_digest(p) for name, p in models().items()}:
        raise RuntimeError("model parameters mutated")
    return result


def shard_path(root: Path, kind: str, key: str) -> Path:
    return root / kind / (hashlib.sha256(key.encode()).hexdigest()[:24] + ".json")


def dispatch(
    root: Path, kind: str, jobs: Sequence[tuple[str, Any]], workers: int, deadline: float
) -> dict[str, Any]:
    pending = []
    for key, payload in jobs:
        path = shard_path(root, kind, key)
        expected = digest(payload)
        if path.exists():
            saved = read(path)
            if saved["input_digest"] != expected or saved["key"] != key:
                raise ValueError(f"shard input mismatch: {path}")
        else:
            pending.append((key, payload, path, expected))
    initial = len(pending)
    active: dict[Any, Any] = {}
    iterator = iter(pending)
    done_count = len(jobs) - initial
    with ProcessPoolExecutor(max_workers=workers) as pool:
        exhausted = False
        while active or not exhausted:
            while len(active) < workers and not exhausted and time.time() < deadline:
                item = next(iterator, None)
                if item is None:
                    exhausted = True
                else:
                    key, payload, path, expected = item
                    active[pool.submit(worker, kind, payload, deadline + 2 * 3600)] = (
                        key,
                        path,
                        expected,
                        time.time(),
                    )
            if time.time() >= deadline:
                exhausted = True
            if not active:
                break
            completed, _ = wait(active, timeout=30, return_when=FIRST_COMPLETED)
            for future in completed:
                key, path, expected, started = active.pop(future)
                value = future.result()
                write(
                    path,
                    {
                        "key": key,
                        "input_digest": expected,
                        "seconds": time.time() - started,
                        "result": value,
                    },
                )
                done_count += 1
                print(
                    json.dumps(
                        {
                            "phase": kind,
                            "complete": done_count,
                            "total": len(jobs),
                            "seconds": round(time.time() - started, 2),
                        }
                    ),
                    flush=True,
                )
    result = {
        "total": len(jobs),
        "complete": done_count,
        "status": "PASS" if done_count == len(jobs) else "INCOMPLETE",
        "missing_keys": [key for key, _ in jobs if not shard_path(root, kind, key).exists()],
    }
    write(root / f"{kind}_progress.json", result)
    return result


def source_identity() -> dict[str, str]:
    paths = [
        Path(__file__),
        ROOT / "scripts/diagnose_stage_f16.py",
        ROOT / "scripts/diagnose_stage_f17.py",
    ]
    paths += sorted((ROOT / "src/puerto_rico").rglob("*.py"))
    return {str(p.relative_to(ROOT)): file_hash(p) for p in paths}


def seed_audit() -> dict[str, Any]:
    """Scan persisted literal seeds and source/config bounds before freezing new seeds."""
    planned = {SEED_BASE + e * 10_000 + i for e in range(5) for i in range(48)} | set(CF_SEEDS)
    pattern = r'"[^"\r\n]*seed[^"\r\n]*"\s*:\s*[0-9]+'
    proc = subprocess.Popen(
        [
            "rg",
            "--no-ignore",
            "--no-heading",
            "-o",
            "-i",
            pattern,
            "runs",
            "configs",
            "--glob",
            "*.json",
            "--glob",
            "*.jsonl",
            "--glob",
            "!**/stage_f18/**",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    maximum = 0
    collisions = []
    seen_files: set[str] = set()
    matches = 0
    for line in proc.stdout:
        match = re.search(r":\s*([0-9]+)\s*$", line)
        if match:
            n = int(match[1])
            maximum = max(maximum, n)
            matches += 1
            seen_files.add(line.split(':"')[0])
            if n in planned:
                collisions.append(line.strip())
    code = proc.wait()
    if code not in (0, 1):
        raise RuntimeError("historical seed scan failed")
    maximum_source = 0
    for folder in ("scripts", "configs", "src"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix not in (".py", ".json") or path.resolve() == Path(__file__).resolve():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                if "seed" in line.lower():
                    for token in re.findall(r"(?<![\w.])[0-9][0-9_]{3,}(?![\w.])", line):
                        n = int(token.replace("_", ""))
                        if n < 2**32:
                            maximum_source = max(maximum_source, n)
    if collisions or max(maximum, maximum_source) >= SEED_BASE:
        raise ValueError(
            f"namespace collision/bounds: {maximum=}, {maximum_source=}, {len(collisions)=}"
        )
    return {
        "status": "PASS",
        "literal_matches": matches,
        "files_scanned_with_matches": len(seen_files),
        "maximum_recorded_value": maximum,
        "maximum_source_value": maximum_source,
        "planned_game_seeds": {
            e: [SEED_BASE + i * 10_000 + j for j in range(48)] for i, e in enumerate(ECOLOGIES)
        },
        "continuation_seeds": list(CF_SEEDS),
        "no_hidden_deck_resampling": True,
    }


def preflight(root: Path) -> dict[str, Any]:
    hashes = f17._checkpoint_hashes()
    if any(x["status"] != "PASS" for x in hashes.values()):
        raise ValueError("protected checkpoint hash mismatch")
    historical = [
        OLD / "settler_states/rows.json",
        OLD / "counterfactuals/rows.json",
        OLD / "manifest.json",
    ]
    identity = {
        "version": VERSION,
        "sources": source_identity(),
        "checkpoints": hashes,
        "historical_hashes": {str(p.relative_to(ROOT)): file_hash(p) for p in historical},
        "opponents": {e: list(F4_PROTOCOL_TEMPLATES[e]) for e in ECOLOGIES},
        "expert_registry": expert_pool_v4_manifest(),
        "sample_target": 60,
        "sensitivity_target": 12,
        "sampling_seed": 18018,
        "bootstrap_replicates": 2000,
        "coverage": {"states": 50, "original_seeds": 12},
        "model_updates": 0,
    }
    path = root / "manifest.json"
    if path.exists():
        manifest = read(path)
        if manifest["identity"] != identity:
            raise ValueError("source/input identity changed; do not mix existing shards")
    else:
        manifest = {
            "identity": identity,
            "seed_audit": seed_audit(),
            "started_at": time.time(),
            "status": "PREFLIGHT_PASS",
            "champion": "D0",
            "observation": "V2",
        }
        write(path, manifest)
    return manifest


def collect(root: Path, workers: int, deadline: float) -> None:
    for upper in (24, 48):
        jobs = []
        for e_index, ecology in enumerate(ECOLOGIES):
            existing = [
                s
                for p in (root / "collect").glob("*.json")
                for s in read(p)["result"]["rows"]
                if s["ecology"] == ecology
            ]
            if upper == 48 and len(existing) >= 60:
                continue
            for index in range(upper):
                for seat in range(4):
                    seed = SEED_BASE + e_index * 10_000 + index
                    jobs.append(
                        (
                            f"{ecology}:{seed}:{seat}",
                            {"ecology": ecology, "seed": seed, "seed_index": index, "seat": seat},
                        )
                    )
        if jobs:
            dispatch(root, "collect", jobs, workers, deadline)
    rows = [r for p in sorted((root / "collect").glob("*.json")) for r in read(p)["result"]["rows"]]
    selected, sensitivity = [], []
    for index, ecology in enumerate(ECOLOGIES):
        subset = stratified_sample([r for r in rows if r["ecology"] == ecology], 60, 18018 + index)
        selected.extend(subset)
        sensitivity.extend(stratified_sample(subset, 12, 18118 + index))
    write(
        root / "selected.json",
        {
            "rows": selected,
            "sensitivity_ids": [r["state_id"] for r in sensitivity],
            "available": dict(Counter(r["ecology"] for r in rows)),
            "selected": dict(Counter(r["ecology"] for r in selected)),
        },
    )


def historical_audit(root: Path) -> None:
    old = read(OLD / "settler_states/rows.json")
    chosen = f17._primary_candidates(old, read(OLD / "policy/summary.json"), 300)["rows"]
    result = {
        "source_states": len(old),
        "f17_selected_states": len(chosen),
        "selection": "vanilla sugar only, lexicographic state_id head; not population estimate",
        "all_crop_counts": dict(Counter(f17._action_label(r, "VANILLA") for r in old)),
        "selected_crop_counts": dict(Counter(f17._action_label(r, "VANILLA") for r in chosen)),
    }
    old_rows = read(OLD / "counterfactuals/rows.json")
    lookup = {r["state_id"]: r for r in old}
    paired: dict[tuple[str, int], dict[str, Any]] = defaultdict(dict)
    for row in old_rows:
        paired[(row["state_id"], row["continuation_seed"])][row["branch"]] = row
    corrections = {}
    for branch in ("G1_action", "V2_action", "D0_action"):
        by_state: dict[str, list[float]] = defaultdict(list)
        for (sid, _), item in paired.items():
            if branch in item and "vanilla_action" in item:
                by_state[sid].append(
                    item[branch]["score_margin"] - item["vanilla_action"]["score_margin"]
                )
        corrections[branch] = clustered_ci(
            [(int(lookup[sid]["seed"]), float(np.mean(v))) for sid, v in by_state.items()]
        )
    result["corrected_original_game_cluster_ci"] = corrections
    result["interpretation"] = (
        "same restricted historical sample; corrected interval does not remove selection bias"
    )
    write(root / "historical_audit.json", result)


def summarize(root: Path) -> dict[str, Any]:
    permutations = [
        r
        for p in sorted((root / "permutation").glob("*.json"))
        for r in read(p)["result"]
        if r["eligible"]
    ]
    perm_summary = {}
    perm_strata: dict[str, Any] = {}
    position_crop_counts: dict[str, Any] = {}
    for model in MODELS:
        pairs = [(int(r["seed"]), r["models"][model]["semantic_switch_rate"]) for r in permutations]
        perm_summary[model] = clustered_ci(pairs)
        grouped: dict[str, Any] = defaultdict(list)
        positions, crops = Counter(), Counter()
        for r in permutations:
            s = r["strata"]
            keys = [
                "round:" + s["round_bucket"],
                "buildings:" + ",".join(s["production_buildings"]),
                "staffing:" + str(s["staffing"]),
                "island:" + ",".join(s["island"]),
            ]
            for k in keys:
                grouped[k].append((int(r["seed"]), r["models"][model]["semantic_switch_rate"]))
            for variant in r["models"][model]["variants"]:
                positions[str(variant["action"])] += 1
                crops[variant["label"]] += 1
        perm_strata[model] = {k: clustered_ci(v) for k, v in grouped.items()}
        position_crop_counts[model] = {
            "action_counts": dict(positions),
            "semantic_counts": dict(crops),
        }
    continuation_groups: dict[Any, Any] = defaultdict(list)
    coverage: dict[Any, Any] = defaultdict(lambda: {"states": set(), "seeds": set()})
    action_best = Counter()
    outcome_groups: dict[Any, Any] = defaultdict(list)
    effective: dict[Any, Any] = defaultdict(lambda: {"rows": 0, "unique_outcomes": set()})
    windows_coverage: Counter[Any] = Counter()
    for path in sorted((root / "continuation").glob("*.json")):
        data = read(path)["result"]
        record = data["record"]
        by_crop: dict[str, list[Any]] = defaultdict(list)
        for row in data["rows"]:
            by_crop[row["crop"]].append(row)
            eff = effective[(record["ecology"], data["focal_policy"])]
            eff["rows"] += 1
            eff["unique_outcomes"].add(
                (
                    record["state_id"],
                    row["crop"],
                    digest(
                        {
                            "terminal": row["terminal"],
                            "metrics": row["windows"]["terminal"]["metrics"],
                        }
                    ),
                )
            )
        for crop, crop_rows in by_crop.items():
            for w in ("immediate", "current_round_end", "two_full_rounds", "terminal"):
                valid = [r for r in crop_rows if r["windows"][w]["available"]]
                windows_coverage[(record["ecology"], data["focal_policy"], w)] += len(valid)
                for metric in ("production", "trade_income", "shipping_vp", "factory_income"):
                    if valid:
                        outcome_groups[
                            (record["ecology"], data["focal_policy"], crop, w, metric)
                        ].append(
                            (
                                record["seed"],
                                float(np.mean([r["windows"][w]["metrics"][metric] for r in valid])),
                            )
                        )
        for phase, metric in (
            ("craftsman", "production"),
            ("trader", "trade_income"),
            ("captain", "shipping_vp"),
        ):
            for row in data["rows"]:
                if phase in row["windows"]["terminal"]["phases"]:
                    group = coverage[(record["ecology"], data["focal_policy"], metric)]
                    group["states"].add(record["state_id"])
                    group["seeds"].add(record["seed"])
        values = {
            crop: float(np.mean([-r["terminal"]["rank"] for r in rows]))
            for crop, rows in by_crop.items()
        }
        best = best_labels(values)
        for model in MODELS:
            label = record["models"][model]["label"]
            action_best[
                (
                    data["focal_policy"],
                    model,
                    label in best if label in by_crop else "outside_crop_domain",
                )
            ] += 1
        baseline = record["models"]["VANILLA"]["label"]
        if baseline not in by_crop:
            continue
        for model in ("G1", "V2", "D0"):
            alternative = record["models"][model]["label"]
            if alternative not in by_crop:
                continue
            b = {r["cf_seed"]: r for r in by_crop[baseline]}
            a = {r["cf_seed"]: r for r in by_crop[alternative]}
            if a.keys() != b.keys():
                raise ValueError("incomplete paired continuation")
            for metric in ("rank", "score_margin"):
                direction = -1 if metric == "rank" else 1
                delta = float(
                    np.mean(
                        [
                            direction * (a[s]["terminal"][metric] - b[s]["terminal"][metric])
                            for s in a
                        ]
                    )
                )
                continuation_groups[
                    (record["ecology"], data["focal_policy"], model, metric)
                ].append((record["seed"], delta))
        for phase, metric in (
            ("craftsman", "production"),
            ("trader", "trade_income"),
            ("captain", "shipping_vp"),
        ):
            for row in data["rows"]:
                if phase in row["windows"]["terminal"]["phases"]:
                    group = coverage[(record["ecology"], data["focal_policy"], metric)]
                    group["states"].add(record["state_id"])
                    group["seeds"].add(record["seed"])
    comparisons = {"|".join(key): clustered_ci(pairs) for key, pairs in continuation_groups.items()}
    coverage_summary = {
        "|".join(key): {
            "states": len(v["states"]),
            "original_seeds": len(v["seeds"]),
            "sufficient": len(v["states"]) >= 50 and len(v["seeds"]) >= 12,
        }
        for key, v in coverage.items()
    }
    manifest = read(root / "manifest.json")
    unchanged = f17._checkpoint_hashes() == manifest["identity"]["checkpoints"]
    if not unchanged:
        raise ValueError("checkpoint mutation")
    expected_permutation = math.ceil(5079 / 20)
    selected = (
        read(root / "selected.json")
        if (root / "selected.json").exists()
        else {"rows": [], "sensitivity_ids": []}
    )
    expected_cf = len(selected["rows"]) + len(selected["sensitivity_ids"])
    completed_cf = len(list((root / "continuation").glob("*.json")))
    all_complete = (
        len(list((root / "permutation").glob("*.json"))) == expected_permutation
        and len(selected["rows"]) == 300
        and len(selected["sensitivity_ids"]) == 60
        and completed_cf == expected_cf
        and len(list((root / "collect").glob("*.json"))) >= 480
    )
    improved = {}
    for model in ("G1", "V2", "D0"):
        good = []
        for ecology in ECOLOGIES:
            primary = comparisons.get(f"{ecology}|D0|{model}|rank", {})
            sensitive = comparisons.get(f"{ecology}|StrategicHeuristicBot|{model}|rank", {})
            cov = all(
                coverage_summary.get(f"{ecology}|D0|{m}", {}).get("sufficient", False)
                for m in ("production", "trade_income", "shipping_vp")
            )
            if (
                primary.get("inference_valid")
                and primary["ci95"][0] > 0
                and sensitive.get("inference_valid")
                and sensitive.get("mean", -1) >= 0
                and cov
            ):
                good.append(ecology)
        improved[model] = good
    position = any(v.get("ci95") and v["ci95"][0] > 0.1 for v in perm_summary.values())
    enough = all(
        coverage_summary.get(f"{e}|D0|{m}", {}).get("sufficient", False)
        for e in ECOLOGIES
        for m in ("production", "trade_income", "shipping_vp")
    )
    route = "INSUFFICIENT_EVIDENCE"
    if all_complete and enough:
        if position and len(improved["G1"]) >= 2:
            route = "TARGETED_REPRESENTATION_INTERVENTION_DESIGN_ONLY"
        elif position:
            route = "POSITION_DEPENDENCE_WITHOUT_STABLE_VALUE_EVIDENCE"
        else:
            route = "CROSS_ROUND_ROLE_CHAIN_DIAGNOSTIC"
    result = {
        "protocol": VERSION,
        "status": "COMPLETE" if all_complete else "INCOMPLETE",
        "champion": "D0",
        "observation": "V2",
        "training": False,
        "promotion": False,
        "permutation_states": len(permutations),
        "position": perm_summary,
        "position_and_crop_counts": position_crop_counts,
        "permutation_strata": perm_strata,
        "outcomes_by_window": {"|".join(k): clustered_ci(v) for k, v in outcome_groups.items()},
        "window_coverage_rows": {"|".join(k): v for k, v in windows_coverage.items()},
        "effective_outcomes": {
            "|".join(k): {
                "rows": v["rows"],
                "distinct_state_crop_outcomes": len(v["unique_outcomes"]),
            }
            for k, v in effective.items()
        },
        "comparisons": comparisons,
        "coverage": coverage_summary,
        "improved_ecologies": improved,
        "best_action_agreement": {"|".join(map(str, k)): v for k, v in action_best.items()},
        "continuation_shards": completed_cf,
        "expected_continuation_shards": expected_cf,
        "protected_hashes_unchanged": unchanged,
        "next_route": route,
        "interpretation": "Frozen diagnostic, not formal holdout or proof of unique cause",
    }
    write(root / "summary.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("preflight", "collect", "permutation", "continuation", "summarize", "all"),
        default="all",
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--run-dir", type=Path, default=OUT)
    args = parser.parse_args()
    if not 1 <= args.workers <= 4:
        raise ValueError("workers must be 1..4")
    root = args.run_dir.resolve()
    manifest = preflight(root)
    deadline = manifest["started_at"] + 10 * 3600
    if args.mode in ("preflight", "all"):
        historical_audit(root)
        print(json.dumps({"preflight": "PASS", "deadline": deadline}), flush=True)
    if args.mode in ("collect", "all"):
        collect(root, args.workers, deadline)
    if args.mode in ("permutation", "all"):
        rows = read(OLD / "settler_states/rows.json")
        jobs = [(f"batch:{i // 20}", rows[i : i + 20]) for i in range(0, len(rows), 20)]
        dispatch(root, "permutation", jobs, args.workers, deadline)
    if args.mode in ("continuation", "all"):
        selected = read(root / "selected.json")
        ids = set(selected["sensitivity_ids"])
        jobs = [
            (f"{r['state_id']}:{policy}", {"record": r, "focal_policy": policy})
            for r in selected["rows"]
            for policy in ("D0", "StrategicHeuristicBot")
            if policy == "D0" or r["state_id"] in ids
        ]
        dispatch(root, "continuation", jobs, args.workers, deadline)
    if args.mode in ("summarize", "all"):
        result = summarize(root)
        print(
            json.dumps({k: result[k] for k in ("status", "next_route", "continuation_shards")}),
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
