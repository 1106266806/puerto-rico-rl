"""Export one Stage E battle as local JSON replay and Markdown report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from puerto_rico.rl.battle_report import play_battle, render_markdown, write_battle_report
from puerto_rico.rl.crossplay import load_model_policies
from puerto_rico.rl.stage_e import HistoricalPolicyPool


def _tokens(protocol: str) -> tuple[str, ...]:
    raw = tuple(item for item in protocol.split("+") if item)
    if len(raw) == 2 and len(raw[1]) == 3 and all(char in "RSABC" for char in raw[1]):
        raw = (raw[0],) + tuple(raw[1])
    if len(raw) != 4:
        raise ValueError("battle protocol must contain four policy tokens")
    return raw


def _labels(tokens: tuple[str, ...]) -> tuple[str, ...]:
    labels = [tokens[0]]
    counters = {"R": 0, "S": 0}
    for token in tokens[1:]:
        if token == "R":
            labels.append(f"RandomBot{counters['R']}")
            counters["R"] += 1
        elif token == "S":
            labels.append(f"StrategicHeuristicBot{counters['S']}")
            counters["S"] += 1
        else:
            labels.append(token)
    return tuple(labels)


def _payloads(
    pool: HistoricalPolicyPool,
    checkpoint: Path,
    tokens: tuple[str, ...],
) -> list[dict[str, str]]:
    payloads = [
        {
            "id": tokens[0],
            "checkpoint": str(checkpoint),
            "config": "configs/ppo_stage_c.json",
        }
    ]
    seen = {tokens[0]}
    for token in tokens[1:]:
        if token in {"R", "S"} or token in seen:
            continue
        snapshot = pool.get(token)
        payloads.append(
            {
                "id": snapshot.snapshot_id,
                "checkpoint": snapshot.checkpoint,
                "config": snapshot.config,
            }
        )
        seen.add(token)
    return payloads


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, default=None)
    parser.add_argument("--game-id", type=str, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--protocol", type=str, default=None)
    parser.add_argument("--checkpoint", type=Path, default=None)
    parser.add_argument("--stage-config", type=Path, default=Path("configs/ppo_stage_e.json"))
    parser.add_argument("--pool-state", type=Path, default=None)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runs/game_reports/stage_e"),
    )
    parser.add_argument("--permutation-index", type=int, default=0)
    args = parser.parse_args()

    if args.replay is not None:
        payload = json.loads(args.replay.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("battle replay must contain an object")
        output_dir = args.output_dir if args.output_dir else args.replay.parent
        output_dir.mkdir(parents=True, exist_ok=True)
        game_id = str(payload.get("game_id", args.replay.stem))
        markdown_path = output_dir / f"{game_id}.md"
        markdown_path.write_text(render_markdown(payload), encoding="utf-8")
        print(f"markdown={markdown_path}")
        return 0

    if args.game_id is None or args.seed is None or args.protocol is None:
        raise ValueError("new battle reports require --game-id, --seed, and --protocol")
    if args.checkpoint is None:
        raise ValueError("new battle reports require --checkpoint")
    if not args.checkpoint.exists():
        raise FileNotFoundError(f"battle checkpoint does not exist: {args.checkpoint}")
    stage_config: dict[str, Any] = json.loads(args.stage_config.read_text(encoding="utf-8"))
    pool = (
        HistoricalPolicyPool.load(args.pool_state)
        if args.pool_state is not None
        else HistoricalPolicyPool.from_stage_config(stage_config)
    )
    pool.assert_integrity()
    tokens = _tokens(args.protocol)
    labels = _labels(tokens)
    policies = load_model_policies(_payloads(pool, args.checkpoint, tokens))
    payload = play_battle(
        game_id=args.game_id,
        seed=args.seed,
        labels=labels,
        policies=policies,
        permutation_index=args.permutation_index,
    )
    json_path, markdown_path = write_battle_report(payload, args.output_dir)
    print(f"json={json_path}")
    print(f"markdown={markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
