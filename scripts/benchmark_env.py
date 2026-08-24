"""Benchmark full random four-player games through the semantic engine."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from puerto_rico.core.engine import apply_action, legal_actions, new_game


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--games", type=int, default=1000)
    args = parser.parse_args()
    started = perf_counter()
    decisions = 0
    durations: list[float] = []
    for seed in range(args.games):
        game_started = perf_counter()
        state = new_game(seed=seed, governor=0)
        chooser = random.Random(seed)
        while not state.game_over:
            actions = legal_actions(state, state.current_actor)
            if not actions:
                raise RuntimeError(f"no legal action in benchmark seed={seed}")
            apply_action(state, chooser.choice(actions))
            decisions += 1
        durations.append(perf_counter() - game_started)
    elapsed = perf_counter() - started
    ordered = sorted(durations)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    print(f"games/s={args.games / elapsed:.2f}")
    print(f"decisions/s={decisions / elapsed:.2f}")
    print(f"mean decisions/game={decisions / args.games:.2f}")
    print(f"p50 simulation time/game={median(durations):.6f}s")
    print(f"p95 simulation time/game={p95:.6f}s")
    try:
        import psutil

        print(f"RSS memory={psutil.Process().memory_info().rss / 1024 / 1024:.2f}MiB")
    except ImportError:
        print("RSS memory=unavailable (install psutil for process RSS)")


if __name__ == "__main__":
    main()
