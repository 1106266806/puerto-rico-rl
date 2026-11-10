"""Paired DEV inference with synchronized four-seat scenario block resampling."""

from __future__ import annotations

from fractions import Fraction

import numpy as np

from puerto_rico.rl import generalist_spec as spec
from scripts import e6_teaching_ops as ops
from scripts.e6_teaching_ops import dev_path, train_path
from scripts.e6_teaching_work import restored


def outcome(game):
    seat = game["spec"]["seat"]
    scores = game["scores"]
    groups = game["ranking_groups"]
    rank = 1 + sum(len(g) for g in groups[: next(i for i, g in enumerate(groups) if seat in g)])
    wins = 12 // len(groups[0]) if seat in groups[0] else 0
    if game["rank"] != rank or game["win"] != wins / 12 or not game["replay_verified"]:
        raise ValueError("DEV rank, win share or replay proof differs")
    return np.array((rank, 4 * scores[seat] - sum(scores.values()), wins), dtype=np.int64)


def summarize(deltas, seed):
    # Each table holds integer (parent, scenario, seat, outcome) paired differences.
    means, boot = {}, {}
    rng = np.random.default_rng(seed)
    for mode in ops.MODES:
        for table in ops.TABLES[mode]:
            a = deltas[mode, table]
            n = spec.scenarios(table, mode)
            if a.shape != (3, n, 4, 3) or a.dtype.kind != "i":
                raise ValueError("DEV requires every complete paired scenario")
            block = a.sum(axis=2)
            scale_vector = np.array([1, 3, 12])
            means[mode, table] = block.sum(axis=1) / (4 * n * scale_vector)
            idx = rng.integers(0, n, size=(10000, n))
            boot[mode, table] = block[:, idx, :].sum(axis=2) / (4 * n * scale_vector)

    def families(d):
        return [
            np.mean([d["H_role", table] for table in family], axis=0) for family in spec.FAMILIES
        ]

    parents = np.mean(families(means), axis=0)
    combined = parents.mean(axis=0)
    boot_main = np.mean(families(boot), axis=0).mean(axis=0)
    # Independent rational aggregation of all integer game contributions.
    for k, scale in enumerate((1, 3, 12)):
        expected = (
            sum(
                sum(
                    (
                        Fraction(
                            int(deltas["H_role", table][..., k].sum()),
                            3 * 4 * spec.scenarios(table, "H_role") * scale,
                        )
                        for table in family
                    ),
                    Fraction(),
                )
                / len(family)
                for family in spec.FAMILIES
            )
            / 3
        )
        if abs(float(expected) - combined[k]) > 1e-12:
            raise ValueError("Independent integer aggregation differs")
    d2 = means["H_role", "D2"]
    d2_boot = boot["H_role", "D2"]
    main_ci = np.quantile(boot_main[:, 0], (0.025, 0.975))
    d2_ci = np.quantile(d2_boot[:, :, 1].mean(axis=0), (0.025, 0.975))
    guards = {f"family_{i + 1}": float(a[:, 0].mean()) for i, a in enumerate(families(means))} | {
        "H_role_D2": float(d2[:, 0].mean())
    }
    for m in ("sample", "argmax"):
        guards[m + "_average"] = float(np.mean([means[m, t][:, 0] for t in ops.TABLES[m]]))
        guards[m + "_D2"] = float(means[m, "D2"][:, 0].mean())
    gates = dict(
        effect=bool(combined[0] >= 0.10),
        each_parent=bool((parents[:, 0] > 0).all()),
        confidence=bool(main_ci[0] > 0),
        d2_margin_guard=bool(d2_ci[0] >= -1.0),
        **{name: value >= -0.10 for name, value in guards.items()},
    )
    return dict(
        status="TEACHING_SUPPORTED" if all(gates.values()) else "TEACHING_NOT_ADMITTED",
        columns=["rank_improvement", "relative_margin_improvement", "win_share_improvement"],
        games=2880,
        combined=combined.tolist(),
        parents=parents.tolist(),
        rank_95_ci=main_ci.tolist(),
        d2_95_margin_ci=d2_ci.tolist(),
        d2_parent_margin_ci=np.quantile(d2_boot[:, :, 1], (0.025, 0.975), axis=1).T.tolist(),
        table_parent_deltas={f"{m}/{t}": value.tolist() for (m, t), value in means.items()},
        guards=guards,
        gates=gates,
        bootstrap=10000,
        bootstrap_seed=seed,
        parent_status="shared ancestry; fixed paths",
        integer_crosscheck=True,
        ppo_updates=0,
        test_games=0,
    )


def score(check):
    from scripts.e6_entry_ops import PARENT_SHA

    endpoint_sha = [ops.get(train_path(p, 500))["sha256"] for p in range(3)]
    result = {}
    for mode in ops.MODES:
        for table in ops.TABLES[mode]:
            n = spec.scenarios(table, mode)
            paired = np.empty((3, n, 4, 3), dtype=np.int64)
            for i in range(n):
                for p in range(3):
                    check()
                    expected = (mode, table, i, p)
                    arms = []
                    for taught, digest in ((0, PARENT_SHA[p]), (1, endpoint_sha[p])):
                        receipt = ops.get(dev_path(*expected, taught))
                        if (
                            (receipt["mode"], receipt["table"], receipt["start"], receipt["parent"])
                            != expected
                            or receipt["taught"] != taught
                            or receipt["model_sha"] != digest
                            or receipt["status"] != "PASS"
                            or receipt["games"] != 4
                        ):
                            raise ValueError("DEV result does not match the registered condition")
                        games = restored(receipt)
                        if len(games) != 4:
                            raise ValueError("Incomplete DEV scenario")
                        for s, game in enumerate(games):
                            if game["spec"] != ops.dev_scene(mode, table, i, s):
                                raise ValueError("DEV condition lost its paired scenario")
                        arms.append(np.stack([outcome(game) for game in games]))
                    raw = arms[1] - arms[0]
                    raw[:, 0] *= -1
                    paired[p, i, :, :] = raw
            result[mode, table] = paired
    ops.put("dev/result.json", summarize(result, ops.seed("dev-bootstrap")))
