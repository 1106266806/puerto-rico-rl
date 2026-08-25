"""Validate semantic-action replay in two independent Python processes."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from puerto_rico.core.engine import apply_action, legal_actions, new_game  # noqa: E402
from puerto_rico.core.replay import (  # noqa: E402
    action_from_dict,
    action_to_dict,
    state_hash,
)


def _make_replay_payload(seed: int) -> tuple[dict[str, Any], str, int]:
    state = new_game(seed=seed, governor=0)
    chooser = random.Random(seed)
    actions: list[dict[str, Any]] = []
    while not state.game_over:
        if state.current_actor is None:
            raise RuntimeError("replay reached a non-terminal state without an actor")
        available = legal_actions(state, state.current_actor)
        if not available:
            raise RuntimeError("replay reached a decision with no legal actions")
        action = chooser.choice(available)
        apply_action(state, action)
        actions.append(action_to_dict(action))
    return {"seed": seed, "governor": 0, "actions": actions}, state_hash(state), len(actions)


def _child_digest() -> None:
    payload = json.load(sys.stdin)
    state = new_game(seed=int(payload["seed"]), governor=int(payload["governor"]))
    for action_payload in payload["actions"]:
        apply_action(state, action_from_dict(action_payload))
    if not state.game_over:
        raise RuntimeError("child replay did not reach terminal state")
    print(state_hash(state))


def _run_child(payload: dict[str, Any]) -> str:
    child_env = os.environ.copy()
    previous_pythonpath = child_env.get("PYTHONPATH")
    child_env["PYTHONPATH"] = (
        str(SRC)
        if not previous_pythonpath
        else str(SRC) + os.pathsep + previous_pythonpath
    )
    completed = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--child"],
        cwd=ROOT,
        env=child_env,
        input=json.dumps(payload, sort_keys=True),
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    lines = completed.stdout.splitlines()
    if not lines:
        raise RuntimeError("child replay produced no digest")
    return lines[-1].strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--games", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    if args.child:
        _child_digest()
        return
    if args.games <= 0:
        raise SystemExit("--games must be positive")

    total_decisions = 0
    for seed in range(args.seed, args.seed + args.games):
        payload, expected_digest, decisions = _make_replay_payload(seed)
        digest_a = _run_child(payload)
        digest_b = _run_child(payload)
        if digest_a != digest_b or digest_a != expected_digest:
            raise RuntimeError(
                f"cross-process replay mismatch seed={seed}: "
                f"expected={expected_digest} process_a={digest_a} process_b={digest_b}"
            )
        total_decisions += decisions
    print(
        f"cross-process replay games={args.games} seed={args.seed} "
        f"decisions={total_decisions} digest=sha256 status=PASS"
    )


if __name__ == "__main__":
    main()
