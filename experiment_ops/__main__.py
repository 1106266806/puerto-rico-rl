"""Engineering-only CLI; reads never register a writer or import training modules."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, Refused, checked, load, read, sha


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="group", required=True)
    closeout = sub.add_parser("closeout")
    closeout.add_argument("action", choices=("inspect", "seal", "verify-exit", "archive"))
    closeout.add_argument("--manifest", required=True, type=Path)
    closeout.add_argument("--sha256", required=True)
    closeout.add_argument("--kind", choices=("prompts", "reports"))
    closeout.add_argument("--title")
    closeout.add_argument("--content", type=Path)
    closeout.add_argument("--content-sha256")
    revision = sub.add_parser("revision")
    revision.add_argument("action", choices=("start", "pending", "claim", "respond", "advance"))
    revision.add_argument("--spec", required=True, type=Path)
    revision.add_argument("--sha256", required=True)
    revision.add_argument("--root", required=True, type=Path)
    revision.add_argument("--request", type=Path)
    revision.add_argument("--reason")
    args = parser.parse_args()
    result: dict[str, Any]
    if args.group == "closeout":
        from experiment_ops import closeout as closing

        value = load(args.manifest, args.sha256)
        if args.action == "inspect":
            result = closing.inspect(value)
        elif args.action == "verify-exit":
            from experiment_ops.native import verify_exit

            Deadline(float(value["window"]["hard_end"]))
            result = verify_exit(
                [Path(p) for p in value["scope_roots"]],
                value["locks"],
                value.get("nonprocess_test_inputs", []),
            )
            result["manifest_sha256"] = sha(args.manifest)
        else:
            from experiment_ops.native import register

            Deadline(float(value["window"]["content_end"]))
            register(Path(value["evidence_root"]))
            if args.action == "seal":
                result = closing.seal(value, args.sha256, args.manifest)
            else:
                if None in (args.kind, args.title, args.content, args.content_sha256):
                    raise Refused("archive requires kind/title/content/content-sha256")
                checked(args.content, args.content_sha256)
                target = closing.archive(
                    Path(value["repository"]),
                    args.kind,
                    args.title,
                    args.content.read_bytes(),
                    value["operation_id"],
                )
                result = {"status": "PASS", "path": str(target), "sha256": sha(target)}
    else:
        from experiment_ops import revision as recovery

        checked(args.spec, args.sha256)
        spec = read(args.spec)
        if args.action == "pending":
            result = {
                "status": "READONLY",
                "requests": [str(p) for p in recovery.pending(args.root)],
            }
        else:
            from experiment_ops.native import controller_lock, register

            Deadline(
                float(
                    spec["window"][
                        "network_end" if args.action in ("claim", "respond") else "compute_end"
                    ]
                )
            )
            with controller_lock(args.root):
                if args.action == "start":
                    result = recovery.start(spec, args.root)
                else:
                    if sha(args.spec) != sha(args.root / "spec.json"):
                        raise Refused("revision original spec binding mismatch")
                    register(args.root)
                    if args.action == "advance":
                        result = recovery.advance(args.root)
                    elif args.action == "claim":
                        result = recovery.claim(args.root, args.request)
                    else:
                        result = recovery.respond(args.root, args.request, args.reason)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return (
        0
        if result["status"]
        in {
            "PASS",
            "READONLY",
            "COMPLETE",
            "NO_REVISION_REQUIRED",
            "PENDING_AGENT",
            "CLAIMED",
            "READY_FOR_ORIGINAL_GATE",
        }
        else 2
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Refused, OSError, ValueError, KeyError, TypeError, TimeoutError) as error:
        print(json.dumps({"status": "REFUSED", "error": str(error)}, ensure_ascii=False))
        sys.exit(2)
