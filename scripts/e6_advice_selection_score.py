"""Frozen paired confirmation for the public E6 consequence selector.

The two primary intervals each have nominal 97.5% coverage (1.25/98.75
percentiles). This is the preregistered Bonferroni convention for two primary
comparisons, not a claim of exact finite-sample bootstrap coverage.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

import numpy as np

from scripts import e6_advice_selection as runner
from scripts.e6_one_intervention_score import outcome

ops = runner.ops
ARMS = ("P", "E", "G")
CONTRASTS = ("G_minus_P", "G_minus_E")
SCALE = np.array([3, 1, 12], dtype=np.int64)
QUANTILES = (0.0125, 0.9875)
BOOTSTRAP = 10000


def summarize(values: np.ndarray, seed: int) -> dict[str, Any]:
    """Keep seats, parent paths and all conditions together inside each block.

    Input metrics are integer margin thirds, negative competition rank and win
    twelfths, in that order. No trigger or acceptance filtering is permitted.
    """
    shape = (len(runner.TABLES), runner.BLOCKS, runner.PARENTS, runner.SEATS, 3, 3)
    if values.shape != shape or values.dtype.kind != "i":
        raise ValueError("All registered integer three-arm outcomes are required")
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite confirmation outcomes")
    delta = np.stack(
        (values[..., 2, :] - values[..., 0, :], values[..., 2, :] - values[..., 1, :]), axis=-2
    )
    table = delta.mean(axis=(1, 2, 3)) / SCALE
    parents = delta.mean(axis=(0, 1, 3)) / SCALE
    table_parents = delta.mean(axis=(1, 3)) / SCALE
    combined = table.mean(axis=0)
    exact = delta.sum(axis=(0, 1, 2, 3)) / (runner.TRIPLES * SCALE)
    np.testing.assert_allclose(combined, exact, atol=1e-12, rtol=0)

    rng = np.random.default_rng(seed)
    # Draw once per table, then apply those same indices to both contrasts.
    blocks = delta[..., 0].mean(axis=(2, 3)) / 3
    samples = np.empty((len(runner.TABLES), BOOTSTRAP, len(CONTRASTS)))
    for t, block in enumerate(blocks):
        indices = rng.integers(0, runner.BLOCKS, size=(BOOTSTRAP, runner.BLOCKS))
        samples[t] = block[indices].mean(axis=1)
    ci = np.quantile(samples.mean(axis=0), QUANTILES, axis=0).T
    table_ci = np.quantile(samples, QUANTILES, axis=1).transpose(1, 2, 0)
    gp = combined[0]
    gates = dict(
        effect=bool(gp[0] >= 0.50),
        gp_ci_positive=bool(ci[0, 0] > 0),
        ge_ci_positive=bool(ci[1, 0] > 0),
        overall_rank=bool(gp[1] >= -0.05),
        tables_rank=bool((table[:, 0, 1] >= -0.10).all()),
        parents_rank=bool((parents[:, 0, 1] >= -0.10).all()),
        parents_margin=bool((parents[:, 0, 0] >= -0.50).all()),
        positive_parents=bool((parents[:, 0, 0] > 0).sum() >= 2),
        table_parent_margin=bool((table_parents[:, :, 0, 0] >= -1.00).all()),
    )
    status = (
        "ADVICE_SELECTION_ADMITTED"
        if all(gates.values())
        else "ADVICE_SELECTION_DEGRADATION"
        if ci[0, 1] < 0
        else "ADVICE_SELECTION_NOT_ADMITTED"
    )
    comparisons = {}
    for c, name in enumerate(CONTRASTS):
        comparisons[name] = dict(
            combined=combined[c].tolist(),
            margin_ci97_5=ci[c].tolist(),
            tables={t: row[c].tolist() for t, row in zip(runner.TABLES, table, strict=True)},
            table_margin_ci97_5={
                t: row[c].tolist() for t, row in zip(runner.TABLES, table_ci, strict=True)
            },
            parents=parents[:, c].tolist(),
            table_parents={
                t: row[:, c].tolist() for t, row in zip(runner.TABLES, table_parents, strict=True)
            },
        )
    absolute = values.mean(axis=(1, 2, 3)) / SCALE
    absolute[..., 1] *= -1
    return dict(
        status=status,
        triples=runner.TRIPLES,
        games=3 * runner.TRIPLES,
        columns=["relative_margin", "rank_improvement", "win_share_improvement"],
        comparisons=comparisons,
        gates=gates,
        absolute_columns=["relative_margin", "rank", "win_share"],
        absolute={
            t: {a: row[i].tolist() for i, a in enumerate(ARMS)}
            for t, row in zip(runner.TABLES, absolute, strict=True)
        },
        bootstrap=BOOTSTRAP,
        bootstrap_seed=seed,
        primary_quantiles=list(QUANTILES),
        resampling_unit="table-stratified-scenario-block-all-seats-parents-arms",
        parent_status="fixed shared-ancestry paths; not independent training replications",
        secondary_intervals="table intervals are descriptive, not additional admission tests",
        integer_crosscheck=True,
    )


def describe_decisions(
    predictions: np.ndarray, accepted: np.ndarray, values: np.ndarray
) -> dict[str, Any]:
    """Describe every registered opportunity without changing the estimand."""
    shape = values.shape[:4]
    if predictions.shape != shape or accepted.shape != shape or accepted.dtype != np.bool_:
        raise ValueError("Missing confirmation opportunity/acceptance metadata")
    if np.isinf(predictions).any():
        raise ValueError("Nonfinite gate prediction")
    opportunity = ~np.isnan(predictions)
    if np.any(accepted != (opportunity & (predictions >= 0.50))):
        raise ValueError("Gate acceptance differs from the frozen half-point threshold")
    # These exact equalities follow from a single opportunity with P continuation.
    expected = np.where(accepted[..., None], values[..., 1, :], values[..., 0, :])
    if np.any(values[..., 2, :] != expected):
        raise ValueError("Gated terminal outcomes differ from the selected complete policy")
    if np.any(values[..., 1, :][~opportunity] != values[..., 0, :][~opportunity]):
        raise ValueError("A no-opportunity game changed the parent outcome")
    scores = predictions[opportunity]
    target = ((values[..., 1, 0] - values[..., 0, 0]) / 3)[opportunity]
    correlation = (
        float(np.corrcoef(scores, target)[0, 1])
        if len(scores) > 1 and scores.std() > 0 and target.std() > 0
        else None
    )
    return dict(
        opportunities=int(opportunity.sum()),
        accepted=int(accepted.sum()),
        acceptance_rate_all=float(accepted.mean()),
        acceptance_rate_opportunity=float(accepted.sum() / len(scores)) if len(scores) else None,
        opportunity_rate_by_table=opportunity.mean(axis=(1, 2, 3)).tolist(),
        opportunity_rate_by_parent=opportunity.mean(axis=(0, 1, 3)).tolist(),
        opportunity_rate_table_parent=opportunity.mean(axis=(1, 3)).tolist(),
        acceptance_rate_by_table=accepted.mean(axis=(1, 2, 3)).tolist(),
        acceptance_rate_by_parent=accepted.mean(axis=(0, 1, 3)).tolist(),
        acceptance_rate_table_parent=accepted.mean(axis=(1, 3)).tolist(),
        prediction_mean=float(scores.mean()) if len(scores) else None,
        prediction_min=float(scores.min()) if len(scores) else None,
        prediction_max=float(scores.max()) if len(scores) else None,
        prediction_realized_effect_correlation=correlation,
        prediction_realized_effect_mse=float(np.mean((scores - target) ** 2))
        if len(scores)
        else None,
        diagnostic_only=True,
    )


def score(check: Callable[[], None]) -> None:
    """Verify all frozen identities and SHA-checked payloads before inference."""
    from scripts.e6_advice_selection_work import validate_triple

    plan = ops.schedule()
    manifest = ops.authority_sha("manifest")
    if (
        plan["triples"] != runner.TRIPLES
        or len(plan["evaluation"]) != len(runner.TABLES) * runner.BLOCKS
        or ops.get("evaluation/complete.json")["triples"] != runner.TRIPLES
    ):
        raise ValueError("Incomplete registered confirmation cannot be scored")
    refs = runner.evidence()["parents"]
    learning = ops.get("learning/gate.json")
    if learning["status"] != "PASS" or learning["manifest"] != manifest:
        raise ValueError("Learning endpoint is not bound to this manifest")
    saved = ops.load(learning["payload"], learning["sha256"])
    if any(saved[key] != learning[key] for key in ("roots", "dataset_sha")):
        raise ValueError("Gate endpoint and training dataset receipt differ")
    if saved["model"]["fitted_endpoints"] != 1 or saved["model"]["threshold"] != 0.50:
        raise ValueError("Confirmation requires the unique preregistered gate")
    diagnostics = learning["diagnostics"]
    if not isinstance(diagnostics, dict):
        raise ValueError("Learning diagnostics are missing")
    shape = (len(runner.TABLES), runner.BLOCKS, runner.PARENTS, runner.SEATS)
    values: np.ndarray = np.empty((*shape, 3, 3), dtype=np.int64)
    predictions: np.ndarray = np.full(shape, np.nan, dtype=np.float64)
    accepted: np.ndarray = np.zeros(shape, dtype=np.bool_)
    frozen_outcome: Callable[[dict[str, Any], int], np.ndarray] = outcome
    opportunities: Counter[str] = Counter()
    rounds: Counter[int] = Counter()
    accepted_kinds: Counter[str] = Counter()
    queries: Counter[str] = Counter()
    seen: set[tuple[int, int, int]] = set()
    for b, scenes in enumerate(plan["evaluation"]):
        t, i = divmod(b, runner.BLOCKS)
        table = runner.TABLES[t]
        expected_scenes = [
            runner.scene("confirmation", table, i, seat) for seat in range(runner.SEATS)
        ]
        if scenes != expected_scenes:
            raise ValueError("Confirmation scene/seat order differs from the frozen schedule")
        for p in range(runner.PARENTS):
            for scene in scenes:
                check()
                seat = scene["seat"]
                key = (b, p, seat)
                if key in seen:
                    raise ValueError("Duplicate confirmation triple")
                seen.add(key)
                name = runner.eval_path(b, p, seat)
                row = ops.get(name)
                if (
                    row["status"] != "PASS"
                    or row["scene"] != scene
                    or row["parent"] != p
                    or row["gate"] != learning["sha256"]
                    or set(row["arms"]) != set(ARMS)
                ):
                    raise ValueError("Confirmation triple has the wrong registered identity")
                games = []
                for arm in ARMS:
                    check()
                    receipt = ops.get(name.removesuffix(".json") + f"_{arm}.json")
                    expected_identity = dict(
                        scene=scene,
                        parent=p,
                        model=refs[f"P{p}"]["sha256"],
                        mode=arm,
                        capture_root=False,
                        gate=learning["sha256"] if arm == "G" else None,
                        manifest=manifest,
                    )
                    if receipt != row["arms"][arm] or receipt["identity"] != expected_identity:
                        raise ValueError("Confirmation arm receipt has the wrong frozen identity")
                    # ops.load checks both independent physical copies, then cold-reads F.
                    game = ops.load(receipt["payload"], receipt["sha256"])
                    if game["result"]["spec"] != scene or game["root"] is not None:
                        raise ValueError("Confirmation payload has the wrong scene or root mode")
                    games.append(game)
                validate_triple(*games)
                for a, game in enumerate(games):
                    # Retain the already frozen integer score/tie implementation.
                    values[t, i, p, seat, a] = frozen_outcome(game, seat)
                    queries[ARMS[a]] += game["queries"]
                event = games[2]["opportunity"]
                if event is not None:
                    if type(event["accepted"]) is not bool or not np.isfinite(event["score"]):
                        raise ValueError("Missing finite gate prediction or acceptance flag")
                    predictions[t, i, p, seat] = event["score"]
                    accepted[t, i, p, seat] = event["accepted"]
                    opportunities[event["kind"]] += 1
                    rounds[event["round"]] += 1
                    if event["accepted"]:
                        accepted_kinds[event["kind"]] += 1
    if len(seen) != runner.TRIPLES:
        raise ValueError("Incomplete confirmation payload coverage")
    attempts = ops.budget_used("evaluation")
    if not 3 * runner.TRIPLES <= attempts <= ops.CAPS["evaluation"]:
        raise ValueError("Physical confirmation attempts disagree with the frozen budget")
    check()
    result = summarize(values, plan["bootstrap"])
    description = describe_decisions(predictions, accepted, values)
    check()
    ops.put(
        "result.json",
        result
        | dict(
            manifest=manifest,
            gate_sha256=learning["sha256"],
            dataset_sha=learning["dataset_sha"],
            physical_games=attempts,
            decisions=description,
            opportunity_kinds=dict(opportunities),
            opportunity_rounds=dict(sorted(rounds.items())),
            accepted_kinds=dict(accepted_kinds),
            teacher_queries=dict(queries),
            learning_diagnostics=diagnostics,
            training_roots=learning["roots"],
            fitted_gate_endpoints=1,
            actor_optimizer_updates=0,
            ppo_updates=0,
            test_games=0,
        ),
    )
