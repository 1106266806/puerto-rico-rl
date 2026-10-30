"""Audit every imported DNA row and run reproducibility/coverage checks."""

from __future__ import annotations

import argparse
import collections
import json
import time
from pathlib import Path
from typing import Any

from .build import digest, extract, load, prepare
from .compiler import EXCLUDED, Compiler, parse_modules
from .excel_reference import TRACED
from .run import play
from .runtime import cstr


def audit(workbook: Path, build: Path, games: int) -> dict[str, Any]:
    sources, sheets = extract(workbook)
    saved = json.loads((build / "sheets.json").read_text(encoding="utf-8"))
    assert sheets == saved, "Worksheet import differs from the original XLS"
    globals_, procedures = parse_modules(sources)
    procedures = [
        p for p in procedures if p.module != "Many_Plays.bas" or p.name == "play_one_game"
    ]
    globals_ = [d for d in globals_ if d.name not in ("strdna", "intdna_scores")]
    code, mapping = Compiler(globals_, procedures).compile()
    assert code == (build / "evolver_generated.py").read_text(encoding="utf-8")
    assert json.loads(json.dumps(mapping)) == json.loads((build / "source_map.json").read_text())
    dna = []
    for seat in range(1, 6):
        rows = sheets[f"P{seat}"]
        count = int(rows[0][4])
        assert count == 2000 and len(rows) == 2005
        chromosomes = [[cstr(value) for value in row[:25:2]] for row in rows[5:]]
        assert all(len(row) == 13 and all(row) for row in chromosomes)
        assert all(len(row[0]) == 12 for row in chromosomes)
        assert all(len(value) == 46 for row in chromosomes for value in row[1:4])
        dna.append(
            {
                "sheet": f"P{seat}",
                "strategies": count,
                "chromosomes": count * 13,
                "unique_strategies": len(set(map(tuple, chromosomes))),
            }
        )
    # Observe all procedures, not only the differential-oracle subset.
    names = {p.name for p in procedures} - EXCLUDED
    seen: collections.Counter[str] = collections.Counter()
    started = time.perf_counter()
    results = []
    for seed in range(games):
        engine = load(build, seed)
        # Count calls cheaply without storing thousands of full snapshots per game.
        engine.on_record = lambda name: seen.update([name])
        prepare(engine)
        engine.call("play_one_game", 4)
        assert engine.globals["blngame_over"].value
        scores = [engine.globals["intfinal_scores"].ref([i]).value for i in range(1, 5)]
        assert all(score >= 0 for score in scores)
        results.append(
            {"seed": seed, "scores": scores, "rounds": engine.globals["intturn_number"].value}
        )
    repeated = []
    for seed in (0, 1, 7, 23):
        first, second = load(build, seed), load(build, seed)
        for engine in (first, second):
            prepare(engine)
            engine.traced = TRACED
            engine.call("play_one_game", 4)
        assert first.draws == second.draws and first.trace == second.trace
        assert {k: v.value for k, v in first.cells.items()} == {
            k: v.value for k, v in second.cells.items()
        }
        repeated.append(
            {"seed": seed, "events": len(first.trace), "exact_state_and_decision_replay": True}
        )
    fixed = [
        play(build, seed=1, players=n, rows=[row] * n) for n in (3, 4, 5) for row in (6, 1005, 2005)
    ]
    assert all(result["terminal"] for result in fixed)
    helper = load(build)
    helper.on_record = lambda name: seen.update([name])
    prepare(helper)
    # Retain the legacy helper even though current shipping uses the combined chooser.
    assert helper.call("intdecide_on_wharf_shipping", "235", "01402", "000", "567", 1) == 3
    assert helper.call("intdecide_on_wharf_shipping", "12", "22000", "000", "567", 1) == 1
    return {
        "status": "PASS",
        "workbook_sha256": digest(workbook),
        "training_pool_admitted": False,
        "excel_differential_verified": False,
        "dna": dna,
        "total_strategies": 10000,
        "total_chromosomes": 130000,
        "source_equivalent_rebuild": True,
        "generated_procedures": len(procedures) - len(EXCLUDED),
        "explicit_ui_or_obsolete_exclusions": sorted(EXCLUDED),
        "observed_procedures": dict(sorted(seen.items())),
        "unobserved_procedures": sorted(names - seen.keys()),
        "four_player_games": results,
        "replay_checks": repeated,
        "fixed_row_3_4_5_player_checks": fixed,
        "legacy_wharf_helper_checks": 2,
        "elapsed_seconds": time.perf_counter() - started,
    }


def compare_reference(build: Path, path: Path) -> dict[str, Any]:
    reference = json.loads(path.read_text(encoding="utf-8"))
    engine = load(build, tape=reference["tape"])
    prepare(engine)
    engine.traced = TRACED
    engine.call("play_one_game", 4)
    assert engine.draws == reference["tape"], "Random consumption differs"
    assert len(engine.trace) == len(reference["trace"]), "Trace length differs"
    for i, (actual, expected) in enumerate(zip(engine.trace, reference["trace"], strict=True)):
        assert actual == expected, f"Excel divergence at event {i}: {actual['name']}"
    return {"status": "PASS", "reference": str(path), "events": len(engine.trace)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("build", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--games", type=int, default=100)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    result = (
        compare_reference(args.build, args.reference)
        if args.reference
        else audit(args.workbook, args.build, args.games)
    )
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in ("four_player_games", "observed_procedures")
            }
        )
    )


if __name__ == "__main__":
    main()
