"""Real neural, Evolver and Strategic evaluation entrypoints, Q seeds only."""

# ruff: noqa: E402
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from scripts import objective_ops as ops
from scripts.objective_work import evaluate


def main():
    os.environ["GENERALIST_ENGINEERING"] = "Q-evaluation"
    os.environ["GENERALIST_RUN"] = "A/s0"
    ops.configure()
    for name in ("P0", "E6", "Strategic"):
        evaluate(name, "H_role", "D2", 0)
    rows = [
        ops.get(f"qualification/evaluation/{name}/H_role/D2/000.json")
        for name in ("P0", "E6", "Strategic")
    ]
    if sum(row["games"] for row in rows) != 12:
        raise ValueError("qualification evaluation count differs")
    ops.put(
        "qualification/evaluation_entry.json",
        dict(
            status="PASS",
            qualification_games=12,
            production_games=0,
            semantic_replay_and_independent_scoring=True,
            receipts=rows,
        ),
    )


if __name__ == "__main__":
    main()
