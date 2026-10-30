"""One fixed-search entry point: inspect, qualify, run, and bounded internal units."""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, read
from experiment_ops.native import register
from f21_lr_retention import guard

from finite_search.runtime import arm_resource_watch, load


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action", choices=("preflight", "qualify", "run", "status", "_worker", "_driver")
    )
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--kind", default="")
    p.add_argument("--model", default="s0M")
    p.add_argument("--table", default="S")
    p.add_argument("--split", default="DEV")
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--seat", type=int, default=0)
    p.add_argument("--enhanced", action="store_true")
    p.add_argument("--seconds", type=int, default=10)
    args = p.parse_args()
    if args.action == "status":
        m = read(args.manifest)
        from experiment_ops.core import checked

        checked(args.manifest, args.sha256)
        root = Path(m["evidence"])
        print(
            json.dumps(
                {
                    "index": read(root / "control_index.json"),
                    "events": [read(q) for q in sorted((root / "events").glob("*.json"))[-3:]],
                    "pending": [
                        str(q)
                        for q in (root / "requests").rglob("request.json")
                        if not (q.parent / "response.json").exists()
                    ],
                }
            )
        )
        return 0
    if args.action == "_worker":
        guard.arm(float(read(args.manifest)["window"]["compute_end"]))
    m = load(args.manifest, args.sha256)
    os.environ["OPS_REGISTER_ROOT"] = str(Path(m["evidence"]) / "registered")
    register(Path(m["evidence"]) / "registered")
    if args.action == "preflight":
        from finite_search.control import preflight

        result = preflight(m)
    elif args.action == "qualify":
        from finite_search.control import qualification

        result = qualification(m, args.manifest, args.sha256)
    elif args.action == "run":
        from finite_search.control import launch

        result = launch(m, args.manifest, args.sha256)
    elif args.action == "_driver":
        from finite_search.control import driver

        result = driver(m, args.manifest, args.sha256)
    else:
        watcher = arm_resource_watch(m["window"]["compute_end"])
        try:
            result = worker(m, args)
        finally:
            watcher.set()
            guard.finished()
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 0 if result["status"] in ("PASS", "COMPLETE", "COMMITTED", "CANDIDATE_PASS") else 2


def worker(m: dict[str, Any], args: Any) -> dict[str, Any]:
    from finite_search import work

    lease = Deadline(m["window"]["compute_end"] - 30, 870)
    if args.kind == "assets":
        from f21_recheck.worker import assetcheck

        result = assetcheck(m, m["models"])
    elif args.kind == "contexts":
        guard.ready()
        work.select_contexts(m, lease)
        result = {"status": "COMMITTED", "contexts": 108}
    elif args.kind == "game":
        if (
            args.model not in m["models"]
            or args.table not in work.TABLES
            or args.seat not in range(4)
        ):
            raise ValueError("unregistered game key")
        work.game(
            m, args.model, args.table, args.split, args.index, args.seat, args.enhanced, lease
        )
        result = {"status": "COMMITTED"}
    elif args.kind == "analysis":
        work.analyze(m, args.index, args.seconds, lease)
        result = {"status": "COMMITTED"}
    elif args.kind == "independent":
        work.independent(m, args.index, lease)
        result = {"status": "COMMITTED"}
    elif args.kind == "replay":
        guard.ready()
        from finite_search.verify import replay_game

        replay_game(
            m, args.model, args.table, args.split, args.index, args.seat, args.enhanced, lease
        )
        result = {"status": "COMMITTED"}
    elif args.kind == "statistics":
        guard.ready()
        from finite_search.verify import summarize

        result = summarize(m, lease)
    else:
        raise ValueError("unregistered worker kind")
    return result


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BaseException as error:
        guard.finished()
        if isinstance(error, SystemExit):
            raise
        print(
            json.dumps(
                {"status": "REFUSED", "error": repr(error), "traceback": traceback.format_exc()},
                ensure_ascii=False,
            )
        )
        sys.exit(2)
