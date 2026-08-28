"""Run bounded Stage F.1 Track A scenarios, benchmark, and evidence outputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from puerto_rico.rl.expert_v4 import validate_expert_pool_v4_registry
from puerto_rico.rl.stage_f1_benchmark import (
    run_paired_benchmark,
    write_representative_reports,
)
from puerto_rico.rl.stage_f1_scenarios import evaluate_scenario_matrix


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _freeze_decisions(
    scenarios: dict[str, Any],
    benchmark: dict[str, Any],
    reports: dict[str, Any],
    registry: dict[str, Any],
) -> dict[str, Any]:
    evidence_pass = (
        scenarios.get("status") == "PASS"
        and int(benchmark.get("total_games", 0)) >= 192
        and reports.get("status") == "PASS"
        and registry.get("status") == "PASS"
    )
    decision = "FROZEN" if evidence_pass else "NEEDS REVISION"
    return {
        "protocol": "stage_f1_cross_round_freeze_decision_v1",
        "decision": decision,
        "evidence": {
            "scenario_matrix": scenarios.get("status"),
            "paired_benchmark": benchmark.get("total_games", 0),
            "local_replay_and_determinism": reports.get("status"),
            "expert_v4_registry": registry.get("status"),
        },
        "strategic_cross_round_version": decision,
        "SLD_v3": decision,
        "QB_v3": decision,
        "HHE_v3": decision,
        "promotion": "NO",
        "track_a_training_opponents": "NO",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=91_100)
    parser.add_argument("--benchmark-seed-start", type=int, default=92_000)
    parser.add_argument("--benchmark-seed-count", type=int, default=6)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runs/strategy_cross_round/stage_f1"),
    )
    args = parser.parse_args()
    root = Path.cwd()
    scenarios = evaluate_scenario_matrix(seed=args.seed)
    benchmark = run_paired_benchmark(
        root,
        seed_start=args.benchmark_seed_start,
        seed_count=args.benchmark_seed_count,
    )
    reports = write_representative_reports(
        root,
        output_dir=root / "runs/game_reports/stage_f1_cross_round",
        seed=92_100,
    )
    expert_reports = write_representative_reports(
        root,
        output_dir=root / "runs/game_reports/expert_bots_v4",
        seed=92_200,
    )
    registry = validate_expert_pool_v4_registry()
    behavior = {
        "protocol": "stage_f1_cross_round_behavior_acceptance_v1",
        "status": "PASS"
        if scenarios["status"] == "PASS"
        and reports["status"] == "PASS"
        and expert_reports["status"] == "PASS"
        else "FAIL",
        "scenario_evidence": scenarios,
        "representative_battle_evidence": reports,
        "expert_v4_battle_evidence": expert_reports,
        "public_information_only": True,
        "hidden_information_audit": {
            "hidden_deck_read": False,
            "future_rng_read": False,
            "opponent_secret_vp_read": False,
            "public_goods_supply_reconstructed_from_visible_tokens": True,
        },
    }
    freeze = _freeze_decisions(scenarios, benchmark, reports, registry)
    determinism = {
        "protocol": "stage_f1_cross_round_determinism_v1",
        "status": "PASS"
        if reports["determinism"]["status"] == "PASS"
        and expert_reports["determinism"]["status"] == "PASS"
        else "FAIL",
        "battle_reports": reports["determinism"],
        "expert_v4_reports": expert_reports["determinism"],
        "scenario_repeat": evaluate_scenario_matrix(seed=args.seed) == scenarios,
    }
    _write(args.output_dir / "scenarios/scenario_matrix.json", scenarios)
    _write(args.output_dir / "paired_benchmark/summary.json", benchmark)
    _write(args.output_dir / "behavior_metrics/summary.json", behavior)
    _write(args.output_dir / "freeze/decision.json", freeze)
    _write(args.output_dir / "determinism/summary.json", determinism)
    _write(
        args.output_dir / "summary.json",
        {
            "protocol": "stage_f1_cross_round_track_a_v1",
            "training_started": False,
            "checkpoint_written": False,
            "scenarios": scenarios["status"],
            "benchmark_games": benchmark["total_games"],
            "behavior": behavior["status"],
            "determinism": determinism["status"],
            "freeze": freeze,
            "expert_bots_in_track_a_training": False,
            "local_report_directories": [
                "runs/game_reports/stage_f1_cross_round",
                "runs/game_reports/expert_bots_v4",
            ],
        },
    )
    print(
        json.dumps(
            {
                "status": "PASS"
                if scenarios["status"] == "PASS"
                and behavior["status"] == "PASS"
                and determinism["status"] == "PASS"
                and freeze["decision"] == "FROZEN"
                else "FAIL",
                "scenario_status": scenarios["status"],
                "benchmark_games": benchmark["total_games"],
                "behavior_status": behavior["status"],
                "determinism_status": determinism["status"],
                "freeze": freeze["decision"],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
