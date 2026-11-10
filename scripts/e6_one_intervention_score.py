"""Intention-to-intervene estimates, pairing all seats and fixed parent paths."""

from __future__ import annotations

from collections import Counter

import numpy as np

from scripts import e6_one_intervention as runner
from scripts.e6_one_intervention_work import validate_pair

ops = runner.ops


def outcome(game, seat):
    row = game["result"]
    groups = row["ranking_groups"]
    position = next(i for i, seats in enumerate(groups) if seat in seats)
    rank = 1 + sum(len(seats) for seats in groups[:position])
    scores = row["scores"]
    wins = int(seat in groups[0]) * (12 // len(groups[0]))
    if rank != row["rank"] or wins / 12 != row["win"]:
        raise ValueError("Terminal rank or share differs from the engine result")
    return np.array((4 * scores[seat] - sum(scores.values()), -rank, wins), dtype=np.int64)


def summarize(values, triggered, seed):
    shape = (len(runner.TABLES), runner.BLOCKS, runner.PARENTS, runner.SEATS)
    if values.shape != (*shape, 3) or triggered.shape != shape or values.dtype.kind != "i":
        raise ValueError("All registered whole-game pairs are required")
    if triggered.dtype != np.bool_ or np.any(values[~triggered]):
        raise ValueError("Untriggered pairs must have an exact zero contrast")
    scale = np.array([3, 1, 12])
    rng = np.random.default_rng(seed)
    table = values.mean(axis=(1, 2, 3)) / scale
    parent = values.mean(axis=(0, 1, 3)) / scale
    table_parent = values.mean(axis=(1, 3)) / scale
    combined = table.mean(axis=0)
    exact = values.sum(axis=(0, 1, 2, 3)) / (runner.PAIRS * scale)
    np.testing.assert_allclose(combined, exact, atol=1e-12, rtol=0)
    samples = []
    for blocks in values[..., 0].mean(axis=(2, 3)) / 3:
        indices = rng.integers(0, len(blocks), size=(10000, len(blocks)))
        samples.append(blocks[indices].mean(axis=1))
    ci = np.quantile(np.mean(samples, axis=0), (0.025, 0.975))
    ci_tables = np.quantile(samples, (0.025, 0.975), axis=1).T
    gates = dict(
        effect=bool(combined[0] >= 0.50),
        ci_positive=bool(ci[0] > 0),
        d2_margin_guard=bool(ci_tables[0, 0] >= -1.00),
        overall_rank=bool(combined[1] >= -0.05),
        tables_rank=bool((table[:, 1] >= -0.10).all()),
        parents_rank=bool((parent[:, 1] >= -0.10).all()),
        parents_margin=bool((parent[:, 0] >= -0.50).all()),
        positive_parents=bool((parent[:, 0] > 0).sum() >= 2),
        table_parent_margin=bool((table_parent[..., 0] >= -1.00).all()),
    )
    if all(gates.values()):
        status = "ONE_INTERVENTION_ADMITTED"
    elif ci[1] < 0 or ci_tables[0, 1] < -1.0:
        status = "ONE_INTERVENTION_DEGRADATION"
    else:
        status = "ONE_INTERVENTION_NOT_ADMITTED"
    return dict(
        status=status,
        pairs=runner.PAIRS,
        columns=["relative_margin", "rank", "win_share"],
        combined=combined.tolist(),
        combined_margin_ci=ci.tolist(),
        tables={t: row.tolist() for t, row in zip(runner.TABLES, table, strict=True)},
        table_margin_ci={t: row.tolist() for t, row in zip(runner.TABLES, ci_tables, strict=True)},
        parents=parent.tolist(),
        table_parents={t: row.tolist() for t, row in zip(runner.TABLES, table_parent, strict=True)},
        gates=gates,
        bootstrap_seed=seed,
        bootstrap=10000,
        triggered=int(triggered.sum()),
        rate_by_table=triggered.mean(axis=(1, 2, 3)).tolist(),
        rate_by_parent=triggered.mean(axis=(0, 1, 3)).tolist(),
    )


def score(check):
    plan = ops.schedule()
    refs = runner.evidence()["parents"]
    values = np.empty((2, runner.BLOCKS, runner.PARENTS, runner.SEATS, 3), dtype=np.int64)
    triggered = np.empty(values.shape[:-1], dtype=np.bool_)
    trigger_kinds: Counter[str] = Counter()
    trigger_rounds: Counter[int] = Counter()
    queries = 0
    absolute = np.zeros((2, 2, 3), dtype=np.int64)
    for b, scenes in enumerate(plan["dev"]):
        table, i = divmod(b, runner.BLOCKS)
        for p in range(runner.PARENTS):
            for scene in scenes:
                check()
                seat = scene["seat"]
                name = runner.pair_path(b, p, seat)
                row = ops.get(name)
                if (row["status"], row["scene"], row["parent"]) != ("PASS", scene, p):
                    raise ValueError("Wrong registered game pair")
                games = []
                for a, side in enumerate(("P", "E")):
                    receipt = ops.get(name.removesuffix(".json") + f"_{side}.json")
                    identity = dict(
                        scene=scene,
                        parent=p,
                        model=refs[f"P{p}"]["sha256"],
                        guided=side == "E",
                        manifest=ops.authority_sha("manifest"),
                    )
                    if receipt != row["arms"][side] or receipt["identity"] != identity:
                        raise ValueError("Game payload does not belong to the registered pair")
                    game = ops.load(receipt["payload"], receipt["sha256"])
                    absolute[table, a] += outcome(game, seat)
                    games.append(game)
                validate_pair(*games)
                event = games[1]["trigger"]
                if row["triggered"] != (event is not None) or row["trigger"] != event:
                    raise ValueError("Trigger count differs from the played game")
                values[table, i, p, seat] = outcome(games[1], seat) - outcome(games[0], seat)
                triggered[table, i, p, seat] = event is not None
                queries += games[1]["queries"]
                if event is not None:
                    trigger_kinds[event["kind"]] += 1
                    trigger_rounds[event["round"]] += 1
    counts = absolute / (runner.BLOCKS * runner.PARENTS * runner.SEATS * np.array([3, 1, 12]))
    counts[..., 1] *= -1
    attempts = ops.budget_used("dev")
    if not 2 * runner.PAIRS <= attempts <= ops.CAPS["dev"]:
        raise ValueError("Whole-game physical attempts disagree with the registered sample")
    result = summarize(values, triggered, plan["bootstrap"])
    ops.put(
        "result.json",
        result
        | dict(
            games=2 * runner.PAIRS,
            physical_games=attempts,
            teacher_queries=queries,
            trigger_kinds=dict(trigger_kinds),
            trigger_rounds=dict(sorted(trigger_rounds.items())),
            absolute={t: row.tolist() for t, row in zip(runner.TABLES, counts, strict=True)},
            optimizer_updates=0,
            test_games=0,
        ),
    )
