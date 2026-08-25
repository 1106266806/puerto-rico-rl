"""Seat-rotated heuristic-vs-random baseline for acceptance evidence."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puerto_rico.bots.heuristic_bot import HeuristicBot  # noqa: E402
from puerto_rico.bots.random_bot import RandomBot  # noqa: E402
from puerto_rico.rl.env import PuertoRicoEnv  # noqa: E402


def main() -> None:
    games = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    first_places: Counter[str] = Counter()
    rank_distribution: Counter[int] = Counter()
    score_totals: Counter[int] = Counter()
    seat_first_places: Counter[int] = Counter()
    for game_index in range(games):
        seed = game_index
        heuristic_seat = game_index % 4
        policies = {
            seat: (
                HeuristicBot()
                if seat == heuristic_seat
                else RandomBot(seed=seed * 101 + seat)
            )
            for seat in range(4)
        }
        env = PuertoRicoEnv()
        env.reset(seed=seed)
        decisions = 0
        while not env.done:
            actor = env.agent_selection
            decision = env.state.pending_decision if env.state is not None else None
            if decision is None:
                raise RuntimeError("active environment has no decision")
            action_id = policies[actor].act(
                env.observe(actor), decision, env.action_mask(actor)
            )
            env.step(action_id)
            decisions += 1
            if decisions > 5000:
                raise RuntimeError(f"game did not terminate seed={seed}")
        rank = 1
        for group in env.ranking_groups:
            if heuristic_seat in group:
                break
            rank += len(group)
        score = env.final_scores[heuristic_seat]
        rank_distribution[rank] += 1
        score_totals[heuristic_seat] += score
        if rank == 1:
            first_places["heuristic"] += 1
            seat_first_places[heuristic_seat] += 1
        else:
            first_places["random"] += 1
    print(
        json.dumps(
            {
                "games": games,
                "heuristic_first_place_rate": first_places["heuristic"] / games,
                "heuristic_average_score": sum(score_totals.values()) / games,
                "heuristic_rank_distribution": dict(sorted(rank_distribution.items())),
                "heuristic_first_place_by_seat": dict(sorted(seat_first_places.items())),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
