"""Frozen four-condition confirmation and descriptive eight-label diagnostics.

Only the three registered G8 comparisons determine admission.  All bootstrap
draws preserve the complete scene block across parents, seats and conditions.
This module contains no learner, prediction, policy or engine execution.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

import numpy as np

TABLES = ("T_E", "T_M", "T_X", "T_S")
ARMS = ("P", "E", "G2", "G8")
CONTRASTS = ("G8_minus_P", "G8_minus_E", "G8_minus_G2")
BLOCKS, PARENTS, SEATS, TRIPLES, REPEATS = 12, 3, 4, 576, 8
BOOTSTRAP = 10000
QUANTILES = (1 / 120, 119 / 120)
INTERVAL = "ci98_333333"
SCALE = np.array([3, 1, 12], dtype=np.int64)
SOURCE_GATE2_SHA = "7c7cd5855b4c98391ba53c152c42892f9b4ce5651efc0a39fe4ad08f192acbc5"
SOURCE_DATASET_SHA = "346861dd5f6baca9fb0e06d9d4f95ff093d9f590b27dde296cfbeadd5236d3cc"


def outcome(game: dict[str, Any], seat: int) -> np.ndarray:
    """Keep terminal margin thirds, negative competition rank and win twelfths."""
    result = game["result"]
    scores, groups = result["scores"], result["ranking_groups"]
    if (
        set(scores) != set(range(SEATS))
        or any(type(k) is not int or type(v) is not int for k, v in scores.items())
        or not isinstance(groups, list)
        or not groups
        or any(not isinstance(group, list) or not group for group in groups)
        or any(type(s) is not int for group in groups for s in group)
        or sorted(s for group in groups for s in group) != list(range(SEATS))
    ):
        raise ValueError("Complete integer terminal scores and ranking partition are required")
    position = next(i for i, group in enumerate(groups) if seat in group)
    rank = 1 + sum(len(group) for group in groups[:position])
    wins = 12 // len(groups[0]) if seat in groups[0] else 0
    if type(result["rank"]) is not int or rank != result["rank"] or wins / 12 != result["win"]:
        raise ValueError("Terminal competition rank or tied first-place share differs")
    return np.array([4 * scores[seat] - sum(scores.values()), -rank, wins], dtype=np.int64)


def summarize(values: np.ndarray, seed: int) -> dict[str, Any]:
    """Summarize every registered complete quad without opportunity filtering."""
    if values.shape != (4, BLOCKS, PARENTS, SEATS, 4, 3) or values.dtype.kind != "i":
        raise ValueError("All registered integer four-condition outcomes are required")
    delta = values[..., 3:4, :] - values[..., :3, :]
    table = delta.mean(axis=(1, 2, 3)) / SCALE
    parents = delta.mean(axis=(0, 1, 3)) / SCALE
    table_parents = delta.mean(axis=(1, 3)) / SCALE
    combined = delta.sum(axis=(0, 1, 2, 3)) / (TRIPLES * SCALE)
    np.testing.assert_allclose(combined, table.mean(axis=0), atol=1e-12, rtol=0)

    rng = np.random.default_rng(seed)
    block = delta.mean(axis=3) / SCALE
    samples = np.empty((4, BOOTSTRAP, PARENTS, 3, 3))
    for t in range(4):
        draw = rng.integers(0, BLOCKS, size=(BOOTSTRAP, BLOCKS))
        samples[t] = block[t][draw].mean(axis=1)
    overall_ci = np.quantile(samples.mean(axis=(0, 2)), QUANTILES, axis=0, method="linear")
    table_ci = np.quantile(samples.mean(axis=2), QUANTILES, axis=1, method="linear")
    parent_ci = np.quantile(samples.mean(axis=0), QUANTILES, axis=0, method="linear")
    tp_ci = np.quantile(samples, QUANTILES, axis=1, method="linear")
    margin_ci = overall_ci[:, :, 0].T
    gp = combined[0]
    gates = dict(
        effect=bool(gp[0] >= 0.50),
        gp_ci_positive=bool(margin_ci[0, 0] > 0),
        ge_ci_positive=bool(margin_ci[1, 0] > 0),
        gg2_ci_positive=bool(margin_ci[2, 0] > 0),
        overall_rank=bool(gp[1] >= -0.05),
        tables_rank=bool((table[:, 0, 1] >= -0.10).all()),
        parents_rank=bool((parents[:, 0, 1] >= -0.10).all()),
        parents_margin=bool((parents[:, 0, 0] >= -0.50).all()),
        positive_parents=bool((parents[:, 0, 0] > 0).sum() >= 2),
        table_parent_margin=bool((table_parents[:, :, 0, 0] >= -1.00).all()),
    )
    status = (
        "ADVICE_PRECISION_ADMITTED"
        if all(gates.values())
        else "ADVICE_PRECISION_DEGRADATION"
        if margin_ci[0, 1] < 0
        else "ADVICE_PRECISION_NOT_ADMITTED"
    )
    comparisons = {}
    for c, name in enumerate(CONTRASTS):
        comparisons[name] = dict(
            combined=combined[c].tolist(),
            **{f"combined_{INTERVAL}": overall_ci[:, c].T.tolist()},
            **{f"margin_{INTERVAL}": margin_ci[c].tolist()},
            tables={t: table[i, c].tolist() for i, t in enumerate(TABLES)},
            **{
                f"table_{INTERVAL}": {t: table_ci[:, i, c].T.tolist() for i, t in enumerate(TABLES)}
            },
            parents=parents[:, c].tolist(),
            **{f"parent_{INTERVAL}": parent_ci[:, :, c].transpose(1, 2, 0).tolist()},
            table_parents={t: table_parents[i, :, c].tolist() for i, t in enumerate(TABLES)},
            **{
                f"table_parent_{INTERVAL}": {
                    t: tp_ci[:, i, :, c].transpose(1, 2, 0).tolist() for i, t in enumerate(TABLES)
                }
            },
        )
    absolute = values.mean(axis=(1, 2, 3)) / SCALE
    absolute_parent = values.mean(axis=(0, 1, 3)) / SCALE
    absolute_all = values.mean(axis=(0, 1, 2, 3)) / SCALE
    for array in (absolute, absolute_parent, absolute_all):
        array[..., 1] *= -1
    return dict(
        status=status,
        triples=TRIPLES,
        games=4 * TRIPLES,
        columns=["relative_margin", "rank_improvement", "win_share_improvement"],
        comparisons=comparisons,
        gates=gates,
        absolute_columns=["relative_margin", "rank", "win_share"],
        absolute={
            t: {a: absolute[i, j].tolist() for j, a in enumerate(ARMS)}
            for i, t in enumerate(TABLES)
        },
        absolute_combined={a: absolute_all[j].tolist() for j, a in enumerate(ARMS)},
        absolute_parents=[
            {a: row[j].tolist() for j, a in enumerate(ARMS)} for row in absolute_parent
        ],
        bootstrap=BOOTSTRAP,
        bootstrap_seed=seed,
        primary_quantiles=list(QUANTILES),
        quantile_method="linear",
        resampling_unit="table-stratified-scenario-block-all-seats-parents-arms",
        parent_status="fixed shared-ancestry paths; not independent training replications",
        secondary_intervals=(
            "rank/win and local intervals are descriptive; no extra admission tests"
        ),
        integer_crosscheck=True,
    )


def describe_decisions(
    predictions: np.ndarray, accepted: np.ndarray, values: np.ndarray
) -> dict[str, Any]:
    """Describe both frozen selectors and require their exact P/E continuation."""
    shape = (*values.shape[:4], 2)
    if predictions.shape != shape or accepted.shape != shape or accepted.dtype != np.bool_:
        raise ValueError("Both confirmation opportunity/acceptance arrays are required")
    if np.isinf(predictions).any():
        raise ValueError("Nonfinite gate prediction")
    opportunity = ~np.isnan(predictions)
    if np.any(opportunity[..., 0] != opportunity[..., 1]):
        raise ValueError("The two gates saw different first opportunities")
    if np.any(accepted != (opportunity & (predictions >= 0.50))):
        raise ValueError("Gate acceptance differs from the fixed half-point threshold")
    if np.any(values[..., 1, :][~opportunity[..., 0]] != values[..., 0, :][~opportunity[..., 0]]):
        raise ValueError("A no-opportunity E trajectory differs from P")
    descriptions = {}
    target = (values[..., 1, 0] - values[..., 0, 0]) / 3
    for gate, arm in enumerate(("G2", "G8")):
        expected = np.where(accepted[..., gate, None], values[..., 1, :], values[..., 0, :])
        if np.any(values[..., gate + 2, :] != expected):
            raise ValueError("Gated terminal outcomes differ from the selected complete policy")
        mask = opportunity[..., gate]
        scores, effects = predictions[..., gate][mask], target[mask]
        correlation = (
            float(np.corrcoef(scores, effects)[0, 1])
            if len(scores) > 1 and scores.std() > 0 and effects.std() > 0
            else None
        )
        descriptions[arm] = dict(
            opportunities=int(mask.sum()),
            accepted=int(accepted[..., gate].sum()),
            acceptance_rate_all=float(accepted[..., gate].mean()),
            acceptance_rate_opportunity=float(accepted[..., gate].sum() / len(scores))
            if len(scores)
            else None,
            opportunity_rate_by_table=mask.mean(axis=(1, 2, 3)).tolist(),
            opportunity_rate_by_parent=mask.mean(axis=(0, 1, 3)).tolist(),
            acceptance_rate_by_table=accepted[..., gate].mean(axis=(1, 2, 3)).tolist(),
            acceptance_rate_by_parent=accepted[..., gate].mean(axis=(0, 1, 3)).tolist(),
            prediction_mean=float(scores.mean()) if len(scores) else None,
            prediction_min=float(scores.min()) if len(scores) else None,
            prediction_max=float(scores.max()) if len(scores) else None,
            prediction_realized_effect_correlation=correlation,
            prediction_realized_effect_mse=float(np.mean((scores - effects) ** 2))
            if len(scores)
            else None,
            diagnostic_only=True,
        )
    return descriptions


def repeat_diagnostics(labels_thirds: np.ndarray, seed: int) -> dict[str, Any]:
    """Describe fixed 4+4 precision, preserving all roots in train-scene blocks.

    Zero has its own sign; no threshold on any diagnostic changes admission.
    The first four and last four repeats are fixed before labels are observed.
    """
    if labels_thirds.shape != (4, 8, 3, 4, 8) or labels_thirds.dtype.kind != "i":
        raise ValueError("All 384 roots and eight integer continuation labels are required")
    labels = labels_thirds / 3

    def metrics(x: np.ndarray) -> dict[str, float | None]:
        left, right = x[..., :4].mean(axis=-1), x[..., 4:].mean(axis=-1)
        a, b = left.ravel(), right.ravel()
        return dict(
            split_half_correlation=float(np.corrcoef(a, b)[0, 1])
            if a.std() > 0 and b.std() > 0
            else None,
            split_half_mean_difference=float((left - right).mean()),
            split_half_difference_rmse=float(np.sqrt(np.mean((left - right) ** 2))),
            split_half_sign_agreement=float((np.sign(left) == np.sign(right)).mean()),
            single_repeat_dispersion_rms=float(np.sqrt(np.mean(np.var(x, axis=-1, ddof=1)))),
        )

    result = metrics(labels)
    rng = np.random.default_rng(seed)
    # Independent table strata; the same block draw keeps parents/seats/repeats together.
    draws = [rng.integers(0, 8, size=(BOOTSTRAP, 8)) for _ in TABLES]
    samples: dict[str, list[float]] = {key: [] for key in result}
    for i in range(BOOTSTRAP):
        sample = np.stack([labels[t, draws[t][i]] for t in range(4)])
        for name, value in metrics(sample).items():
            if value is not None:
                samples[name].append(value)
    return dict(
        **result,
        descriptive_ci95={
            name: np.quantile(rows, [0.025, 0.975], method="linear").tolist()
            if len(rows) == BOOTSTRAP
            else None
            for name, rows in samples.items()
        },
        roots=384,
        repeats=8,
        split_repeats=[[0, 1, 2, 3], [4, 5, 6, 7]],
        bootstrap=BOOTSTRAP,
        bootstrap_seed=seed,
        diagnostic_only=True,
        zero_sign="zero is distinct from positive and negative",
        dispersion="root-wise unbiased single-repeat variance, averaged then square-rooted",
        resampling_unit="table-stratified-training-scene-block-all-seats-parents-repeats",
    )


def score_archive(runner: Any, check: Callable[[], None]) -> dict[str, Any]:
    """Read SHA-checked complete quads and bind each condition to its frozen gate."""
    ops, plan, work = runner.ops, runner.ops.schedule(), runner.make_work()
    manifest = ops.authority_sha("manifest")
    if (
        plan["triples"] != TRIPLES
        or len(plan["evaluation"]) != 4 * BLOCKS
        or ops.get("evaluation/complete.json")["triples"] != TRIPLES
    ):
        raise ValueError("Incomplete registered confirmation cannot be scored")
    learning = ops.get("learning/gate8.json")
    if (
        learning["status"] != "PASS"
        or learning["manifest"] != manifest
        or learning["roots"] != 384
        or learning["repeats"] != REPEATS
        or learning["source_gate2_sha"] != SOURCE_GATE2_SHA
        or learning["source_dataset_sha"] != SOURCE_DATASET_SHA
    ):
        raise ValueError("Gate8 endpoint lost its fixed eight-label/source identity")
    saved = ops.load(learning["payload"], learning["sha256"])
    if any(
        saved[key] != learning[key]
        for key in ("roots", "dataset_sha", "parents", "feature_contract")
    ):
        raise ValueError("Gate8 endpoint and dataset receipt differ")
    if saved["model"]["fitted_endpoints"] != 1 or saved["model"]["threshold"] != 0.50:
        raise ValueError("Confirmation requires the unique fixed gate8 endpoint")
    gate_shas = {"G2": SOURCE_GATE2_SHA, "G8": learning["sha256"]}
    refs = runner.evidence()["parents"]
    values = np.empty((4, BLOCKS, PARENTS, SEATS, 4, 3), dtype=np.int64)
    predictions = np.full((*values.shape[:4], 2), np.nan)
    accepted = np.zeros(predictions.shape, dtype=np.bool_)
    queries: Counter[str] = Counter()
    opportunities: dict[str, Counter[str]] = {gate: Counter() for gate in ("G2", "G8")}
    seen: set[tuple[int, int, int]] = set()
    for b, scenes in enumerate(plan["evaluation"]):
        t, i = divmod(b, BLOCKS)
        expected_scenes = [runner.scene("confirmation", TABLES[t], i, s) for s in range(SEATS)]
        if scenes != expected_scenes:
            raise ValueError("Confirmation scene order differs from the fixed schedule")
        for parent in range(PARENTS):
            for scene in scenes:
                check()
                seat = scene["seat"]
                key = (b, parent, seat)
                if key in seen:
                    raise ValueError("Duplicate complete confirmation quad")
                seen.add(key)
                name = runner.eval_path(b, parent, seat)
                row = ops.get(name)
                if (
                    row["status"] != "PASS"
                    or row["scene"] != scene
                    or row["parent"] != parent
                    or row["gates"] != gate_shas
                    or set(row["arms"]) != set(ARMS)
                ):
                    raise ValueError("Confirmation quad has the wrong registered identity")
                games = []
                for a, arm in enumerate(ARMS):
                    check()
                    receipt = ops.get(name.removesuffix(".json") + f"_{arm}.json")
                    expected = dict(
                        scene=scene,
                        parent=parent,
                        model=refs[f"P{parent}"]["sha256"],
                        mode="G" if arm.startswith("G") else arm,
                        condition=arm,
                        capture_root=False,
                        gate=gate_shas.get(arm),
                        manifest=manifest,
                    )
                    if receipt != row["arms"][arm] or receipt["identity"] != expected:
                        raise ValueError("Confirmation arm has the wrong frozen identity")
                    game = ops.load(receipt["payload"], receipt["sha256"])
                    if game["result"]["spec"] != scene or game["root"] is not None:
                        raise ValueError("Confirmation payload has the wrong scene or root mode")
                    games.append(game)
                    values[t, i, parent, seat, a] = outcome(game, seat)
                    queries[arm] += game["queries"]
                work.validate_quad(*games)
                for a, gate in enumerate(("G2", "G8")):
                    event = games[a + 2]["opportunity"]
                    if event is not None:
                        if type(event["accepted"]) is not bool or not np.isfinite(event["score"]):
                            raise ValueError("Missing finite prediction or strict acceptance flag")
                        predictions[t, i, parent, seat, a] = event["score"]
                        accepted[t, i, parent, seat, a] = event["accepted"]
                        opportunities[gate][event["kind"]] += 1
    if len(seen) != TRIPLES:
        raise ValueError("All 576 complete registered quads are required")
    attempts = ops.budget_used("evaluation")
    if not 4 * TRIPLES <= attempts <= runner.CAPS["evaluation"]:
        raise ValueError("Physical confirmation attempts disagree with the fixed budget")
    check()
    result = summarize(values, plan["bootstrap"])
    labels = saved["repeat_matrix_thirds"]
    if labels.shape != (384, 8):
        raise ValueError("Frozen gate8 lacks all fixed per-root eight-repeat diagnostics")
    diagnostics = repeat_diagnostics(labels.reshape(4, 8, 3, 4, 8), plan["diagnostic_bootstrap"])
    result.update(
        manifest=manifest,
        gate_sha256=gate_shas,
        dataset_sha=learning["dataset_sha"],
        source_dataset_sha=SOURCE_DATASET_SHA,
        physical_games=attempts,
        decisions=describe_decisions(predictions, accepted, values),
        opportunity_kinds={gate: dict(rows) for gate, rows in opportunities.items()},
        teacher_queries=dict(queries),
        learning_diagnostics=learning["diagnostics"],
        label_precision_diagnostics=diagnostics,
        training_roots=384,
        label_repeats=8,
        fitted_gate_endpoints=1,
        gate2_refits=0,
        actor_optimizer_updates=0,
        ppo_updates=0,
        test_games=0,
    )
    check()
    return result


def score(check: Callable[[], None]) -> None:
    """Lazy execution entry point; importing pure statistics starts no work."""
    from scripts import e6_advice_precision as runner

    runner.ops.put("result.json", score_archive(runner, check))
