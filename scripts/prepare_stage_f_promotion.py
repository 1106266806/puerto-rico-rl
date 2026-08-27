"""Select a Stage F candidate after training without privileging latest."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.stage_f import (
    select_stage_f_best,
    sha256_file,
    validate_stage_f_contract,
)
from puerto_rico.rl.stage_f_eval import milestone_record


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _normalize_milestones(summary: dict[str, Any]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for original in summary.get("milestones", []):
        if not isinstance(original, dict):
            raise ValueError("Stage F milestone record is malformed")
        hard_checks = original.get("hard_checks", {})
        if not isinstance(hard_checks, dict):
            hard_checks = {}
        record = milestone_record(
            int(original["global_step"]),
            original["protocols"],
            health=original.get("health"),
            determinism_pass=bool(hard_checks.get("determinism", True)),
            recovery_pass=bool(hard_checks.get("recovery", True)),
        )
        record["source_hard_checks"] = hard_checks
        record["source_hard_pass"] = bool(original.get("hard_pass", False))
        normalized.append(record)
    return normalized


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/ppo_stage_f_retention_multiecology.json")
    )
    parser.add_argument(
        "--run-dir", type=Path, default=Path("runs/ppo_baseline/stage_f_retention_multiecology")
    )
    args = parser.parse_args()

    config = _load_object(args.config)
    contract = validate_stage_f_contract(config)
    if contract["status"] != "PASS":
        raise ValueError(f"Stage F contract failed: {contract['errors']}")
    summary = _load_object(args.run_dir / "summary.json")
    normalized = _normalize_milestones(summary)
    latest_step = int(summary["final_global_env_steps"])
    selection = select_stage_f_best(normalized, latest_step=latest_step)
    selection_payload = {
        "protocol": "stage_f_two_layer_selection_v1",
        "status": selection["status"],
        "latest_step": latest_step,
        "normalized_milestones": normalized,
        "selection": selection,
        "starting_checkpoint": summary.get("starting_checkpoint"),
        "starting_checkpoint_sha256": summary.get("starting_checkpoint_sha256"),
        "expert_bots_in_track_a_training": True,
    }
    _write(args.run_dir / "formal_gate" / "normalized_milestones.json", normalized)
    _write(args.run_dir / "formal_gate" / "checkpoint_selection.json", selection_payload)

    best_path = args.run_dir / "checkpoints" / "StageF_best.pt"
    if selection["selected"] is None:
        _write(
            args.run_dir / "formal_gate" / "NO_PROMOTION_CANDIDATE.json",
            {
                "protocol": "stage_f_promotion_decision_v1",
                "status": "NO_PROMOTION_CANDIDATE",
                "champion": "D0",
                "latest_step": latest_step,
                "expert_bots_in_track_a_training": True,
            },
        )
    else:
        selected_step = int(selection["selected"]["global_step"])
        source = args.run_dir / "checkpoints" / f"step_{selected_step:09d}.pt"
        if not source.is_file():
            raise FileNotFoundError(f"selected checkpoint is missing: {source}")
        source_sha = sha256_file(source)
        if best_path.exists():
            if sha256_file(best_path) != source_sha:
                raise ValueError("existing StageF_best.pt does not match selected checkpoint")
        else:
            shutil.copy2(source, best_path)
        selection_payload["selected_checkpoint"] = str(best_path)
        selection_payload["selected_checkpoint_sha256"] = sha256_file(best_path)
        _write(args.run_dir / "formal_gate" / "checkpoint_selection.json", selection_payload)
        _write(
            args.run_dir / "formal_gate" / "promotion_decision.json",
            {
                "protocol": "stage_f_promotion_decision_v1",
                "status": "PENDING_FORMAL_HOLDOUT",
                "candidate": "StageF_best",
                "candidate_checkpoint": str(best_path),
                "candidate_sha256": sha256_file(best_path),
                "champion": "D0",
                "latest_step": latest_step,
                "selected_step": selected_step,
                "expert_bots_in_track_a_training": True,
            },
        )
    print(
        json.dumps(
            {
                "status": selection["status"],
                "latest_step": latest_step,
                "selected_step": (
                    selection["selected"]["global_step"] if selection["selected"] else None
                ),
                "stage_f_best": str(best_path) if best_path.exists() else None,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
