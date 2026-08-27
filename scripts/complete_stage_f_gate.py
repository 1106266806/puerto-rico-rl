"""Complete the Stage F formal gate, decision, and local battle reports."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.battle_report import play_battle, write_battle_report
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_f_eval import formal_gate


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _resolve(root: Path, path: str | Path) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else root / candidate


def _model_payloads(root: Path, config: dict[str, Any], candidate: Path) -> list[dict[str, str]]:
    base_config = root / str(config["base_config"])
    source = config["starting_champion"]
    return [
        {"id": "E", "checkpoint": str(candidate), "config": str(base_config)},
        {
            "id": "D0",
            "checkpoint": str(root / str(source["checkpoint"])),
            "config": str(base_config),
        },
    ]


def _write_local_reports(root: Path, candidate: Path, config: dict[str, Any]) -> dict[str, Any]:
    output = root / "runs/game_reports/stage_f"
    policies = load_model_policies(_model_payloads(root, config, candidate))
    specs = (
        (
            "d0_vs_sss",
            88000,
            ("D0", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
        ),
        (
            "stagef_vs_sss",
            88001,
            ("E", "StrategicHeuristicBot", "StrategicHeuristicBot", "StrategicHeuristicBot"),
        ),
        ("d0_vs_d0_triple", 88002, ("D0", "D0", "D0", "D0")),
        ("stagef_vs_d0_triple", 88003, ("E", "D0", "D0", "D0")),
        ("stagef_vs_expert_triple", 88004, ("E", "SLD_v2", "QB_v2", "HHE_v2")),
        ("stagef_vs_s_two_experts", 88005, ("E", "StrategicHeuristicBot", "SLD_v2", "QB_v2")),
    )
    reports: list[dict[str, Any]] = []
    for name, seed, labels in specs:
        payload = play_battle(
            game_id=f"stage_f_{name}_{seed}",
            seed=seed,
            labels=labels,
            policies=policies,
            permutation_index=0,
        )
        json_path, markdown_path = write_battle_report(payload, output)
        reports.append(
            {
                "name": name,
                "seed": seed,
                "labels": list(labels),
                "state_hash": payload["state_hash"],
                "json": str(json_path),
                "json_sha256": sha256_file(json_path),
                "markdown": str(markdown_path),
                "markdown_sha256": sha256_file(markdown_path),
            }
        )
    manifest = {
        "protocol": "stage_f_local_battle_reports_v1",
        "candidate_checkpoint": str(candidate),
        "candidate_sha256": sha256_file(candidate),
        "reports": reports,
        "expert_bots_in_track_a_training": True,
    }
    write_json(output / "manifest.json", manifest)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f_retention_multiecology.json")
    )
    parser.add_argument(
        "--run-dir", type=Path, default=Path("runs/ppo_baseline/stage_f_retention_multiecology")
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = _load_object(_resolve(root, args.config))
    run_dir = _resolve(root, args.run_dir)
    summary = _load_object(run_dir / "summary.json")
    candidate = run_dir / "checkpoints/StageF_best.pt"
    selection = _load_object(run_dir / "formal_gate/checkpoint_selection.json")

    if not candidate.is_file() or selection.get("status") != "PASS":
        decision = {
            "protocol": "stage_f_promotion_decision_v1",
            "status": "NO_FORMAL_HOLDOUT_NO_PROMOTION_CANDIDATE",
            "champion": "D0",
            "expert_bots_in_track_a_training": True,
        }
        write_json(run_dir / "formal_gate/promotion_decision.json", decision)
        print(json.dumps(decision, ensure_ascii=False, sort_keys=True))
        return 0

    holdout = _load_object(run_dir / "final_holdout/results.json")
    validation = _load_object(run_dir / "recovery/recovery_determinism.json")
    recovery_pass = validation.get("recovery", {}).get(
        "all_required_state_present", False
    ) and validation.get("recovery", {}).get("optimizer_state_loaded", False)
    determinism_pass = validation.get("determinism", {}).get("same_result_digest", False)
    gate = formal_gate(
        holdout,
        health=summary.get("health", {}),
        determinism_pass=bool(determinism_pass),
        recovery_pass=bool(recovery_pass),
    )
    gate["candidate_checkpoint"] = str(candidate)
    gate["candidate_sha256"] = sha256_file(candidate)
    gate["baseline_checkpoint"] = str(root / str(config["starting_champion"]["checkpoint"]))
    gate["holdout_manifest"] = str(run_dir / "final_holdout/manifest.json")
    write_json(run_dir / "formal_gate/formal_gate.json", gate)
    reports = _write_local_reports(root, candidate, config)
    decision = {
        "protocol": "stage_f_promotion_decision_v1",
        "status": "PROMOTED" if gate["status"] == "PASS" else "D0_REMAINS_CHAMPION",
        "formal_gate_status": gate["status"],
        "candidate": "StageF_best",
        "candidate_checkpoint": str(candidate),
        "candidate_sha256": sha256_file(candidate),
        "selected_step": selection.get("selection", {}).get("selected", {}).get("global_step"),
        "champion": "StageF_best" if gate["status"] == "PASS" else "D0",
        "formal_gate": str(run_dir / "formal_gate/formal_gate.json"),
        "local_battle_reports": str(root / "runs/game_reports/stage_f"),
        "local_battle_report_count": len(reports["reports"]),
        "expert_bots_in_track_a_training": True,
    }
    write_json(run_dir / "formal_gate/promotion_decision.json", decision)
    print(
        json.dumps(
            {
                "status": decision["status"],
                "formal_gate": gate["status"],
                "selected_step": decision["selected_step"],
                "local_reports": decision["local_battle_report_count"],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0 if gate["status"] in {"PASS", "DO NOT PROMOTE"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
