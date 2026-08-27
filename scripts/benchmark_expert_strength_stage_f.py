"""Run the formal Stage F Expert Bot strength benchmark."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.expert_strength import (
    EXPERT_STRENGTH_LABELS,
    SUITE_DEFINITIONS,
    benchmark_manifest,
    classify_suites,
    pairwise_matrix,
    run_strength_suite,
    write_local_strength_reports,
)
from puerto_rico.rl.expert_v3 import summarize_expert_v3_suite
from puerto_rico.rl.stage_e import sha256_file


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _stage_config(root: Path) -> dict[str, Any]:
    path = root / "configs/ppo_stage_e1_retention_repair.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Stage E source config must contain an object")
    return payload


def _model_payloads(root: Path, config: dict[str, Any]) -> list[dict[str, str]]:
    start = config["starting_champion"]
    payloads = [
        {
            "id": "D0",
            "checkpoint": str(root / str(start["checkpoint"])),
            "config": str(root / str(config["base_config"])),
        }
    ]
    for candidate in config["frozen_candidates"]:
        payloads.append(
            {
                "id": str(candidate["id"]),
                "checkpoint": str(root / str(candidate["checkpoint"])),
                "config": str(root / str(candidate["config"])),
            }
        )
    for item in payloads:
        checkpoint = Path(item["checkpoint"])
        if not checkpoint.is_file():
            raise FileNotFoundError(checkpoint)
    expected_d0 = str(start["sha256"]).upper()
    actual_d0 = sha256_file(payloads[0]["checkpoint"])
    if actual_d0 != expected_d0:
        raise ValueError(f"official D0 SHA-256 mismatch: {actual_d0} != {expected_d0}")
    return payloads


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/expert_bot_strength/stage_f"),
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/ppo_stage_f_retention_multiecology.json"),
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--bootstrap-replicates", type=int, default=400)
    parser.add_argument("--suite", action="append", choices=tuple(SUITE_DEFINITIONS))
    parser.add_argument(
        "--limit-per-suite",
        type=int,
        default=None,
        help="development smoke limit; makes the manifest non-formal",
    )
    parser.add_argument("--skip-local-reports", action="store_true")
    parser.add_argument(
        "--reuse-rows",
        action="store_true",
        help="reuse already completed suite rows and only rebuild summaries",
    )
    args = parser.parse_args()
    if args.workers <= 0 or args.bootstrap_replicates <= 0:
        raise ValueError("workers and bootstrap replicates must be positive")

    root = Path(__file__).resolve().parents[1]
    config_path = (root / args.config).resolve() if not args.config.is_absolute() else args.config
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Stage F config must contain an object")
    model_payloads = _model_payloads(root, _stage_config(root))
    selected = tuple(args.suite or SUITE_DEFINITIONS)
    started = time.perf_counter()
    rows_by_suite: dict[str, list[dict[str, Any]]] = {}
    for suite in selected:
        suite_started = time.perf_counter()
        if args.reuse_rows:
            row_path = args.output / suite / "rows.json"
            rows = json.loads(row_path.read_text(encoding="utf-8"))
            if not isinstance(rows, list) or any(not isinstance(item, dict) for item in rows):
                raise ValueError(f"existing rows are malformed: {row_path}")
            rows = [dict(item) for item in rows]
        else:
            uses_models = suite in {"EB3", "EB4", "EB7"}
            rows = run_strength_suite(
                suite,
                workers=args.workers,
                model_payloads=model_payloads if uses_models else (),
                limit_per_suite=args.limit_per_suite,
            )
        rows_by_suite[suite] = rows
        if not args.reuse_rows:
            _write(args.output / suite / "rows.json", rows)
        print(
            json.dumps(
                {
                    "suite": suite,
                    "games": len(rows),
                    "seconds": round(time.perf_counter() - suite_started, 2),
                },
                sort_keys=True,
            ),
            flush=True,
        )

    summaries = {
        suite: summarize_expert_v3_suite(
            rows,
            bootstrap_replicates=args.bootstrap_replicates,
            bootstrap_seed=158000 + index,
        )
        for index, (suite, rows) in enumerate(rows_by_suite.items())
    }
    thresholds = config["expert_strength_benchmark"]["classification_thresholds"]
    classifications = classify_suites(summaries, thresholds)
    matrix = pairwise_matrix(
        rows_by_suite,
        bootstrap_replicates=args.bootstrap_replicates,
        bootstrap_seed=158000,
    )
    manifest = benchmark_manifest(
        config_path=config_path,
        config=config,
        rows_by_suite=rows_by_suite,
        output=args.output,
        workers=args.workers,
        limited=args.limit_per_suite is not None and not args.reuse_rows,
    )
    manifest["selected_suites"] = list(selected)
    manifest["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    manifest["required_all_suites_complete"] = all(
        item["complete"] for item in manifest["suites"].values()
    )
    manifest["status"] = (
        "PASS"
        if manifest["required_all_suites_complete"] and args.limit_per_suite is None
        else "SMOKE"
    )
    if not args.skip_local_reports:
        manifest["local_battle_reports"] = write_local_strength_reports(
            root / "runs/game_reports/expert_strength_stage_f",
            seed=83_000,
            model_payloads=model_payloads,
        )
    _write(args.output / "summaries.json", summaries)
    _write(args.output / "classifications.json", classifications)
    _write(args.output / "pairwise_matrix.json", matrix)
    _write(args.output / "manifest.json", manifest)
    _write(
        args.output / "summary.json",
        {
            "protocol": "stage_f_expert_strength_summary_v1",
            "manifest": manifest,
            "summaries": summaries,
            "classifications": classifications,
            "pairwise_matrix": matrix,
            "expert_bots_in_track_a_training": False,
            "expert_labels": list(EXPERT_STRENGTH_LABELS),
        },
    )
    print(
        json.dumps(
            {
                "status": manifest["status"],
                "formal_complete": manifest["required_all_suites_complete"],
                "games": {suite: len(rows) for suite, rows in rows_by_suite.items()},
                "elapsed_seconds": manifest["elapsed_seconds"],
                "output": str(args.output),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
