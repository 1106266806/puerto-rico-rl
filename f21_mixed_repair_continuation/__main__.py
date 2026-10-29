"""Manifest-bound evaluation-only expert retention and mixed tables."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, publish, read
from f21_lr_retention import guard
from f21_mixed_repair.protocol import environment

from f21_mixed_repair_continuation import control
from f21_mixed_repair_continuation.protocol import load


def status(m: dict[str, Any]) -> dict[str, Any]:
    root = Path(m["evidence"])
    events = sorted((root / m["domain"] / "events").glob("*.json"))
    pending = [
        str(p)
        for p in (root / "repairs").rglob("request.json")
        if not (p.parent / "response.json").exists()
    ]
    return {
        "status": "READONLY",
        "pending": pending,
        "last_event": read(events[-1]) if events else None,
        "result": read(root / "main/driver_result.json")
        if (root / "main/driver_result.json").exists()
        else None,
    }


def support_gate(m: dict[str, Any]) -> None:
    import subprocess

    repo = Path(m["support_repository"])
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-B", "gate.py"], cwd=repo, capture_output=True, timeout=120
    )
    if result.returncode:
        error = result.stderr.decode("utf8", errors="replace")
        issue = (
            "output_encoding"
            if "UnicodeEncodeError" in error
            else "control_inventory_namespace"
            if ("source:" in error or "dependency hidden" in error)
            else "startup_argv"
            if "CalledProcessError" in error and "subprocess.run(build(args)" in error
            else "UNKNOWN"
        )
        print(
            json.dumps(
                {"status": "REFUSED", "phase": "SUPPORT_GATE", "issue": issue, "stderr": error},
                ensure_ascii=False,
            ),
            flush=True,
        )
        raise SystemExit(2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "preflight",
            "qualify",
            "run",
            "status",
            "_driver",
            "_observer",
            "_worker",
            "_support_driver",
        ),
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--kind")
    parser.add_argument("--label")
    parser.add_argument("--arm", choices=("C", "M"))
    parser.add_argument("--rep", type=int)
    parser.add_argument("--target", type=int)
    parser.add_argument("--split", choices=("DEV", "HOLDOUT", "qualification"))
    parser.add_argument("--model")
    parser.add_argument("--table")
    parser.add_argument("--index", type=int)
    parser.add_argument("--fail-at", default="", choices=("", "before_commit", "after_commit"))
    args = parser.parse_args()
    if args.action == "_worker":
        # Arm before Torch imports or model/state loading.
        raw = read(args.manifest)
        guard.arm(float(raw["window"]["compute_end"]))
    m = load(args.manifest, args.sha256)
    if args.action == "_worker" and m["domain"] == "main":
        support_gate(m)
    environment(Path(m["repository"]))
    result: dict[str, Any]
    if args.action == "status":
        result = status(m)
    elif args.action == "preflight":
        result = control.preflight(m, args.manifest, args.proof)
    elif args.action == "qualify":
        from f21_mixed_repair_continuation.qualification import qualify

        result = qualify(m, args.manifest)
    elif args.action == "run":
        if m["domain"] != "main":
            raise Refused("formal main domain required")
        from experiment_ops.native import register

        outer = Path(m["evidence"]) / "outer_launch_claim.json"
        if outer.exists():
            raise Refused("outer service already claimed; duplicate run refused")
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
        control.batch(m, args.manifest, [("supportcheck", [])])
        result = {"status": "PASS", "production_repair_entry": True, "scientific_dispatch": False}
    else:
        from f21_mixed_repair.worker import execute

        result = (
            {"status": "PASS", "support_checked": True, "scientific_dispatch": False}
            if args.kind == "supportcheck"
            else execute(m, args)
        )
        guard.finished()
    if args.output:
        publish(args.output, result)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return (
        0
        if result["status"]
        in ("PASS", "ACCEPTED", "CANDIDATE_PASS", "COMPLETE", "READONLY", "INHERITED", "COMMITTED")
        else 2
    )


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
