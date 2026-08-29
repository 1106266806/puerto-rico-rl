"""Select and materialize the Stage F.2 best checkpoint after quick gates."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.ppo import write_json  # noqa: E402
from puerto_rico.rl.stage_e import sha256_file  # noqa: E402
from puerto_rico.rl.stage_f2_eval import select_stage_f2_best  # noqa: E402


def _load_records(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError("Stage F.2 milestones.json must contain a list of objects")
    return [dict(item) for item in payload]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("runs/ppo_baseline/stage_f2_sample_weighted_cross_round"),
    )
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    run_dir = args.run_dir.resolve()
    milestones_path = run_dir / "milestones.json"
    if not milestones_path.is_file():
        raise FileNotFoundError(f"Stage F.2 milestone records do not exist: {milestones_path}")
    records = _load_records(milestones_path)
    selection = select_stage_f2_best(records)
    latest_step = max((int(item["global_step"]) for item in records), default=None)
    result: dict[str, Any] = {
        "protocol": "stage_f2_two_layer_selection_v1",
        "run_dir": str(run_dir),
        "latest_step": latest_step,
        "candidate_count": len(records),
        "selection": selection,
        "selection_rule": (
            "Layer-1 hard filters, then Layer-2 strength score; latest has no bonus or penalty"
        ),
        "expert_bots_in_training": True,
    }
    target = (
        args.output.resolve()
        if args.output is not None
        else run_dir / "checkpoints/StageF2_best.pt"
    )
    if selection["selected"] is None:
        result["status"] = "NO_PROMOTION_CANDIDATE"
        result["selected_checkpoint"] = None
        write_json(run_dir / "formal_gate" / "NO_PROMOTION_CANDIDATE.json", result)
    else:
        selected_step = int(selection["selected"]["global_step"])
        source = run_dir / "checkpoints" / f"step_{selected_step:09d}.pt"
        if not source.is_file():
            raise FileNotFoundError(f"selected Stage F.2 checkpoint does not exist: {source}")
        source_sha = sha256_file(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and sha256_file(target) != source_sha:
            raise ValueError("existing StageF2_best.pt does not match selected checkpoint")
        if not target.is_file():
            shutil.copy2(source, target)
        result.update(
            {
                "status": "SELECTED",
                "selected_step": selected_step,
                "selected_checkpoint": str(target),
                "selected_checkpoint_sha256": sha256_file(target),
                "selected_source": str(source),
                "selected_source_sha256": source_sha,
            }
        )
        write_json(run_dir / "formal_gate" / "checkpoint_selection.json", result)
    write_json(run_dir / "selection.json", result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
