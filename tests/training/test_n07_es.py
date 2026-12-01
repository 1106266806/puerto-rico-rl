"""N07 preregistration and synthetic dual-root training receipts."""

from __future__ import annotations

import gzip
import hashlib
import os
from fractions import Fraction
from pathlib import Path

import pytest
from experiment_ops.core import Refused, encoded
from scripts import n07_es as es

SOURCE = "a" * 40


@pytest.fixture
def roots(tmp_path: Path) -> es.Roots:
    return tmp_path / "primary", tmp_path / "backup"


def _write_plan(roots: es.Roots, replica: int = 0, generation: int = 0) -> es.Document:
    return es.write_plan(
        roots, replica, generation, es.generation_seeds(replica, generation), SOURCE
    )


def _fake_generation(roots: es.Roots, plan: es.Document) -> list[es.Document]:
    """Create six small synthetic mirrored blocks without loading any policy or game."""
    rows = []
    fingerprint = es.plan_sha256(plan)
    for table in es.TABLES:
        for index, seed in enumerate(plan["seeds"]):
            replica, generation = plan["replica"], plan["generation"]
            relative = f"train/r{replica}/g{generation}/{table}/seed{index:02d}.json.gz"
            block = {
                "replica": replica,
                "generation": generation,
                "table": table,
                "seed_index": index,
                "seed": seed,
                "plan_sha256": fingerprint,
                "source_commit": plan["source_commit"],
                "scenes": [],
            }
            block_rows = []
            for seat in range(4):
                scene = {"seat": seat}
                for arm in es.ARMS:
                    others = [23, 21, 22]
                    if arm in ("p0", "p1"):
                        others = [24, 21, 21]
                    if arm == "m0" and table == "T_S":
                        others = [24, 21, 18]
                    rotated = iter(others)
                    own_vp = 23 if arm in ("p0", "p1", "m0") else 22
                    if arm == "m0" and table == "T_X":
                        own_vp = 22
                    scores = {
                        str(other): own_vp if other == seat else next(rotated) for other in range(4)
                    }
                    game = {"spec": {"seed": seed}, "terminal": {"rank": 2}, "scores": scores}
                    scene[arm] = game
                    block_rows.append(
                        {
                            "table": table,
                            "seed_index": index,
                            "seed": seed,
                            "seat": seat,
                            "arm": arm,
                            "rank": 2,
                            "scores": scores,
                            "plan_sha256": fingerprint,
                            "block_path": relative,
                        }
                    )
                block["scenes"].append(scene)
            raw = encoded(block)
            compressed = gzip.compress(raw, compresslevel=2, mtime=0)
            for root in roots:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(compressed)
            rows.extend(
                dict(
                    row,
                    block_raw_sha256=hashlib.sha256(raw).hexdigest(),
                    block_sha256=hashlib.sha256(compressed).hexdigest(),
                )
                for row in block_rows
            )
    return rows


def test_frozen_seeds_directions_and_clipping(roots: es.Roots) -> None:
    plan = _write_plan(roots)
    assert es.generation_seeds(0, 0) == (
        956743583171881876,
        1119467708734560501,
        453088747111278883,
    )
    assert es.generation_seeds(2, 7) == (180494013932694615, 851374797590091537, 21498493017221704)
    assert plan["directions"] == [[-1, -1, 1, -1, -1, -1, -1, -1], [-1, -1, -1, 1, 1, 1, -1, -1]]
    assert es.DIRECTIONS[2][7] == ((-1, 1, -1, 1, 1, -1, 1, 1), (1, 1, -1, 1, -1, 1, -1, 1))
    assert es.vector_for(plan, "p0") == (-4.0, -4.0, 4.0, -4.0, -4.0, -4.0, -4.0, -4.0)
    assert es.vector_for(plan, "m0") == tuple(-value for value in es.vector_for(plan, "p0"))
    bounded = es._generation_plan(0, 7, [8] * 8, es.generation_seeds(0, 7), SOURCE, "b" * 64)
    assert bounded["sigma"] == "3/2"
    assert set(bounded["vectors"]["p0"]) == {"8", "13/2"}
    assert es.read_plan(roots, 0, 0) == plan
    with pytest.raises(Refused, match="SHA15"):
        es.write_plan(roots, 1, 0, (1, 2, 3), SOURCE)
    with pytest.raises(Refused, match="missing paired"):
        _write_plan(roots, 0, 1)


def test_terminal_score_pairing_and_exact_update(roots: es.Roots) -> None:
    assert es.terminal_fitness(2, {"0": 22, "1": 24, "2": 21, "3": 20}, 0) == Fraction(-239, 120)
    assert es.terminal_fitness(1, {"0": 100, "1": 0, "2": 0, "3": 0}, 0) == Fraction(-7, 10)
    assert es.terminal_fitness(4, {"0": 0, "1": 100, "2": 100, "3": 100}, 0) == Fraction(-43, 10)
    with pytest.raises(Refused):
        es.terminal_fitness(True, {"0": 0, "1": 0, "2": 0, "3": 0}, 0)

    plan = _write_plan(roots)
    rows = _fake_generation(roots, plan)
    with pytest.raises(Refused, match="needs 120"):
        es.finish_generation(roots, 0, 0, rows[:-1])
    with pytest.raises(Refused, match="duplicate"):
        es.finish_generation(roots, 0, 0, rows[:-1] + rows[:1])
    different = {**rows[0], "rank": 3}
    with pytest.raises(Refused, match="disagrees"):
        es.finish_generation(roots, 0, 0, [different, *rows[1:]])
    assert not (roots[0] / es.receipt_path(0, 0)).exists()

    receipt = es.finish_generation(roots, 0, 0, list(reversed(rows)))
    assert receipt["game_count"] == 120
    assert receipt["winner"] == "p0"  # p1 has the same exact fitness.
    assert receipt["gain"] == "1/40"
    assert receipt["updated"] is True
    assert receipt["table_fitness"]["T_S"]["m0"] == "-39/20"
    assert receipt["fitness"]["m0"] == "-159/80"
    assert receipt["center_after"] == [
        "-13/5",
        "-13/5",
        "13/5",
        "-13/5",
        "-13/5",
        "-13/5",
        "-13/5",
        "-13/5",
    ]
    following_plan = _write_plan(roots, 0, 1)
    assert following_plan["parent_center"] == receipt["center_after"]
    assert following_plan["previous_receipt_sha256"] == es.plan_sha256(receipt)
    assert es.read_receipt(roots, 0, 0) == receipt


def test_holds_at_less_than_exact_gain_and_on_parent_tie(roots: es.Roots) -> None:
    plan = _write_plan(roots)
    rows = _fake_generation(roots, plan)
    adjusted = [
        {**row, "scores": {seat: 20 for seat in row["scores"]}}
        if row["arm"] in ("p0", "p1") and row["table"] == "T_S"
        else row
        for row in rows
    ]
    receipt = es._receipt(plan, adjusted)
    assert receipt["winner"] == "p0"
    assert receipt["gain"] == "3/160"
    assert receipt["updated"] is False
    assert receipt["center_after"] == ["0"] * 8
    tied = [{**row, "scores": {seat: 20 for seat in row["scores"]}} for row in rows]
    assert es._receipt(plan, tied)["winner"] == "parent"


def test_mirror_retry_and_final_median(roots: es.Roots) -> None:
    published = _write_plan(roots)
    with pytest.raises(Refused, match="SHA mismatch"):
        es.write_plan(roots, 0, 0, es.generation_seeds(0, 0), "c" * 40)
    primary = roots[0] / es.plan_path(0, 0)
    backup = roots[1] / es.plan_path(0, 0)
    primary.unlink()
    with pytest.raises(Refused, match="missing paired"):
        es.read_plan(roots, 0, 0)
    assert _write_plan(roots) == published
    assert primary.read_bytes() == backup.read_bytes()
    assert not os.path.samefile(primary, backup)
    with pytest.raises(Refused, match="missing paired"):
        es.write_centers(roots)

    for replica in range(es.REPLICAS):
        for generation in range(es.GENERATIONS):
            plan = _write_plan(roots, replica, generation)
            rows = _fake_generation(roots, plan)
            es.finish_generation(roots, replica, generation, rows)

    final = es.write_centers(roots)
    assert final["game_count"] == 2880
    assert final["generation_count"] == 24
    assert tuple(final["centers"]) == ("r0", "r1", "r2")
    columns = zip(*final["centers"].values(), strict=True)
    assert final["median"] == [str(sorted(map(Fraction, column))[1]) for column in columns]
    assert es.read_centers(roots) == final
