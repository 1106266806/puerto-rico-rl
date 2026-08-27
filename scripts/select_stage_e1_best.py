"""Select and materialize the retention-safe Stage E.1 checkpoint."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from puerto_rico.rl.ppo import write_json
from puerto_rico.rl.stage_e import sha256_file
from puerto_rico.rl.stage_e1 import checkpoint_selection_score, select_best_checkpoint


def _records(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError("milestones.json must contain a list of objects")
    return [dict(item) for item in payload]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("runs/ppo_baseline/stage_e1_retention_repair"),
    )
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    records_path = args.run_dir / "milestones.json"
    if not records_path.exists():
        raise FileNotFoundError(f"E1 milestone records do not exist: {records_path}")
    records = _records(records_path)
    latest_step = max(int(item["global_step"]) for item in records)
    selected = select_best_checkpoint(records, latest_step=latest_step)
    result: dict[str, Any] = {
        "protocol": "stage_e1_best_checkpoint_selection_v1",
        "run_dir": str(args.run_dir),
        "latest_step": latest_step,
        "candidate_count": len(records),
        "selection_rule": "retention_safe_and_non_latest_then_checkpoint_selection_score",
        "expert_bots_in_training": False,
    }
    if selected is None:
        result.update({"status": "NO_RETENTION_SAFE_CHECKPOINT", "selected": None})
    else:
        selected_step = int(selected["global_step"])
        source = args.run_dir / "checkpoints" / f"step_{selected_step:09d}.pt"
        if not source.exists():
            raise FileNotFoundError(f"selected E1 checkpoint does not exist: {source}")
        target = args.output or (args.run_dir / "checkpoints" / "E1R_best.pt")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        result.update(
            {
                "status": "SELECTED",
                "selected": {
                    "global_step": selected_step,
                    "source": str(source),
                    "source_sha256": sha256_file(source),
                    "checkpoint": str(target),
                    "checkpoint_sha256": sha256_file(target),
                    "selection_score": checkpoint_selection_score(selected),
                    "record": selected,
                },
            }
        )
    output = args.run_dir / "best_checkpoint.json"
    write_json(output, result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "SELECTED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
