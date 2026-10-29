"""Manifest-bound fixed-model recheck and read-only status."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, publish, read
from f21_lr_retention import guard
from f21_mixed_repair_continuation.__main__ import support_gate

from f21_recheck import control
from f21_recheck.protocol import environment, load


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action",
        choices=(
            "preflight",
            "qualify",
            "run",
            "status",
            "_worker",
            "_observer",
            "_driver",
            "_support_driver",
        ),
    )
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--proof", type=Path)
    p.add_argument("--output", type=Path)
    for name in ("kind", "model", "table", "split"):
        p.add_argument("--" + name)
    p.add_argument("--index", type=int)
    p.add_argument("--fail-at", default="", choices=("", "before_commit", "after_commit"))
    args = p.parse_args()
    if args.action == "_worker":
        guard.arm(float(read(args.manifest)["window"]["compute_end"]))
    m = load(args.manifest, args.sha256)
    environment(Path(m["repository"]))
    result: dict[str, Any]
    if args.action == "status":
        root = Path(m["evidence"])
        events = sorted((root / "main/events").glob("*.json"))
        result = {
            "status": "READONLY",
            "last_event": read(events[-1]) if events else None,
            "pending": [
                str(q)
                for q in (root / "repairs").rglob("request.json")
                if not (q.parent / "response.json").exists()
            ],
        }
    elif args.action == "preflight":
        result = control.preflight(m, args.manifest, args.proof)
    elif args.action == "qualify":
        result = control.qualification(m, args.manifest)
    elif args.action == "run":
        if m["domain"] != "main":
            raise Refused("main domain required")
        from experiment_ops.native import register

        outer = Path(m["evidence"]) / "outer_launch_claim.json"
        if outer.exists():
            raise Refused("outer already claimed")
        publish(
            outer,
            {
                "identity": register(Path(m["evidence"])),
                "manifest": str(args.manifest),
                "sha256": args.sha256,
            },
        )
        code = control.envelope(m, args.manifest, "_observer", m["window"]["observer_end"])
        result = {"status": "COMPLETE" if code == 0 else "INCOMPLETE", "exit_code": code}
        publish(Path(m["evidence"]) / "observer_external_exit.json", result)
        publish(Path(m["evidence"]) / "formal_outer_result.json", result)
    elif args.action == "_observer":
        code = control.envelope(m, args.manifest, "_driver", m["window"]["writer_end"])
        result = {"status": "COMPLETE" if code == 0 else "INCOMPLETE", "exit_code": code}
        publish(Path(m["evidence"]) / "driver_external_exit.json", result)
    elif args.action == "_driver":
        return control.driver(m, args.manifest)
    elif args.action == "_support_driver":
        control.unit(m, args.manifest, "supportcheck")
        result = {"status": "PASS", "scientific_dispatch": False}
    else:
        support_gate(m)
        if args.kind == "supportcheck":
            result = {"status": "PASS", "scientific_dispatch": False}
        else:
            from f21_recheck import science, worker

            tables = tuple((args.table or "E,M2,S").split(","))
            if args.kind == "assetcheck":
                result = worker.assetcheck(m, [args.model])
            elif args.kind == "evaluate":
                result = science.evaluate(
                    m, args.split, args.model, args.table, args.index, fail_at=args.fail_at
                )
            elif args.kind == "replay":
                result = worker.replay(m, args.table, m["domain"] == "qualification")
            elif args.kind in ("statistics", "verify"):
                result = worker.stats(m, tables, args.kind == "verify")
            elif args.kind == "old_diagnostic":
                result = worker.old_diagnostic(m, args.table, args.index)
            elif args.kind == "diagnostics":
                result = worker.diagnostic_summary(m)
            else:
                raise Refused("unregistered inference-only worker")
        guard.finished()
    if args.output:
        publish(args.output, result)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return (
        0
        if result["status"]
        in ("PASS", "ACCEPTED", "CANDIDATE_PASS", "COMPLETE", "READONLY", "COMMITTED", "INHERITED")
        else 2
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BaseException as exc:
        guard.finished()
        if isinstance(exc, SystemExit):
            raise
        print(
            json.dumps(
                {"status": "REFUSED", "error": repr(exc), "traceback": traceback.format_exc()},
                ensure_ascii=False,
            )
        )
        sys.exit(2)
