"""Bounded registered development checks; never launches a full qualification."""

from __future__ import annotations

import argparse
import json
import os
import time

from scripts import training_process_safety as native
from scripts.f55_context import DEVELOPMENT_END, ENGINEERING, REPAIR_END, WORKSPACE
from scripts.f55_deadline import arm_native_deadline
from scripts.f55_native import register, run_command
from scripts.f55_protocol import agent_configuration, env, publish


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--seconds", type=float, default=900)
    parser.add_argument("--phase", choices=("repair", "execution"), default="repair")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.label.replace("_", "").isalnum() or not 0 < args.seconds <= 3600:
        raise ValueError("invalid bounded development request")
    agent_configuration(args.phase)
    finish = min(
        time.time() + args.seconds, REPAIR_END if args.phase == "repair" else DEVELOPMENT_END
    )
    arm_native_deadline(finish + 15)
    own = native.identity(os.getpid())
    if own is None:
        raise RuntimeError("development writer identity unknown")
    register(own, "development/" + args.label)
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        raise ValueError("command required")
    environment = env()
    environment["F55_PHASE_FINISH"] = str(finish)
    environment["F42_PHASE_FINISH"] = str(finish)
    if "pytest" in command:
        from scripts.f55_validation import qualification_environment

        evidence = ENGINEERING / "development" / args.label / "pytest_events.jsonl"
        environment = qualification_environment("TARGETED", evidence, finish)
        (WORKSPACE / "runs/f55t").mkdir(parents=True, exist_ok=True)
    if args.label.startswith("collection"):
        environment["F55_RECORD_COLLECTION"] = "1"
    result = run_command(command, args.label, finish, environment)
    publish(ENGINEERING / "development" / args.label / "wrapper_result.json", result)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
