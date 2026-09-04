"""Run Stage F.11 milestone/holdout evaluations and write an audit bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import HistoricalPolicyPool, sha256_file
from puerto_rico.rl.stage_f4 import validate_f4_sample_floors
from puerto_rico.rl.stage_f4_eval import F4_MILESTONE_PROTOCOLS, protocol_assignments
from puerto_rico.rl.stage_f10 import F10_SEED_STRIDE
from puerto_rico.rl.stage_f11 import (
    F11_MILESTONES,
    F11_PARENT_SHA256,
    F11_SEED_NAMESPACES,
    make_f11_contract,
    validate_f11_contract,
)
from puerto_rico.rl.stage_f11_eval import (
    fixed_prefix_diagnostics,
    make_model_payload,
    representation_gate,
    run_f11_protocols,
    summarize_f11_protocols,
)

RUN_ROOT = Path("runs/ppo_baseline/stage_f11_compact_ablation")
BASE_CONFIG = Path("configs/ppo_stage_c.json")


def _root() -> Path:
    return Path(__file__).resolve().parents[1]


def _absolute(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _frozen_payloads(root: Path) -> list[dict[str, str]]:
    source = _load_json(root / "configs" / "ppo_stage_f4_targeted_mixed_table.json")
    source["base_config"] = str(_absolute(root, str(source["base_config"])))
    source["starting_champion"]["checkpoint"] = str(
        _absolute(root, str(source["starting_champion"]["checkpoint"]))
    )
    for item in source["frozen_candidates"]:
        item["checkpoint"] = str(_absolute(root, str(item["checkpoint"])))
        item["config"] = str(_absolute(root, str(item["config"])))
    pool = HistoricalPolicyPool.from_stage_config(source)
    pool.assert_integrity()
    return [
        {
            "id": item.snapshot_id,
            "checkpoint": str(_absolute(root, item.checkpoint)),
            "config": str(_absolute(root, item.config)),
            "representation": "formal-v2",
        }
        for item in pool.snapshots
    ]


def _checkpoint(root: Path, arm: str, step: int) -> Path:
    prefix = {"A_V2": "A", "B_C11": "B_C11", "C_C9": "C_C9"}[arm]
    directory = {
        "A_V2": "arm_a_v2",
        "B_C11": "arm_b_c11",
        "C_C9": "arm_c_c9",
    }[arm]
    path = root / "runs" / "ppo_baseline" / "stage_f11_compact_ablation"
    path = path / directory / "checkpoints" / f"{prefix}_step_{step:09d}.pt"
    if not path.is_file():
        raise FileNotFoundError(f"missing F11 checkpoint: {path}")
    return path


def _parent(root: Path) -> Path:
    return _absolute(
        root,
        "runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt",
    )


def _seed_schedule(namespace: str, count: int) -> tuple[int, ...]:
    bounds = F11_SEED_NAMESPACES[namespace]
    if count <= 0 or count > int(bounds["count"]):
        raise ValueError(f"invalid F11 evaluation seed count {count}")
    return tuple(int(bounds["start"]) + index * F10_SEED_STRIDE for index in range(count))


def _schedule_manifest(protocols: tuple[str, ...], seeds: tuple[int, ...]) -> dict[str, Any]:
    assignments = {
        protocol: [list(item) for item in protocol_assignments(protocol)]
        for protocol in protocols
    }
    digest = (
        hashlib.sha256(
            json.dumps({"protocols": assignments, "seeds": list(seeds)}, sort_keys=True).encode()
        )
        .hexdigest()
        .upper()
    )
    return {
        "protocols": list(protocols),
        "seeds": list(seeds),
        "assignments": assignments,
        "schedule_digest": digest,
        "same_seed_index_seat_permutation_across_arms": True,
    }


def _write_pair(
    output: Path,
    *,
    pair_name: str,
    candidate: dict[str, str],
    baseline: dict[str, str],
    frozen: list[dict[str, str]],
    seeds: tuple[int, ...],
    protocols: tuple[str, ...],
    workers: int,
    bootstrap_replicates: int,
    bootstrap_seed: int,
) -> dict[str, Any]:
    started = time.perf_counter()
    print(
        "F11 evaluate "
        f"{pair_name}: protocols={len(protocols)} seeds={len(seeds)} workers={workers}",
        flush=True,
    )
    raw = run_f11_protocols(
        seeds=seeds,
        protocols=protocols,
        candidate_checkpoint=candidate["checkpoint"],
        candidate_representation=candidate["representation"],
        baseline_checkpoint=baseline["checkpoint"],
        baseline_representation=baseline["representation"],
        base_config=candidate["config"],
        frozen_payloads=frozen,
        workers=workers,
    )
    summary = summarize_f11_protocols(
        raw,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )
    pair_dir = output / pair_name
    write_json(pair_dir / "raw.json", raw)
    write_json(
        pair_dir / "summary.json",
        {
            "pair": pair_name,
            "candidate": candidate,
            "baseline": baseline,
            "seed_count": len(seeds),
            "protocol_count": len(protocols),
            "games_per_side": sum(len(item["candidate_rows"]) for item in raw.values()),
            "summary": summary,
            "elapsed_seconds": time.perf_counter() - started,
        },
    )
    print(
        f"F11 evaluate {pair_name} complete in {time.perf_counter() - started:.1f}s",
        flush=True,
    )
    return summary


def _arm_quality(root: Path, arm: str, *, formal: bool) -> dict[str, Any]:
    directory = (
        "arm_a_v2" if arm == "A_V2" else "arm_b_c11" if arm == "B_C11" else "arm_c_c9"
    )
    summary_path = (
        root / "runs" / "ppo_baseline" / "stage_f11_compact_ablation" / directory / "summary.json"
    )
    summary = _load_json(summary_path)
    share_check = validate_f4_sample_floors(
        summary.get("sample_shares", {}), require_target_deviation=False
    )
    recovery = summary.get("recovery", {})
    quality = {
        "health_pass": not any(int(value) for value in summary.get("health", {}).values()),
        "sample_pass": share_check["status"] == "PASS",
        "recovery_pass": isinstance(recovery, dict) and recovery.get("status") == "PASS",
        "determinism_pass": False,
        "sample_floor_check": share_check,
        "training_summary": summary,
    }
    det_path = (
        root
        / "runs"
        / "ppo_baseline"
        / "stage_f11_compact_ablation"
        / ("formal_determinism.json" if formal else "smoke_determinism.json")
    )
    if det_path.is_file():
        quality["determinism_pass"] = _load_json(det_path).get("status") == "PASS"
    return quality


def _milestone_accounting(root: Path, arm: str, step: int) -> dict[str, Any]:
    directory = (
        "arm_a_v2" if arm == "A_V2" else "arm_b_c11" if arm == "B_C11" else "arm_c_c9"
    )
    prefix = {"A_V2": "A", "B_C11": "B_C11", "C_C9": "C_C9"}[arm]
    path = (
        root
        / "runs"
        / "ppo_baseline"
        / "stage_f11_compact_ablation"
        / directory
        / "sample_accounting"
        / f"{prefix}_step_{step:09d}.json"
    )
    return _load_json(path)


def run_milestones(root: Path, config: Path, workers: int, seed_count: int) -> dict[str, Any]:
    output = root / "runs" / "ppo_baseline" / "stage_f11_compact_ablation"
    output = output / "evaluations" / "milestones"
    output.mkdir(parents=True, exist_ok=True)
    frozen = _frozen_payloads(root)
    parent = _parent(root)
    protocols = tuple(F4_MILESTONE_PROTOCOLS)
    seeds = _seed_schedule("F10_MILESTONE_PAIRED", seed_count)
    write_json(output / "schedule.json", _schedule_manifest(protocols, seeds))
    all_steps: dict[str, Any] = {}
    for step in F11_MILESTONES:
        a_path = _checkpoint(root, "A_V2", step)
        b_path = _checkpoint(root, "B_C11", step)
        c_path = _checkpoint(root, "C_C9", step)
        step_dir = output / f"step_{step:09d}"
        a = make_model_payload("A", a_path, config, "formal-v2")
        b = make_model_payload("B", b_path, config, "compact-c11")
        c = make_model_payload("C", c_path, config, "compact-c9")
        d0 = make_model_payload("D0", parent, config, "formal-v2")
        pairs = {
            "A_vs_D0": (a, d0),
            "C11_vs_V2": (b, a),
            "C9_vs_V2": (c, a),
            "C11_vs_C9": (b, c),
        }
        records: dict[str, Any] = {}
        for index, (name, (candidate, baseline)) in enumerate(pairs.items()):
            summary = _write_pair(
                step_dir,
                pair_name=name,
                candidate=candidate,
                baseline=baseline,
                frozen=frozen,
                seeds=seeds,
                protocols=protocols,
                workers=workers,
                bootstrap_replicates=100,
                bootstrap_seed=136_000_000 + index * 31 + step,
            )
            records[name] = summary
        b_quality = _arm_quality(root, "B_C11", formal=False)
        c_quality = _arm_quality(root, "C_C9", formal=False)
        b_gate = representation_gate(
            records["C11_vs_V2"],
            health_pass=bool(b_quality["health_pass"]),
            sample_pass=validate_f4_sample_floors(
                _milestone_accounting(root, "B_C11", step).get("sample_shares", {}),
                require_target_deviation=False,
            )["status"]
            == "PASS",
            recovery_pass=bool(b_quality["recovery_pass"]),
            determinism_pass=bool(b_quality["determinism_pass"]),
        )
        c_gate = representation_gate(
            records["C9_vs_V2"],
            health_pass=bool(c_quality["health_pass"]),
            sample_pass=bool(c_quality["sample_pass"]),
            recovery_pass=bool(c_quality["recovery_pass"]),
            determinism_pass=bool(c_quality["determinism_pass"]),
        )
        write_json(step_dir / "gates.json", {"B_C11": b_gate, "C_C9": c_gate})
        all_steps[str(step)] = {"pairs": records, "gates": {"B_C11": b_gate, "C_C9": c_gate}}
    write_json(output / "summary.json", all_steps)
    return all_steps


def _select_candidates(root: Path, milestone_results: Mapping[str, Any]) -> dict[str, Any]:
    selected: dict[str, Any] = {}
    for arm in ("B_C11", "C_C9"):
        eligible = []
        for raw_step, record in milestone_results.items():
            gate = record.get("gates", {}).get(arm, {})
            if gate.get("status") == "REPRESENTATION_PASS":
                eligible.append((int(raw_step), gate))
        if eligible:
            step = max(item[0] for item in eligible)
            selected[arm] = {
                "status": "SELECTED",
                "global_step": step,
                "checkpoint": str(_checkpoint(root, arm, step)),
                "checkpoint_sha256": sha256_file(_checkpoint(root, arm, step)),
                "gate": next(gate for value, gate in eligible if value == step),
            }
        else:
            selected[arm] = {
                "status": "NO_ELIGIBLE_MILESTONE",
                "reason": "no milestone satisfied the complete representation gate",
            }
    return selected


def run_formal(
    root: Path,
    config: Path,
    workers: int,
    seed_count: int,
    milestone_results: Mapping[str, Any],
) -> dict[str, Any]:
    output = (
        root
        / "runs"
        / "ppo_baseline"
        / "stage_f11_compact_ablation"
        / "evaluations"
        / "formal_holdout"
    )
    output.mkdir(parents=True, exist_ok=True)
    frozen = _frozen_payloads(root)
    parent = _parent(root)
    protocols = tuple(name.replace("M", "H", 1) for name in F4_MILESTONE_PROTOCOLS)
    seeds = _seed_schedule("F10_FORMAL_HOLDOUT_PAIRED", seed_count)
    write_json(output / "schedule.json", _schedule_manifest(protocols, seeds))
    selected = _select_candidates(root, milestone_results)
    write_json(output / "candidate_selection.json", selected)
    results: dict[str, Any] = {}
    for arm in ("B_C11", "C_C9"):
        item = selected[arm]
        if item["status"] != "SELECTED":
            results[arm] = {"status": "SKIPPED", "reason": item["reason"]}
            continue
        step = int(item["global_step"])
        candidate_path = _checkpoint(root, arm, step)
        a_path = _checkpoint(root, "A_V2", step)
        candidate_rep = "compact-c11" if arm == "B_C11" else "compact-c9"
        pair_results: dict[str, Any] = {}
        for index, (name, baseline_path, baseline_rep) in enumerate(
            (
                ("candidate_vs_matched_v2", a_path, "formal-v2"),
                ("candidate_vs_fresh_d0", parent, "formal-v2"),
            )
        ):
            pair_results[name] = _write_pair(
                output / arm,
                pair_name=name,
                candidate=make_model_payload("E", candidate_path, config, candidate_rep),
                baseline=make_model_payload("BASELINE", baseline_path, config, baseline_rep),
                frozen=frozen,
                seeds=seeds,
                protocols=protocols,
                workers=workers,
                bootstrap_replicates=500,
                bootstrap_seed=136_000_000 + index * 101,
            )
        rep_gate = representation_gate(pair_results["candidate_vs_matched_v2"])
        absolute_gate = representation_gate(pair_results["candidate_vs_fresh_d0"])
        results[arm] = {
            "status": "COMPLETE",
            "global_step": step,
            "candidate_checkpoint": str(candidate_path),
            "candidate_checkpoint_sha256": sha256_file(candidate_path),
            "matched_v2_checkpoint": str(a_path),
            "matched_v2_checkpoint_sha256": sha256_file(a_path),
            "fresh_d0_checkpoint": str(parent),
            "fresh_d0_checkpoint_sha256": sha256_file(parent),
            "representation_gate": rep_gate,
            "absolute_strength": {
                "status": (
                    "ABSOLUTE_STRENGTH_PASS"
                    if absolute_gate["status"] == "REPRESENTATION_PASS"
                    else "ABSOLUTE_STRENGTH_PARTIAL"
                    if absolute_gate["status"] == "REPRESENTATION_PARTIAL"
                    else "ABSOLUTE_STRENGTH_FAIL"
                ),
                "gate": absolute_gate,
            },
            "pairs": pair_results,
        }
    write_json(output / "summary.json", results)
    return {"selection": selected, "results": results}


def run_fixed_prefix(
    root: Path, config: Path, milestone_results: Mapping[str, Any]
) -> dict[str, Any]:
    output = (
        root
        / "runs"
        / "ppo_baseline"
        / "stage_f11_compact_ablation"
        / "evaluations"
        / "fixed_prefix"
    )
    output.mkdir(parents=True, exist_ok=True)
    selected = _select_candidates(root, milestone_results)
    parent = _parent(root)
    records: dict[str, Any] = {}
    for arm in ("B_C11", "C_C9"):
        selection = selected[arm]
        step = int(selection.get("global_step", F11_MILESTONES[-1]))
        candidate = _checkpoint(root, arm, step)
        matched_v2 = _checkpoint(root, "A_V2", step)
        representation = "compact-c11" if arm == "B_C11" else "compact-c9"
        policies = [
            make_model_payload("D0", parent, config, "formal-v2"),
            make_model_payload("V2", matched_v2, config, "formal-v2"),
            make_model_payload("CANDIDATE", candidate, config, representation),
        ]
        result = fixed_prefix_diagnostics(
            seed=int(F11_SEED_NAMESPACES["F10_FIXED_PREFIX"]["start"]),
            policies=policies,
            max_states=50,
        )
        write_json(output / f"{arm}.json", result)
        records[arm] = {
            "global_step": step,
            "candidate_checkpoint": str(candidate),
            "matched_v2_checkpoint": str(matched_v2),
            "result": result,
        }
    write_json(output / "summary.json", records)
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("milestones", "formal", "fixed-prefix", "all"), default="all"
    )
    parser.add_argument("--run-dir", type=Path, default=RUN_ROOT)
    parser.add_argument("--config", type=Path, default=BASE_CONFIG)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--milestone-seeds", type=int, default=2)
    parser.add_argument("--formal-seeds", type=int, default=13)
    args = parser.parse_args()
    root = _root()
    contract_check = validate_f11_contract(make_f11_contract())
    if contract_check["status"] != "PASS":
        raise RuntimeError(f"F11 evaluation contract failed: {contract_check}")
    run_root = _absolute(root, args.run_dir)
    config = _absolute(root, args.config)
    if not (_parent(root)).is_file() or sha256_file(_parent(root)) != F11_PARENT_SHA256:
        raise RuntimeError("F11 evaluation parent hash mismatch")
    # Keep the ordinary V2 reference immutable and verify it before using it.
    v2_ref = root / "runs/ppo_baseline/stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt"
    if (
        not v2_ref.is_file()
        or sha256_file(v2_ref) != "353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475"
    ):
        raise RuntimeError("F11 V2 reference hash mismatch")
    del run_root
    milestone_results = (
        run_milestones(root, config, args.workers, args.milestone_seeds)
        if args.mode in {"milestones", "formal", "fixed-prefix", "all"}
        else _load_json(
            root
            / "runs/ppo_baseline/stage_f11_compact_ablation/evaluations/milestones/summary.json"
        )
    )
    formal_results = (
        run_formal(root, config, args.workers, args.formal_seeds, milestone_results)
        if args.mode in {"formal", "all"}
        else {}
    )
    fixed_results = (
        run_fixed_prefix(root, config, milestone_results)
        if args.mode in {"fixed-prefix", "all"}
        else {}
    )
    output = root / "runs/ppo_baseline/stage_f11_compact_ablation/evaluations/summary.json"
    write_json(
        output,
        {
            "protocol": "stage_f11_evaluation_summary_v1",
            "milestones": milestone_results,
            "formal": formal_results,
            "fixed_prefix": fixed_results,
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
