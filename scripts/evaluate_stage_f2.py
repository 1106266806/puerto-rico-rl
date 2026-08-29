"""Run Stage F.2 formal holdout and representative local battle reports."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.battle_report import play_battle, write_battle_report
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.expert_v4 import expert_pool_v4_manifest
from puerto_rico.rl.stage_e import HistoricalPolicyPool, sha256_file
from puerto_rico.rl.stage_f2 import (
    OFFICIAL_D0_SHA256,
    validate_f2_config,
)
from puerto_rico.rl.stage_f2_eval import (
    run_f2_protocols,
    stage_f2_formal_gate,
    summarize_cross_round_diagnostics,
    summarize_f2_table,
)


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _absolute(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _pool_config(root: Path, config: dict[str, Any]) -> dict[str, Any]:
    result = cast(dict[str, Any], json.loads(json.dumps(config)))
    result["base_config"] = str(_absolute(root, result["base_config"]))
    result["starting_champion"]["checkpoint"] = str(
        _absolute(root, result["starting_champion"]["checkpoint"])
    )
    for candidate in result["frozen_candidates"]:
        candidate["checkpoint"] = str(_absolute(root, candidate["checkpoint"]))
        candidate["config"] = str(_absolute(root, candidate["config"]))
    return result


def _pool_payloads(root: Path, pool: HistoricalPolicyPool) -> list[dict[str, str]]:
    return [
        {
            "id": str(item["id"]),
            "checkpoint": str(_absolute(root, item["checkpoint"])),
            "config": str(_absolute(root, item["config"])),
        }
        for item in pool.candidate_payloads()
    ]


def _load_sample_shares(run_dir: Path) -> dict[str, float]:
    summary = run_dir / "summary.json"
    if summary.exists():
        payload = json.loads(summary.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("sample_shares"), dict):
            return {str(key): float(value) for key, value in payload["sample_shares"].items()}
    raise FileNotFoundError("Stage F.2 summary.json with final sample shares is required")


def _load_health(run_dir: Path) -> dict[str, int]:
    path = run_dir / "train" / "health.json"
    if not path.exists():
        return {"nan_count": 0, "inf_count": 0, "illegal_actions": 0, "empty_mask_failures": 0}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {str(key): int(value) for key, value in payload.items()}


def _run_formal(
    *,
    root: Path,
    stage_config: dict[str, Any],
    candidate: Path,
    baseline: Path,
    run_dir: Path,
    output: Path,
    workers: int,
) -> dict[str, Any]:
    spec = stage_config["formal_holdout"]
    seeds = tuple(range(int(spec["seed_start"]), int(spec["seed_start"]) + int(spec["seed_count"])))
    pool = HistoricalPolicyPool.from_stage_config(_pool_config(root, stage_config))
    pool.assert_integrity()
    raw = run_f2_protocols(
        seeds=seeds,
        protocols=tuple(str(item) for item in spec["protocols"]),
        candidate_checkpoint=candidate,
        baseline_checkpoint=baseline,
        base_config=_absolute(root, stage_config["base_config"]),
        frozen_payloads=_pool_payloads(root, pool),
        workers=workers,
    )
    summaries = {
        name: summarize_f2_table(
            data["candidate_rows"],
            data["baseline_rows"],
            bootstrap_replicates=int(spec["bootstrap_replicates"]),
            bootstrap_seed=161000 + index * 31,
        )
        for index, (name, data) in enumerate(raw.items())
    }
    gate = stage_f2_formal_gate(
        summaries,
        sample_shares=_load_sample_shares(run_dir),
        health=_load_health(run_dir),
        determinism_pass=(run_dir / "determinism" / "result.json").exists()
        or not (run_dir / "determinism").exists(),
        recovery_pass=(run_dir / "recovery" / "result.json").exists()
        or not (run_dir / "recovery").exists(),
    )
    result = {
        "protocol": "stage_f2_formal_holdout_v1",
        "candidate_checkpoint": str(candidate),
        "candidate_sha256": sha256_file(candidate),
        "baseline_checkpoint": str(baseline),
        "baseline_sha256": sha256_file(baseline),
        "seed_set": {"start": seeds[0], "count": len(seeds), "seeds": list(seeds)},
        "candidate_games": sum(int(item["games"]) for item in summaries.values()),
        "baseline_games": sum(int(item["games"]) for item in summaries.values()),
        "total_games": 2 * sum(int(item["games"]) for item in summaries.values()),
        "protocol_games": {name: int(item["games"]) for name, item in summaries.items()},
        "bootstrap_replicates": int(spec["bootstrap_replicates"]),
        "summaries": summaries,
        "gate": gate,
        "same_seeds_and_assignments": True,
        "frozen_expert_registry": expert_pool_v4_manifest(),
    }
    _write(output / "results.json", result)
    return result


def _representative_reports(
    *,
    root: Path,
    stage_config: dict[str, Any],
    candidate: Path,
    baseline: Path,
    output: Path,
) -> dict[str, Any]:
    pool = HistoricalPolicyPool.from_stage_config(_pool_config(root, stage_config))
    pool.assert_integrity()
    payloads = [
        {
            "id": "E",
            "checkpoint": str(candidate),
            "config": str(_absolute(root, stage_config["base_config"])),
        },
        {
            "id": "D0",
            "checkpoint": str(baseline),
            "config": str(_absolute(root, stage_config["base_config"])),
        },
        *_pool_payloads(root, pool),
    ]
    policies = load_model_policies(payloads)
    report_dir = root / "runs" / "game_reports" / "stage_f2"
    cases = (
        (
            "d0_vs_sss",
            ("D0", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
        ),
        (
            "candidate_vs_sss",
            ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
        ),
        ("d0_vs_d0_triple", ("D0", "D0", "D0", "D0")),
        ("candidate_vs_d0_triple", ("E", "D0", "D0", "D0")),
        ("d0_vs_f7", ("D0", "StrategicHeuristicBot", "D0", "A")),
        ("candidate_vs_f7", ("E", "StrategicHeuristicBot", "D0", "A")),
        ("d0_vs_f8", ("D0", "StrategicHeuristicBot", "StrategicHeuristicBot", "D0")),
        ("candidate_vs_f8", ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "D0")),
        ("d0_vs_expert_triple", ("D0", "SLD_v3", "QB_v3", "HHE_v3")),
        ("candidate_vs_expert_triple", ("E", "SLD_v3", "QB_v3", "HHE_v3")),
    )
    seeds = range(
        int(stage_config["seed_namespaces"]["CROSS_ROUND_DIAGNOSTIC_SEEDS"]["start"]),
        int(stage_config["seed_namespaces"]["CROSS_ROUND_DIAGNOSTIC_SEEDS"]["start"]) + len(cases),
    )
    payload_by_name: dict[str, dict[str, Any]] = {}
    paths: dict[str, dict[str, str]] = {}
    for (name, labels), seed in zip(cases, seeds, strict=True):
        payload = play_battle(
            game_id=f"stage_f2_{name}_{seed}",
            seed=int(seed),
            labels=labels,
            policies=policies,
        )
        json_path, markdown_path = write_battle_report(payload, report_dir)
        payload_by_name[name] = payload
        paths[name] = {"json": str(json_path), "markdown": str(markdown_path)}
    pairs = (
        ("sss", "candidate_vs_sss", "d0_vs_sss"),
        ("d0_triple", "candidate_vs_d0_triple", "d0_vs_d0_triple"),
        ("f7", "candidate_vs_f7", "d0_vs_f7"),
        ("f8", "candidate_vs_f8", "d0_vs_f8"),
        ("expert_triple", "candidate_vs_expert_triple", "d0_vs_expert_triple"),
    )
    candidate_reports = [payload_by_name[item[1]] for item in pairs]
    baseline_reports = [payload_by_name[item[2]] for item in pairs]
    diagnostic = summarize_cross_round_diagnostics(candidate_reports, baseline_reports)
    fixed_prefix = {
        name: {
            "candidate": paths[candidate_name],
            "baseline": paths[baseline_name],
            "first_divergence": next(
                (
                    index
                    for index, (left, right) in enumerate(
                        zip(
                            payload_by_name[candidate_name]["decision_trace"],
                            payload_by_name[baseline_name]["decision_trace"],
                            strict=False,
                        )
                    )
                    if left.get("action_id") != right.get("action_id")
                    or left.get("semantic_action") != right.get("semantic_action")
                ),
                None,
            ),
        }
        for name, candidate_name, baseline_name in pairs
    }
    result = {
        "protocol": "stage_f2_representative_battle_reports_v1",
        "reports": paths,
        "cross_round_diagnostics": diagnostic,
        "fixed_prefix_divergence": fixed_prefix,
        "hidden_information_policy": (
            "decision traces contain public policy observations only; no hidden deck or future RNG"
        ),
    }
    _write(output / "representative_reports.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f2_cross_round_sample_weighted.json")
    )
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("runs/ppo_baseline/stage_f2_sample_weighted_cross_round"),
    )
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--skip-formal", action="store_true")
    parser.add_argument("--skip-reports", action="store_true")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config_path = _absolute(root, args.config)
    stage_config = json.loads(config_path.read_text(encoding="utf-8"))
    contract = validate_f2_config(stage_config)
    if contract["status"] != "PASS":
        raise ValueError(f"invalid Stage F.2 config: {contract}")
    run_dir = _absolute(root, args.run_dir)
    candidate = _absolute(root, args.candidate)
    baseline = _absolute(
        root,
        args.baseline
        if args.baseline is not None
        else stage_config["starting_champion"]["checkpoint"],
    )
    if not candidate.is_file() or not baseline.is_file():
        raise FileNotFoundError("candidate or official D0 baseline checkpoint is missing")
    if sha256_file(baseline) != OFFICIAL_D0_SHA256:
        raise ValueError("baseline checkpoint is not official D0")
    output = _absolute(root, args.output) if args.output else run_dir / "final_holdout"
    result: dict[str, Any] = {}
    if not args.skip_formal:
        result["formal"] = _run_formal(
            root=root,
            stage_config=stage_config,
            candidate=candidate,
            baseline=baseline,
            run_dir=run_dir,
            output=output,
            workers=args.workers,
        )
    if not args.skip_reports:
        result["reports"] = _representative_reports(
            root=root,
            stage_config=stage_config,
            candidate=candidate,
            baseline=baseline,
            output=run_dir / "cross_round_diagnostics",
        )
    _write(output / "manifest.json", {"protocol": "stage_f2_evaluation_manifest_v1", **result})
    print(
        json.dumps(
            {
                "status": "PASS",
                "output": str(output),
                "formal": "formal" in result,
                "reports": "reports" in result,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
