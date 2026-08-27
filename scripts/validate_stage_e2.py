"""Validate Stage E.2 seed isolation and deterministic frozen-policy replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.battle_report import render_markdown
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e2 import (
    collect_action_divergence,
    ecology_assignments,
    identities,
    load_config,
    model_payloads,
    play_diagnostic_game,
    seed_set,
    validate_seed_namespaces,
)


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_e2_behavior_diagnosis.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/ppo_baseline/stage_e2_diagnosis"),
    )
    args = parser.parse_args()
    config = load_config(args.config)
    identity_map = identities(config)
    policies = load_model_policies(model_payloads(config))
    policies["P0"] = policies["D0"]
    seed = seed_set(config, "determinism")[0]
    labels = ecology_assignments("SSS", "P0")[0]
    first = play_diagnostic_game(
        seed=seed,
        learner="P0",
        ecology="SSS",
        assignment_index=0,
        labels=labels,
        model_policies=policies,
    )
    second = play_diagnostic_game(
        seed=seed,
        learner="P0",
        ecology="SSS",
        assignment_index=0,
        labels=labels,
        model_policies=policies,
    )
    divergence_first = collect_action_divergence(
        model_policies=policies,
        seeds=seed_set(config, "diag_replay")[:1],
        max_cases=12,
    )
    divergence_second = collect_action_divergence(
        model_policies=policies,
        seeds=seed_set(config, "diag_replay")[:1],
        max_cases=12,
    )
    report_dir = Path("runs/game_reports/stage_e2_diagnosis")
    markdown_checks: list[bool] = []
    if report_dir.is_dir():
        for json_path in sorted(report_dir.glob("*.json")):
            markdown_path = json_path.with_suffix(".md")
            if markdown_path.is_file():
                payload = json.loads(json_path.read_text(encoding="utf-8"))
                if "battle_summary" in payload:
                    markdown_checks.append(
                        render_markdown(payload)
                        == markdown_path.read_text(encoding="utf-8")
                    )
    seed_namespace = validate_seed_namespaces(config["seed_sets"])
    result = {
        "protocol": "stage_e2_validation_v1",
        "seed_namespace_status": seed_namespace["status"] == "PASS",
        "seed_namespace": seed_namespace,
        "candidate_hashes": {key: value.sha256 for key, value in identity_map.items()},
        "same_checkpoint_seed_ecology_seat": {
            "state_hash_equal": first["state_hash"] == second["state_hash"],
            "result_digest_equal": _digest(first) == _digest(second),
            "first_state_hash": first["state_hash"],
            "second_state_hash": second["state_hash"],
        },
        "action_divergence_deterministic": _digest(divergence_first)
        == _digest(divergence_second),
        "battle_report_markdown_deterministic": all(markdown_checks),
        "battle_reports_checked": len(markdown_checks),
    }
    result["status"] = (
        "PASS"
        if result["same_checkpoint_seed_ecology_seat"]["state_hash_equal"]
        and result["same_checkpoint_seed_ecology_seat"]["result_digest_equal"]
        and result["action_divergence_deterministic"]
        and result["battle_report_markdown_deterministic"]
        else "FAIL"
    )
    write_json(args.output / "determinism" / "result.json", result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
