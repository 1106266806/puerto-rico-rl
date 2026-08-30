"""Run the Stage F.3 mixed-table and public challenge-state collection."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import permutations
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import load_model_policies, run_table
from puerto_rico.rl.stage_f3 import (
    LEARNER_IDS,
    STAGE_F3_F9_SEED_START,
    STAGE_F3_PROTOCOL,
    STAGE_F3_SEED_COUNT,
    STAGE_F3_SEED_START,
    F3Ecology,
    f3_assignments,
    f3_ecologies,
    f3_seeds,
    play_f3_diagnostic_game,
    summarize_f3_rows,
)

ROOT = Path(__file__).resolve().parents[1]
BASE_CONFIG = ROOT / "configs" / "ppo_stage_c.json"
CHECKPOINTS: dict[str, tuple[Path, str]] = {
    "D0": (
        ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_d_curriculum"
        / "phase3"
        / "resume_after_pause_1150000_to_1300000"
        / "checkpoints"
        / "step_001300000.pt",
        "DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90",
    ),
    "StageF_best": (
        ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_f_retention_multiecology"
        / "checkpoints"
        / "StageF_best.pt",
        "562768521E25516FF5E038B6A60AB620C97E706C4A40A99DCBF4C72E302C4AE4",
    ),
    "StageF2_best": (
        ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_f2_sample_weighted_cross_round"
        / "checkpoints"
        / "StageF2_best.pt",
        "41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872",
    ),
}


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _verify_checkpoints() -> dict[str, dict[str, str]]:
    metadata: dict[str, dict[str, str]] = {}
    for learner, (path, expected) in CHECKPOINTS.items():
        if not path.is_file():
            raise FileNotFoundError(f"missing protected checkpoint: {path}")
        actual = _sha256(path)
        if actual != expected:
            raise ValueError(f"protected checkpoint hash mismatch for {learner}: {actual}")
        metadata[learner] = {"path": str(path), "sha256": actual, "mode": "READ_ONLY"}
    return metadata


def _candidate_payloads(learners: tuple[str, ...]) -> list[dict[str, str]]:
    return [
        {
            "id": learner,
            "checkpoint": str(CHECKPOINTS[learner][0]),
            "config": str(BASE_CONFIG),
        }
        for learner in learners
    ]


def _cell_name(ecology: F3Ecology, expert_version: str, learner: str) -> str:
    return f"{learner}__{ecology.name}__{expert_version}"


def _cell_spec(ecology: F3Ecology, expert_version: str, learner: str) -> dict[str, Any]:
    return {
        "cell_id": _cell_name(ecology, expert_version, learner),
        "learner_id": learner,
        "ecology": ecology.name,
        "strategic_version": "OLD" if "Old" in ecology.strategic_label else "NEW",
        "expert_version": expert_version,
        "expert_pair": list(ecology.expert_v2 if expert_version == "v2" else ecology.expert_v3),
        "assignments": [
            list(item) for item in f3_assignments(ecology, expert_version=expert_version)
        ],
    }


def _run_cell(spec: Mapping[str, Any]) -> dict[str, Any]:
    learner = str(spec["learner_id"])
    ecology_name = str(spec["ecology"])
    assignments = tuple(tuple(str(value) for value in item) for item in spec["assignments"])
    seeds = tuple(int(value) for value in spec["seeds"])
    payloads = [dict(item) for item in spec["payloads"]]
    collect_challenges = bool(spec.get("collect_challenges", False))
    if not collect_challenges:
        fast_payload = dict(payloads[0])
        fast_payload["id"] = "E"
        fast_rows = run_table(
            seeds=seeds,
            assignments=assignments,
            candidate_payloads=[fast_payload],
            workers=1,
        )
        for row in fast_rows:
            row.update(
                {
                    "protocol": STAGE_F3_PROTOCOL,
                    "learner_id": learner,
                    "ecology": ecology_name,
                    "round_summaries": [],
                    "last_three_rounds": [],
                }
            )
        return {
            "protocol": STAGE_F3_PROTOCOL,
            "cell": _cell_spec_from_runtime(spec),
            "seeds": list(seeds),
            "games": len(fast_rows),
            "rows": fast_rows,
            "summary": summarize_f3_rows(
                fast_rows, bootstrap_replicates=int(spec["bootstrap_replicates"])
            ),
            "challenge_counts": {},
            "p03_counts": {},
            "challenge_records": [],
            "collection_mode": "outcome_and_behavior_only",
        }
    models = load_model_policies(payloads)
    rows: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []
    challenge_counts: dict[str, int] = {}
    p03_counts: dict[str, int] = {}
    for seed in seeds:
        for permutation_index, assignment in enumerate(assignments):
            result = play_f3_diagnostic_game(
                seed=seed,
                permutation_index=permutation_index,
                labels=assignment,
                learner_id=learner,
                ecology=ecology_name,
                model_policies=models,
                collect_challenges=collect_challenges,
            )
            result_records = result.pop("challenge_records", [])
            rows.append(result)
            records.extend(cast(list[dict[str, Any]], result_records))
            for key, value in cast(dict[str, int], result["challenge_counts"]).items():
                challenge_counts[key] = challenge_counts.get(key, 0) + int(value)
            for key, value in cast(dict[str, int], result["p03_counts"]).items():
                p03_counts[key] = p03_counts.get(key, 0) + int(value)
    summary = summarize_f3_rows(rows, bootstrap_replicates=int(spec["bootstrap_replicates"]))
    return {
        "protocol": STAGE_F3_PROTOCOL,
        "cell": _cell_spec_from_runtime(spec),
        "seeds": list(seeds),
        "games": len(rows),
        "rows": rows,
        "summary": summary,
        "challenge_counts": dict(sorted(challenge_counts.items())),
        "p03_counts": dict(sorted(p03_counts.items())),
        "challenge_records": records,
        "collection_mode": (
            "compact_public_challenge_records"
            if collect_challenges
            else "outcome_and_behavior_only"
        ),
    }


def _cell_spec_from_runtime(spec: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: spec[key]
        for key in (
            "cell_id",
            "learner_id",
            "ecology",
            "strategic_version",
            "expert_version",
            "expert_pair",
            "assignments",
        )
    }


def _make_specs(seed_count: int, bootstrap_replicates: int) -> list[dict[str, Any]]:
    base_ecologies = f3_ecologies()
    common: list[dict[str, Any]] = []
    for ecology in base_ecologies:
        for expert_version in ("v2", "v3"):
            for learner in LEARNER_IDS:
                item = _cell_spec(ecology, expert_version, learner)
                item.update(
                    {
                        "seeds": list(f3_seeds(STAGE_F3_SEED_START, seed_count)),
                        "payloads": _candidate_payloads(
                            LEARNER_IDS if learner in {"D0", "StageF2_best"} else (learner,)
                        ),
                        "bootstrap_replicates": bootstrap_replicates,
                        "collect_challenges": learner in {"D0", "StageF2_best"}
                        and item["strategic_version"] == "NEW",
                    }
                )
                common.append(item)
    for learner in LEARNER_IDS:
        item = {
            "cell_id": f"{learner}__EXPERT_TRIPLE__v3",
            "learner_id": learner,
            "ecology": "EXPERT_TRIPLE_v3",
            "strategic_version": "NONE",
            "expert_version": "v3",
            "expert_pair": ["SLD_v3", "QB_v3", "HHE_v3"],
            "assignments": [
                list(item)
                for item in permutations(("E", "SLD_v3", "QB_v3", "HHE_v3"))
            ],
            "seeds": list(f3_seeds(STAGE_F3_F9_SEED_START, seed_count)),
            "payloads": _candidate_payloads(
                LEARNER_IDS if learner in {"D0", "StageF2_best"} else (learner,)
            ),
            "bootstrap_replicates": bootstrap_replicates,
            "collect_challenges": False,
        }
        common.append(item)
    return common


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seed-count", type=int, default=STAGE_F3_SEED_COUNT)
    parser.add_argument("--bootstrap-replicates", type=int, default=500)
    parser.add_argument("--output", type=Path, default=Path("runs/strategy_diagnostics/stage_f3"))
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args()
    if args.workers <= 0 or args.seed_count <= 0 or args.bootstrap_replicates <= 0:
        raise ValueError("workers, seed-count, and bootstrap-replicates must be positive")
    checkpoints = _verify_checkpoints()
    output = (
        (ROOT / args.output).resolve()
        if not args.output.is_absolute()
        else args.output.resolve()
    )
    cell_dir = output / "ablation_2x2" / "cells"
    f9_dir = output / "f9_expert_triple" / "cells"
    specs = _make_specs(args.seed_count, args.bootstrap_replicates)
    manifest = {
        "protocol": STAGE_F3_PROTOCOL,
        "status": "RUNNING",
        "ppo_training": False,
        "new_checkpoint": False,
        "promotion": False,
        "base_config": str(BASE_CONFIG),
        "checkpoints": checkpoints,
        "seed_namespace": {
            "ablation_2x2": {"start": STAGE_F3_SEED_START, "count": args.seed_count},
            "f9_expert_triple": {"start": STAGE_F3_F9_SEED_START, "count": args.seed_count},
        },
        "minimum_games_per_learner_cell": 192,
        "bootstrap_replicates": args.bootstrap_replicates,
        "task_count": len(specs),
        "completed_cells": [],
    }
    _write(output / "manifest.json", manifest)
    pending: list[dict[str, Any]] = []
    results: dict[str, dict[str, Any]] = {}
    for spec in specs:
        target_dir = f9_dir if spec["ecology"] == "EXPERT_TRIPLE_v3" else cell_dir
        target = target_dir / f"{spec['cell_id']}.json"
        if args.skip_existing and target.is_file():
            results[str(spec["cell_id"])] = json.loads(target.read_text(encoding="utf-8"))
        else:
            pending.append(spec)
    if pending:
        worker_count = min(args.workers, len(pending))
        with ProcessPoolExecutor(max_workers=worker_count) as executor:
            futures = {executor.submit(_run_cell, spec): spec for spec in pending}
            for index, future in enumerate(as_completed(futures), start=1):
                spec = futures[future]
                result = future.result()
                target_dir = f9_dir if spec["ecology"] == "EXPERT_TRIPLE_v3" else cell_dir
                target = target_dir / f"{spec['cell_id']}.json"
                _write(target, result)
                results[str(spec["cell_id"])] = result
                manifest["completed_cells"] = sorted(results)
                _write(output / "manifest.json", manifest)
                print(
                    json.dumps(
                        {
                            "completed": index,
                            "pending": len(pending) - index,
                            "cell": spec["cell_id"],
                            "games": result["games"],
                            "challenge_records": len(result["challenge_records"]),
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )
    manifest["status"] = "PASS" if len(results) == len(specs) else "INCOMPLETE"
    manifest["completed_cells"] = sorted(results)
    _write(output / "manifest.json", manifest)
    print(
        json.dumps(
            {
                "status": manifest["status"],
                "output": str(output),
                "cells": len(results),
                "expected_cells": len(specs),
            },
            sort_keys=True,
        )
    )
    return 0 if manifest["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
