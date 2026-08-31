"""Evaluate Stage F.4 milestones and, when eligible, the formal holdout."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import load_ppo_config
from puerto_rico.rl.stage_e import HistoricalPolicyPool
from puerto_rico.rl.stage_f4 import (
    F4_MILESTONE_OFFSETS,
    checkpoint_identity_f4,
    load_stage_f4_state,
    validate_scheduler_resume_and_determinism,
)
from puerto_rico.rl.stage_f4_eval import (
    F4_FORMAL_PROTOCOLS,
    F4_MILESTONE_PROTOCOLS,
    f4_formal_gate,
    f4_milestone_record,
    run_f4_protocols,
    select_stage_f4_best,
    summarize_f4_protocols,
)


def _absolute(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _load_config(root: Path, path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Stage F.4 configuration must be an object")
    return value


def _pool_payloads(root: Path, stage_config: dict[str, Any]) -> tuple[list[dict[str, str]], Path]:
    config = json.loads(json.dumps(stage_config))
    config["base_config"] = str(_absolute(root, config["base_config"]))
    config["starting_champion"]["checkpoint"] = str(
        _absolute(root, config["starting_champion"]["checkpoint"])
    )
    for candidate in config["frozen_candidates"]:
        candidate["checkpoint"] = str(_absolute(root, candidate["checkpoint"]))
        candidate["config"] = str(_absolute(root, candidate["config"]))
    pool = HistoricalPolicyPool.from_stage_config(config)
    pool.assert_integrity()
    payloads: list[dict[str, str]] = []
    for item in pool.snapshots:
        payloads.append(
            {
                "id": item.snapshot_id,
                "checkpoint": str(_absolute(root, item.checkpoint)),
                "config": str(_absolute(root, item.config)),
            }
        )
    return payloads, Path(config["starting_champion"]["checkpoint"])


def _checkpoint_state(
    checkpoint: Path, base_config: Path
) -> tuple[dict[str, float], dict[str, int], bool]:
    config = load_ppo_config(base_config)
    state = load_stage_f4_state(checkpoint, config)
    if not state:
        return {}, {"nan_count": 1}, False
    scheduler = state.get("sample_weighted_scheduler", {})
    shares = scheduler.get("sample_shares", {}) if isinstance(scheduler, dict) else {}
    health = state.get("health", {})
    return (
        {str(key): float(value) for key, value in shares.items()},
        {str(key): int(value) for key, value in health.items()},
        True,
    )


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def run_milestones(
    root: Path,
    stage_config: dict[str, Any],
    run_dir: Path,
    workers: int,
    requested_steps: set[int] | None = None,
) -> dict[str, Any]:
    base_config = _absolute(root, stage_config["base_config"])
    payloads, d0 = _pool_payloads(root, stage_config)
    spec = stage_config["milestone_quick_eval"]
    seeds = tuple(range(int(spec["seed_start"]), int(spec["seed_start"]) + int(spec["seed_count"])))
    records: list[dict[str, Any]] = []
    evaluation_dirs: dict[str, str] = {}
    for offset in F4_MILESTONE_OFFSETS:
        step = 1_300_000 + offset
        if requested_steps is not None and step not in requested_steps:
            continue
        checkpoint = run_dir / "checkpoints" / f"step_{step:09d}.pt"
        if not checkpoint.is_file():
            continue
        output_dir = run_dir / "milestone_eval" / f"step_{step:09d}"
        existing = output_dir / "results.json"
        if existing.is_file():
            payload = json.loads(existing.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and isinstance(payload.get("record"), dict):
                records.append(dict(payload["record"]))
                evaluation_dirs[str(step)] = str(output_dir)
                continue
        raw = run_f4_protocols(
            seeds=seeds,
            protocols=F4_MILESTONE_PROTOCOLS,
            candidate_checkpoint=checkpoint,
            baseline_checkpoint=d0,
            base_config=base_config,
            frozen_payloads=payloads,
            workers=workers,
        )
        summaries = summarize_f4_protocols(
            raw,
            bootstrap_replicates=int(spec["bootstrap_replicates"]),
            bootstrap_seed=194000 + offset,
        )
        shares, health, recovery = _checkpoint_state(checkpoint, base_config)
        determinism = validate_scheduler_resume_and_determinism()["status"] == "PASS"
        record = f4_milestone_record(
            step,
            summaries,
            sample_shares=shares,
            health=health,
            determinism_pass=determinism,
            recovery_pass=recovery,
        )
        record["checkpoint"] = str(checkpoint)
        record["checkpoint_identity"] = checkpoint_identity_f4(
            checkpoint, load_ppo_config(base_config)
        )
        _write(output_dir / "results.json", {"summaries": summaries, "raw": raw, "record": record})
        _write(run_dir / "guards" / f"step_{step:09d}.json", record)
        _write(
            run_dir / "sample_accounting" / f"step_{step:09d}.json",
            {"global_step": step, "sample_shares": shares, "health": health},
        )
        records.append(record)
        evaluation_dirs[str(step)] = str(output_dir)
    records.sort(key=lambda item: int(item["global_step"]))
    _write(run_dir / "milestones.json", records)
    selection = select_stage_f4_best(records)
    if selection["status"] == "PASS":
        selected = selection["selected"]
        source = Path(str(selected["checkpoint"]))
        destination = run_dir / "checkpoints" / "StageF4_best.pt"
        if source.resolve() != destination.resolve():
            shutil.copy2(source, destination)
        selection["selected_checkpoint"] = str(destination)
        selection["selected_checkpoint_identity"] = checkpoint_identity_f4(
            destination, load_ppo_config(base_config)
        )
        _write(destination.with_suffix(".json"), selection)
    else:
        _write(run_dir / "NO_PROMOTION_CANDIDATE.json", selection)
    _write(run_dir / "checkpoint_selection.json", selection)
    return {"records": records, "selection": selection, "evaluation_dirs": evaluation_dirs}


def run_formal(
    root: Path, stage_config: dict[str, Any], run_dir: Path, workers: int
) -> dict[str, Any]:
    best = run_dir / "checkpoints" / "StageF4_best.pt"
    output_dir = run_dir / "formal_holdout"
    if not best.is_file():
        result: dict[str, Any] = {
            "status": "NOT_RUN_NO_CANDIDATE",
            "decision": "DO NOT PROMOTE",
            "reason": "StageF4_best.pt does not exist; D0 remains champion",
        }
        _write(output_dir / "formal_gate.json", result)
        return result
    payloads, d0 = _pool_payloads(root, stage_config)
    base_config = _absolute(root, stage_config["base_config"])
    spec = stage_config["formal_holdout"]
    seeds = tuple(range(int(spec["seed_start"]), int(spec["seed_start"]) + int(spec["seed_count"])))
    raw = run_f4_protocols(
        seeds=seeds,
        protocols=F4_FORMAL_PROTOCOLS,
        candidate_checkpoint=best,
        baseline_checkpoint=d0,
        base_config=base_config,
        frozen_payloads=payloads,
        workers=workers,
    )
    summaries = summarize_f4_protocols(
        raw,
        bootstrap_replicates=int(spec["bootstrap_replicates"]),
        bootstrap_seed=294000,
    )
    shares, health, recovery = _checkpoint_state(best, base_config)
    gate = f4_formal_gate(
        summaries,
        sample_shares=shares,
        health=health,
        determinism_pass=validate_scheduler_resume_and_determinism()["status"] == "PASS",
        recovery_pass=recovery,
    )
    result = {
        "protocol": "stage_f4_formal_holdout_v1",
        "games_candidate": sum(len(value["candidate_rows"]) for value in raw.values()),
        "games_baseline": sum(len(value["baseline_rows"]) for value in raw.values()),
        "summaries": summaries,
        "gate": gate,
        "decision": gate["decision"],
        "raw": raw,
    }
    _write(output_dir / "results.json", result)
    _write(output_dir / "formal_gate.json", gate)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f4_targeted_mixed_table.json")
    )
    parser.add_argument(
        "--run-dir", type=Path, default=Path("runs/ppo_baseline/stage_f4_targeted_mixed_table")
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--milestones", action="store_true")
    parser.add_argument("--formal", action="store_true")
    parser.add_argument("--steps", type=int, nargs="*", default=None)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = _load_config(root, _absolute(root, args.config))
    run_dir = _absolute(root, args.run_dir)
    if not args.milestones and not args.formal:
        args.milestones = True
        args.formal = True
    if args.milestones:
        result = run_milestones(
            root,
            config,
            run_dir,
            args.workers,
            set(args.steps) if args.steps else None,
        )
        print(
            json.dumps(
                {"milestones": len(result["records"]), "selection": result["selection"]["status"]},
                sort_keys=True,
            )
        )
    if args.formal:
        result = run_formal(root, config, run_dir, args.workers)
        print(
            json.dumps(
                {
                    "formal": result.get("status", result.get("decision")),
                    "decision": result.get("decision"),
                },
                sort_keys=True,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
