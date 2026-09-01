"""Validate the Stage F.7 candidate before any PPO process is started.

This is deliberately a read-only preflight.  It reconstructs public states
from the frozen Stage F.6 source archive, compares the optimized candidate to
the audited F.6 R2/R3/R4 columns, and checks the D0-initialized policy pair.
It never calls an optimizer update and never writes a checkpoint.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.core.replay import state_hash
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.observation import validate_policy_observation
from puerto_rico.rl.observation_v3_candidate import (
    RELATIONAL_GROUPS,
    V2_INPUT_DIMENSION,
    V3_CANDIDATE_INPUT_DIMENSION,
    build_candidate_relational_features,
    encode_candidate_observation,
    encode_candidate_observations,
)
from puerto_rico.rl.observation_v3_prototype import build_feature_vector
from puerto_rico.rl.ppo import (
    PPOConfig,
    encode_policy_observation,
    require_torch,
)
from puerto_rico.rl.stage_f3 import public_observation_digest, state_for_record
from puerto_rico.rl.stage_f6 import group_feature_indices
from puerto_rico.rl.stage_f7 import (
    load_d0_into_arms,
    make_f7_contract,
    validate_f7_contract,
    verify_f7_frozen_opponents,
)

ROOT = Path(__file__).resolve().parents[1]
F5_RECORDS = ROOT / "runs/strategy_diagnostics/stage_f5/divergence_library/records.json"
F6_DATASET = ROOT / "runs/strategy_diagnostics/stage_f6/frozen_dataset"
PARENT_CHECKPOINT = ROOT / (
    "runs/ppo_baseline/stage_d_curriculum/phase3/"
    "resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt"
)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_ppo_config(path: Path) -> PPOConfig:
    payload = _load_json(path)
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def _reset_observation(record: Mapping[str, Any]) -> tuple[PuertoRicoEnv, dict[str, Any]]:
    state = state_for_record(record)
    if state.pending_decision is None:
        raise RuntimeError(f"record {record['state_id']} has no pending decision")
    env = PuertoRicoEnv()
    env.state = state
    env.terminated = False
    env.truncated = False
    env._micro = None
    actor = int(record["actor"])
    if state.pending_decision.actor != actor:
        raise RuntimeError(f"record {record['state_id']} actor mismatch")
    observation = env.observe(actor)
    validate_policy_observation(observation)
    if public_observation_digest(observation) != str(record["observation_digest"]):
        raise RuntimeError(f"record {record['state_id']} public digest mismatch")
    return env, observation


def _active_python_pids() -> list[int]:
    if os.name == "nt":
        output = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV", "/NH"],
            text=True,
            stderr=subprocess.STDOUT,
        )
        result: list[int] = []
        for line in output.splitlines():
            fields = [item.strip('"') for item in line.split('","')]
            if len(fields) >= 2 and fields[0].lower() == "python.exe":
                try:
                    result.append(int(fields[1]))
                except ValueError:
                    pass
        return sorted(result)
    output = subprocess.check_output(["ps", "-eo", "pid=,comm="], text=True)
    return sorted(
        int(fields[0])
        for line in output.splitlines()
        if (fields := line.split()) and len(fields) >= 2 and fields[1] in {"python", "python3"}
    )


def _median_microseconds(function: Any, repeats: int = 101) -> float:
    for _ in range(11):
        function()
    samples = []
    for _ in range(repeats):
        started = time.perf_counter_ns()
        function()
        samples.append((time.perf_counter_ns() - started) / 1_000.0)
    return float(np.median(np.asarray(samples, dtype=np.float64)))


def _initial_equivalence(
    observations: Sequence[Mapping[str, Any]], config: PPOConfig
) -> dict[str, Any]:
    torch = require_torch()
    v2_model, _v2_optimizer, v3_model, _v3_optimizer, _payload = load_d0_into_arms(
        PARENT_CHECKPOINT, config
    )
    v2_model.eval()
    v3_model.eval()
    max_logit = 0.0
    max_value = 0.0
    max_probability = 0.0
    argmax_mismatches = 0
    for start in range(0, len(observations), 64):
        batch = tuple(observations[start : start + 64])
        v2_encoded = np.stack([encode_policy_observation(item) for item in batch])
        v3_encoded = encode_candidate_observations(batch)
        masks = np.stack([np.asarray(item["action_mask"], dtype=np.bool_) for item in batch])
        v2_input = torch.as_tensor(v2_encoded, dtype=torch.float32, device=config.device)
        v3_input = torch.as_tensor(v3_encoded, dtype=torch.float32, device=config.device)
        mask = torch.as_tensor(masks, dtype=torch.bool, device=config.device)
        with torch.inference_mode():
            v2_logits, v2_values = v2_model(v2_input)
            v3_logits, v3_values = v3_model(v3_input)
            v2_masked = torch.where(mask, v2_logits, torch.full_like(v2_logits, -1.0e9))
            v3_masked = torch.where(mask, v3_logits, torch.full_like(v3_logits, -1.0e9))
            v2_probabilities = torch.softmax(v2_masked, dim=-1)
            v3_probabilities = torch.softmax(v3_masked, dim=-1)
        max_logit = max(max_logit, float(torch.max(torch.abs(v2_logits - v3_logits)).item()))
        max_value = max(max_value, float(torch.max(torch.abs(v2_values - v3_values)).item()))
        max_probability = max(
            max_probability,
            float(torch.max(torch.abs(v2_probabilities - v3_probabilities)).item()),
        )
        argmax_mismatches += int(
            torch.count_nonzero(v2_probabilities.argmax(dim=-1) != v3_probabilities.argmax(dim=-1))
        )
    return {
        "states": len(observations),
        "logits_max_abs_delta": max_logit,
        "value_max_abs_delta": max_value,
        "masked_probability_max_abs_delta": max_probability,
        "deterministic_argmax_mismatches": argmax_mismatches,
        "logits": "PASS" if max_logit == 0.0 else "FAIL",
        "value": "PASS" if max_value == 0.0 else "FAIL",
        "masked_probabilities": "PASS" if max_probability == 0.0 else "FAIL",
        "deterministic_actions": "PASS" if argmax_mismatches == 0 else "FAIL",
        "status": (
            "PASS"
            if (
                max_logit == 0.0
                and max_value == 0.0
                and max_probability == 0.0
                and argmax_mismatches == 0
            )
            else "FAIL"
        ),
    }


def _performance(observations: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    sample = tuple(observations[:4])
    prototype = _median_microseconds(
        lambda: build_feature_vector(sample[0], groups=RELATIONAL_GROUPS)
    )
    optimized_scalar = _median_microseconds(
        lambda: build_candidate_relational_features(sample[0], validate=False)
    )
    v2_single = _median_microseconds(lambda: encode_policy_observation(sample[0]))
    v2_batch = _median_microseconds(
        lambda: np.stack([encode_policy_observation(item) for item in sample])
    )
    v3_single = _median_microseconds(
        lambda: encode_candidate_observation(sample[0], validate=False)
    )
    v3_batch = _median_microseconds(lambda: encode_candidate_observations(sample, validate=False))
    ratio = v3_batch / max(v2_batch, 1.0e-9)
    return {
        "benchmark_batch_size": len(sample),
        "prototype_relational_cost_us": prototype,
        "optimized_relational_cost_us": optimized_scalar,
        "v2_observation_cost_us": v2_single,
        "v3_observation_cost_us": v3_single,
        "v2_batch_cost_us_total": v2_batch,
        "v3_batch_cost_us_total": v3_batch,
        "v2_batch_cost_us_per_decision": v2_batch / len(sample),
        "v3_batch_cost_us_per_decision": v3_batch / len(sample),
        "relative_overhead": ratio - 1.0,
        "batch_ratio": ratio,
        "performance_gate": "PASS" if ratio <= 2.0 else "FAIL",
    }


def run(limit: int | None) -> dict[str, Any]:
    source_config = _load_json(ROOT / "configs/ppo_stage_f4_targeted_mixed_table.json")
    contract = make_f7_contract(source_config)
    contract_check = validate_f7_contract(contract)
    frozen_check = verify_f7_frozen_opponents(contract, ROOT)
    records = _load_json(F5_RECORDS)
    if not isinstance(records, list):
        raise RuntimeError("F5 records archive is not a list")
    metadata = _load_json(F6_DATASET / "record_index.json")
    frozen_relational = np.load(F6_DATASET / "relational_v3.npy", mmap_mode="r")
    selected_indices = tuple(
        index for group in RELATIONAL_GROUPS for index in group_feature_indices()[group]
    )
    row_by_state = {
        str(item["state_id"]): int(item["row_index"])
        for item in metadata
        if isinstance(item, Mapping)
    }
    selected_records = records if limit is None else records[:limit]
    equivalence_failures: list[dict[str, Any]] = []
    digest_failures: list[str] = []
    observations_for_initial_gate: list[dict[str, Any]] = []
    replay_hashes: list[str] = []
    started = time.perf_counter()
    for index, record in enumerate(selected_records):
        env, observation = _reset_observation(record)
        if len(observations_for_initial_gate) < 1_000:
            observations_for_initial_gate.append(observation)
        if public_observation_digest(observation) != str(record["observation_digest"]):
            digest_failures.append(str(record["state_id"]))
        actual = build_candidate_relational_features(observation)
        row_index = row_by_state.get(str(record["state_id"]), index)
        expected = np.asarray(frozen_relational[row_index, selected_indices], dtype=np.float32)
        if not np.array_equal(actual, expected):
            equivalence_failures.append(
                {
                    "state_id": str(record["state_id"]),
                    "max_abs_delta": float(np.max(np.abs(actual - expected))),
                }
            )
        if env.state is not None:
            replay_hashes.append(state_hash(env.state))
    if not observations_for_initial_gate:
        raise RuntimeError("no observations available for initial equivalence")
    config = _load_ppo_config(ROOT / "configs/ppo_stage_c.json")
    initial = _initial_equivalence(observations_for_initial_gate, config)
    seat_rotation_failures = 0
    for record in selected_records[: min(len(selected_records), 64)]:
        env, _observation = _reset_observation(record)
        for seat in range(4):
            candidate = encode_candidate_observation(env.observe(seat))
            if (
                candidate.shape != (V3_CANDIDATE_INPUT_DIMENSION,)
                or not np.isfinite(candidate).all()
            ):
                seat_rotation_failures += 1
    performance = _performance(observations_for_initial_gate)
    return {
        "protocol": "stage_f7_preflight_v1",
        "records_requested": len(selected_records),
        "records_available": len(records),
        "frozen_dataset_records": int(frozen_relational.shape[0]),
        "semantic_equivalence": {
            "groups": list(RELATIONAL_GROUPS),
            "candidate_dimensions": V3_CANDIDATE_INPUT_DIMENSION,
            "v2_dimensions": V2_INPUT_DIMENSION,
            "failures": equivalence_failures,
            "checked": len(selected_records),
            "status": "PASS" if not equivalence_failures else "FAIL",
        },
        "public_digest_replay": {
            "failures": digest_failures,
            "unique_state_hashes": len(set(replay_hashes)),
            "status": "PASS" if not digest_failures else "FAIL",
        },
        "seat_rotation": {
            "states": min(len(selected_records), 64),
            "viewers_per_state": 4,
            "failures": seat_rotation_failures,
            "status": "PASS" if seat_rotation_failures == 0 else "FAIL",
        },
        "initial_equivalence": initial,
        "performance": performance,
        "contract": contract_check,
        "frozen_opponents": frozen_check,
        "active_python_pids": _active_python_pids(),
        "elapsed_seconds": time.perf_counter() - started,
        "status": (
            "PASS"
            if contract_check["status"] == "PASS"
            and frozen_check["status"] == "PASS"
            and not equivalence_failures
            and not digest_failures
            and seat_rotation_failures == 0
            and initial["status"] == "PASS"
            and performance["performance_gate"] == "PASS"
            else "FAIL"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        raise SystemExit("--limit must be positive")
    result = run(args.limit)
    output = args.output or (
        ROOT / "runs/ppo_baseline/stage_f7_v2_v3_ablation/preflight/summary.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
