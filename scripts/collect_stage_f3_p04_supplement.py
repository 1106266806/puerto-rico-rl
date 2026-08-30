"""Collect an additional real-replay sample for the Stage F.3 P04 audit.

The main F3 table deliberately keeps challenge collection compact.  P04 is
rare in natural play, so this supplement uses a disjoint seed namespace and
collects only P04-tagged records from the same legal replay protocol.  It does
not construct or mutate game states and does not train or alter checkpoints.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.stage_f3 import (
    STAGE_F3_PROTOCOL,
    F3Ecology,
    f3_assignments,
    f3_ecologies,
    f3_seeds,
    play_f3_diagnostic_game,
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
SUPPLEMENT_SEED_START = 102_010_000
DEFAULT_SEED_COUNT = 24


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _candidate_payload(learner: str) -> dict[str, str]:
    path, _expected = CHECKPOINTS[learner]
    return {"id": learner, "checkpoint": str(path), "config": str(BASE_CONFIG)}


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


def _p04_record(record: Mapping[str, Any]) -> bool:
    tags = record.get("tags", [])
    return str(record.get("tag")) == "P04_MARKET_RESET" or (
        isinstance(tags, list) and "P04_MARKET_RESET" in tags
    )


def _worker(spec: Mapping[str, Any]) -> dict[str, Any]:
    learner = str(spec["learner_id"])
    ecology = cast(F3Ecology, spec["ecology"])
    expert_version = str(spec["expert_version"])
    seeds = tuple(int(value) for value in spec["seeds"])
    models = load_model_policies(
        [_candidate_payload(label) for label in ("D0", "StageF_best", "StageF2_best")]
    )
    assignments = f3_assignments(ecology, expert_version=expert_version)
    records: list[dict[str, Any]] = []
    challenge_counts: Counter[str] = Counter()
    p03_counts: Counter[str] = Counter()
    games = 0
    for seed in seeds:
        for permutation_index, assignment in enumerate(assignments):
            result = play_f3_diagnostic_game(
                seed=seed,
                permutation_index=permutation_index,
                labels=assignment,
                learner_id=learner,
                ecology=ecology.name,
                model_policies=models,
                collect_challenges=True,
                collect_p04_only=True,
            )
            games += 1
            challenge_counts.update(
                {str(key): int(value) for key, value in result["challenge_counts"].items()}
            )
            p03_counts.update(
                {str(key): int(value) for key, value in result["p03_counts"].items()}
            )
            records.extend(
                cast(
                    list[dict[str, Any]],
                    [
                        record
                        for record in result["challenge_records"]
                        if _p04_record(cast(Mapping[str, Any], record))
                    ],
                )
            )
    return {
        "learner_id": learner,
        "ecology": ecology.name,
        "expert_version": expert_version,
        "seeds": list(seeds),
        "games": games,
        "challenge_counts": dict(sorted(challenge_counts.items())),
        "p03_counts": dict(sorted(p03_counts.items())),
        "records": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seed-count", type=int, default=DEFAULT_SEED_COUNT)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("runs/strategy_diagnostics/stage_f3/supplemental_p04.json"),
    )
    args = parser.parse_args()
    if args.workers <= 0 or args.seed_count <= 0:
        raise ValueError("workers and seed-count must be positive")
    checkpoints = _verify_checkpoints()
    output = (
        (ROOT / args.output).resolve()
        if not args.output.is_absolute()
        else args.output.resolve()
    )
    ecologies = tuple(
        ecology
        for ecology in f3_ecologies()
        if ecology.strategic_label == "StrategicHeuristicBot"
    )
    specs = [
        {
            "learner_id": learner,
            "ecology": ecology,
            "expert_version": "v3",
            "seeds": list(f3_seeds(SUPPLEMENT_SEED_START, args.seed_count)),
        }
        for learner in ("D0", "StageF2_best")
        for ecology in ecologies
    ]
    results: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=min(args.workers, len(specs))) as executor:
        futures = [executor.submit(_worker, spec) for spec in specs]
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            print(
                json.dumps(
                    {
                        "learner_id": result["learner_id"],
                        "ecology": result["ecology"],
                        "games": result["games"],
                        "p04": result["challenge_counts"].get("P04_MARKET_RESET", 0),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
    records = [record for result in results for record in result["records"]]
    challenge_counts_by_learner: dict[str, dict[str, int]] = {}
    p03_counts_by_learner: dict[str, dict[str, int]] = {}
    for learner in ("D0", "StageF2_best"):
        challenge_counter: Counter[str] = Counter()
        p03_counter: Counter[str] = Counter()
        for result in results:
            if result["learner_id"] == learner:
                challenge_counter.update(result["challenge_counts"])
                p03_counter.update(result["p03_counts"])
        challenge_counts_by_learner[learner] = dict(sorted(challenge_counter.items()))
        p03_counts_by_learner[learner] = dict(sorted(p03_counter.items()))
    payload = {
        "protocol": STAGE_F3_PROTOCOL,
        "supplement": "P04_MARKET_RESET",
        "ppo_training": False,
        "new_checkpoint": False,
        "promotion": False,
        "checkpoints": checkpoints,
        "base_config": str(BASE_CONFIG),
        "seed_namespace": {"start": SUPPLEMENT_SEED_START, "count": args.seed_count},
        "ecologies": [ecology.to_dict() for ecology in ecologies],
        "expert_version": "v3",
        "games": sum(int(result["games"]) for result in results),
        "challenge_counts_by_learner": challenge_counts_by_learner,
        "p03_counts_by_learner": p03_counts_by_learner,
        "records": records,
        "workers": args.workers,
        "status": "PASS" if len(records) > 0 else "INSUFFICIENT_EVIDENCE",
    }
    _write(output, payload)
    print(
        json.dumps(
            {
                "status": payload["status"],
                "output": str(output),
                "games": payload["games"],
                "p04_records": len(records),
                "p04_counts": {
                    learner: counts.get("P04_MARKET_RESET", 0)
                    for learner, counts in challenge_counts_by_learner.items()
                },
            },
            sort_keys=True,
        )
    )
    return 0 if payload["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
