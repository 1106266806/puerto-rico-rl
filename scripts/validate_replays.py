"""Validate the structural fields of a JSON replay envelope."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.model import GameConfig
from puerto_rico.core.replay import REPLAY_SCHEMA_VERSION, action_from_dict, state_hash

REQUIRED_FIELDS = {
    "ruleset_version",
    "engine_version",
    "replay_schema_version",
    "action_schema_version",
    "observation_schema_version",
    "seed",
    "requested_governor",
    "initial_governor",
    "seat_configuration",
    "semantic_actions",
    "events",
    "final_scores",
    "state_hash",
}

EXPECTED_METADATA = {
    "ruleset_version": GameConfig().ruleset_version,
    "engine_version": GameConfig().engine_version,
    "replay_schema_version": REPLAY_SCHEMA_VERSION,
    "action_schema_version": GameConfig().action_schema_version,
    "observation_schema_version": GameConfig().observation_schema_version,
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("replay", type=Path, nargs="?")
    args = parser.parse_args()
    if args.replay is None:
        print("replay schema fields=PASS (no file supplied)")
        return
    payload = json.loads(args.replay.read_text(encoding="utf-8"))
    missing = REQUIRED_FIELDS - payload.keys()
    if missing:
        raise SystemExit(f"missing replay fields: {', '.join(sorted(missing))}")
    for field, expected in EXPECTED_METADATA.items():
        if payload[field] != expected:
            raise SystemExit(
                f"replay {field} mismatch: expected={expected!r} actual={payload[field]!r}"
            )
    requested_governor = payload["requested_governor"]
    if requested_governor is not None:
        requested_governor = int(requested_governor)
    state = new_game(seed=int(payload["seed"]), governor=requested_governor)
    if state.initial_governor != int(payload["initial_governor"]):
        raise SystemExit(
            "replay initial_governor mismatch: "
            f"expected={payload['initial_governor']} actual={state.initial_governor}"
        )
    for action_payload in payload["semantic_actions"]:
        apply_action(state, action_from_dict(action_payload))
    actual_hash = state_hash(state)
    if actual_hash != payload["state_hash"]:
        raise SystemExit(
            f"replay state hash mismatch: expected={payload['state_hash']} actual={actual_hash}"
        )
    print(f"replay={args.replay} fields=PASS state_hash=PASS")


if __name__ == "__main__":
    main()
