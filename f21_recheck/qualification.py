"""Bounded qualification parts; a service controller is not a 900-second worker."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from experiment_ops.core import Refused, checked, publish, read
from experiment_ops.native import controller_lock, register

from f21_recheck import control, storage
from f21_recheck.protocol import load


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--self-sha256", required=True)
    parser.add_argument("--phase", choices=("replay", "historical", "finish"), required=True)
    parser.add_argument("--table", choices=("E", "M2", "S"))
    parser.add_argument("--index", type=int)
    args = parser.parse_args()
    checked(Path(__file__), args.self_sha256)
    m = load(args.manifest, args.sha256)
    if m["domain"] != "qualification":
        raise Refused("qualification-only recovery")
    root = Path(m["evidence"]) / "qualification_revision02"
    register(root)
    with controller_lock(root):
        storage.exact(m, ("E", "M2", "S"), qualified=True)
        if args.phase == "replay":
            if args.table is None:
                raise Refused("explicit replay table required")
            proof = storage.run_root(m) / "results" / f"replay_{args.table}.json"
            if proof.exists():
                if read(proof) != {
                    "status": "PASS",
                    "table": args.table,
                    "games": 96,
                    "behavior_exact": True,
                }:
                    raise Refused("inherited replay proof differs")
            else:
                control.unit(m, args.manifest, "replay", "--table", args.table)
        elif args.phase == "historical":
            if args.index is None or args.index not in range(24):
                raise Refused("explicit historical block required")
            control.batch(
                m,
                args.manifest,
                [
                    ("old_diagnostic", ["--table", t, "--index", str(args.index)])
                    for t in ("M2", "E")
                ],
            )
        else:
            for t in ("E", "M2", "S"):
                if read(storage.run_root(m) / "results" / f"replay_{t}.json")["games"] != 96:
                    raise Refused("qualification replay incomplete")
            count = 0
            for t in ("M2", "E"):
                for i in range(24):
                    count += len(
                        read(storage.run_root(m) / "old_diagnostics" / f"{t}_{i:03}.json")["rows"]
                    )
            if count != 1920:
                raise Refused("historical extraction incomplete")
            publish(
                root / "qualification_result.json",
                {
                    "status": "PASS",
                    "source_hashes": m["source_hashes"],
                    "inputs": m["inputs"],
                    "games": 288,
                    "replay_games": 288,
                    "historical_diagnostic_games": count,
                    "qualification_orchestrator_sha256": args.self_sha256,
                    "inherited_completed_transactions": 72,
                    "no_recomputed_committed_games": True,
                    "inherited_components": m["inherited_qualification"],
                },
            )
    print(json.dumps({"status": "PASS", "phase": args.phase}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
