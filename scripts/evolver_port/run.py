"""Run the converted Python Evolver without Excel or third-party dependencies."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from .build import load, prepare


def play(
    build: Path, seed: int = 0, players: int = 4, rows: list[int] | None = None
) -> dict[str, Any]:
    """Run existing evolved opponents, optionally fixing each seat's XLS DNA row."""
    started = time.perf_counter()
    engine = load(build, seed)
    prepare(engine, players)
    if rows is None:
        engine.call("play_one_game", players)
    else:
        if len(rows) != players or any(not 6 <= row <= 2005 for row in rows):
            raise ValueError("Supply one XLS row (6..2005) per seat")
        for seat, row in enumerate(rows, 1):
            sheet = f"P{seat}"
            engine.globals["strcomputer_phase_list"].ref([seat]).set(
                engine.cells[sheet, row, 1].value
            )
            for offset, family in enumerate(
                ("role", "manning", "buy_building", "choose_plantation")
            ):
                for phase in range(1, 4):
                    col = 3 + offset * 6 + (phase - 1) * 2
                    engine.globals[f"strcomputer_{family}_phases"].ref([seat, phase]).set(
                        engine.cells[sheet, row, col].value
                    )
        engine.call("play_game")
    scores = [engine.globals["intfinal_scores"].ref([i]).value for i in range(1, players + 1)]
    return {
        "seed": seed,
        "players": players,
        "dna_rows": rows,
        "scores": scores,
        "legacy_winner": engine.globals["intwinning_player"].value,
        "rounds": engine.globals["intturn_number"].value,
        "terminal": bool(engine.globals["blngame_over"].value),
        "random_draws": len(engine.draws),
        "seconds": time.perf_counter() - started,
        "training_pool_admitted": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--players", type=int, choices=(3, 4, 5), default=4)
    parser.add_argument("--rows", type=int, nargs="+")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.games < 1:
        parser.error("--games must be positive")
    results = []
    for index in range(args.games):
        result = play(args.build, args.seed + index, args.players, args.rows)
        results.append(result)
        print(json.dumps(result), flush=True)
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(results, stream, indent=2)


if __name__ == "__main__":
    main()
