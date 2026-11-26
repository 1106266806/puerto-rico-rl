"""Deterministic TRAIN-only fit of one shared nonlinear legal-role scorer."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from statistics import fmean
from typing import TYPE_CHECKING, Any, cast

import numpy as np
from experiment_ops.core import Deadline, Refused

from finite_search import midterm_role_q_collect as collect
from finite_search.midterm_role_q_eval import _FEATURE_NAMES, _design, _select
from finite_search.search import stream

if TYPE_CHECKING:
    from torch import Tensor, nn

Row = dict[str, Any]
PROTOCOL = "MIDTERM_ROLE_VALUE_CAPACITY_01"
FEATURES = len(_FEATURE_NAMES)
HIDDEN = 32
INIT_SEED = 760500001
FOLDS = 4
EPOCHS = (32, 64, 128)
PENALTIES = (0.001, 0.01)
LEARNING_RATE = 0.01
SCHEMA = "role-capacity-shared-tanh-v1"


def fit_spec() -> Row:
    """Every model setting is registered before computing fold results."""
    return {
        "schema": SCHEMA,
        "features": list(_FEATURE_NAMES),
        "hidden_units": HIDDEN,
        "activation": "tanh",
        "output_bias": False,
        "dtype": "float64",
        "optimizer": "full-batch Adam",
        "learning_rate": LEARNING_RATE,
        "adam_betas": [0.9, 0.999],
        "adam_epsilon": 1e-8,
        "weight_penalties": PENALTIES,
        "epoch_checkpoints": EPOCHS,
        "init_seed": INIT_SEED,
        "fold_count": FOLDS,
        "loss": "source-equal MSE of all same-world role-pair rank-reward differences",
        "selection": (
            "minimum held-fold mean MSE. "
            "Ties within 1e-12 favor stronger penalty, then fewer epochs."
        ),
    }


def folds(cases: Sequence[Row]) -> list[list[str]]:
    """Hash-shuffle complete source games within each table and focal-seat stratum."""
    buckets: dict[tuple[str, int], list[str]] = {}
    for case in cases:
        if case["split"] != "TRAIN":
            raise Refused("cross-validation input includes a non-training case")
        key = (case["table_id"], case["focus"])
        buckets.setdefault(key, []).append(case["root_id"])
    expected = {(table, focus) for table in collect.TABLES for focus in range(4)}
    if set(buckets) != expected or any(len(group) != 16 for group in buckets.values()):
        raise Refused("TRAIN does not match the registered 16-root table-seat strata")
    assigned: list[list[str]] = [[] for _ in range(FOLDS)]
    for group in buckets.values():
        ordered = sorted(group, key=lambda root_id: (stream(PROTOCOL, "cv-fold", root_id), root_id))
        for index, root_id in enumerate(ordered):
            assigned[index % FOLDS].append(root_id)
    return [sorted(group) for group in assigned]


@dataclass(frozen=True)
class PairBatch:
    x: Tensor
    left: Tensor
    right: Tensor
    targets: Tensor
    weight: Tensor


def _features(row: Row) -> np.ndarray:
    if row["descriptor"]["split"] != "TRAIN":
        raise Refused("fit consumed a non-training observation")
    actions = row["legal_actions"]
    return np.asarray(_design(row["observation"], actions), dtype=np.float64)


def _preprocess(rows: Sequence[Row]) -> Row:
    matrices = [_features(row) for row in rows]
    weights = np.concatenate([np.full(len(x), 1.0 / len(x)) for x in matrices])
    matrix = np.concatenate(matrices)
    center = np.average(matrix, axis=0, weights=weights)
    scale = np.sqrt(np.average((matrix - center) ** 2, axis=0, weights=weights))
    scale[scale <= 1e-12] = 1.0
    return {"features": list(_FEATURE_NAMES), "center": center.tolist(), "scale": scale.tolist()}


def _pack(rows: Sequence[Row], pp: Row) -> PairBatch:
    import torch

    matrices = []
    left, right, targets, weights = [], [], [], []
    offset = 0
    for row in rows:
        x = _features(row)
        actions, returns = row["legal_actions"], row["returns"]
        if len(returns) != 8 or any(len(values) != len(actions) for values in returns):
            raise Refused(
                "training pair source lacks the complete legal action and repeat inventory"
            )
        pairs = list(combinations(range(len(actions)), 2))
        mass = 1.0 / (len(rows) * len(pairs) * len(returns))
        for values in returns:
            for u, v in pairs:
                left.append(offset + u)
                right.append(offset + v)
                targets.append(values[u] - values[v])
                weights.append(mass)
        matrices.append((x - pp["center"]) / pp["scale"])
        offset += len(actions)
    return PairBatch(
        torch.from_numpy(np.concatenate(matrices)),
        torch.tensor(left),
        torch.tensor(right),
        torch.tensor(targets, dtype=torch.float64),
        torch.tensor(weights, dtype=torch.float64),
    )


def _network() -> nn.Sequential:
    import torch
    from torch import nn

    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(INIT_SEED)
        return nn.Sequential(
            nn.Linear(FEATURES, HIDDEN, dtype=torch.float64),
            nn.Tanh(),
            nn.Linear(HIDDEN, 1, bias=False, dtype=torch.float64),
        )


def _mse(scores: Tensor, data: PairBatch) -> Tensor:
    residual = scores[data.left] - scores[data.right] - data.targets
    return data.weight.dot(residual.square())


def _checkpoints(
    training: PairBatch, lease: Deadline, penalty: float, checkpoints: Sequence[int]
) -> list[tuple[int, nn.Sequential, float]]:
    from copy import deepcopy

    import torch

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    model = _network()
    hidden, output = cast("nn.Linear", model[0]), cast("nn.Linear", model[2])
    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=LEARNING_RATE,
        betas=(0.9, 0.999),
        eps=1e-8,
        foreach=False,
    )
    endpoints = []
    for epoch in range(1, max(checkpoints) + 1):
        lease.check()
        optimizer.zero_grad(set_to_none=True)
        scores = model(training.x).squeeze(-1)
        mse = _mse(scores, training)
        l2 = hidden.weight.square().sum() + output.weight.square().sum()
        loss = mse + penalty * l2
        if not loss.isfinite().item():
            raise Refused("nonfinite nonlinear training objective")
        loss.backward()  # type: ignore[no-untyped-call]
        optimizer.step()
        if epoch in checkpoints:
            with torch.no_grad():
                fit_mse = float(_mse(model(training.x).squeeze(-1), training))
            endpoints.append((epoch, deepcopy(model), fit_mse))
    return endpoints


def _export(model: nn.Sequential, pp: Row, epochs: int, penalty: float) -> Row:
    hidden, output = cast("nn.Linear", model[0]), cast("nn.Linear", model[2])
    if hidden.bias is None:
        raise Refused("hidden-bias export does not match the registered network")
    return {
        "schema": SCHEMA,
        "preprocessing": pp,
        "preprocessing_sha256": collect._digest(pp),
        "hidden_units": HIDDEN,
        "init_seed": INIT_SEED,
        "epochs": epochs,
        "penalty": penalty,
        "hidden_weight": hidden.weight.detach().tolist(),
        "hidden_bias": hidden.bias.detach().tolist(),
        "output_weight": output.weight.detach().reshape(-1).tolist(),
    }


def score(model: Row, observation: Mapping[str, Any], actions: Sequence[int]) -> list[float]:
    """Teacher-free scoring from the public legal-role features."""
    pp = model["preprocessing"]
    if (
        model["schema"] != SCHEMA
        or model["hidden_units"] != HIDDEN
        or model["init_seed"] != INIT_SEED
        or pp["features"] != list(_FEATURE_NAMES)
        or model["preprocessing_sha256"] != collect._digest(pp)
    ):
        raise Refused("nonlinear model identity or feature contract changed")
    matrix = (np.asarray(_design(observation, actions)) - pp["center"]) / pp["scale"]
    z = np.tanh(matrix @ np.asarray(model["hidden_weight"]).T + model["hidden_bias"])
    result = z @ np.asarray(model["output_weight"])
    if result.shape != (len(actions),) or not np.isfinite(result).all():
        raise Refused("nonlinear scores are incomplete or nonfinite")
    return [float(value) for value in result]


def _ordered(rows: Sequence[Row]) -> list[Row]:
    return sorted(rows, key=lambda row: row["descriptor"]["root_id"])


def train_fold(rows: Sequence[Row], plan: list[list[str]], ordinal: int, lease: Deadline) -> Row:
    import torch

    valid_ids = set(plan[ordinal])
    train = _ordered([row for row in rows if row["descriptor"]["root_id"] not in valid_ids])
    valid = _ordered([row for row in rows if row["descriptor"]["root_id"] in valid_ids])
    if (len(train), len(valid)) != (192, 64):
        raise Refused("TRAIN fit and validation folds have the wrong independent root counts")
    pp = _preprocess(train)
    train_batch, valid_batch = _pack(train, pp), _pack(valid, pp)
    trials = []
    for penalty in PENALTIES:
        for epoch, endpoint, train_mse in _checkpoints(train_batch, lease, penalty, EPOCHS):
            model = _export(endpoint, pp, epoch, penalty)
            oof = []
            for row in valid:
                actions = row["legal_actions"]
                scores = score(model, row["observation"], actions)
                action = _select(actions, scores)
                chosen_reward = fmean(values[actions.index(action)] for values in row["returns"])
                oof.append(
                    {
                        "root_id": row["descriptor"]["root_id"],
                        "scores": scores,
                        "selected": action,
                        "selected_rank_reward": chosen_reward,
                    }
                )
            with torch.no_grad():
                valid_scores = torch.tensor(
                    [s for row in oof for s in row["scores"]], dtype=torch.float64
                )
                val_mse = float(_mse(valid_scores, valid_batch))
            trials.append(
                {
                    "epochs": epoch,
                    "penalty": penalty,
                    "model": model,
                    "model_sha256": collect._digest(model),
                    "train_mse": train_mse,
                    "validation_mse": val_mse,
                    "validation_selected_reward": fmean(r["selected_rank_reward"] for r in oof),
                    "oof": oof,
                }
            )
    return {
        "fold": ordinal,
        "training_root_ids": [r["descriptor"]["root_id"] for r in train],
        "validation_root_ids": [r["descriptor"]["root_id"] for r in valid],
        "preprocessing": pp,
        "trials": trials,
    }


def select(fold_records: Sequence[Row], plan: list[list[str]]) -> Row:
    ordered = sorted(fold_records, key=lambda r: r["fold"])
    if len(ordered) != FOLDS:
        raise Refused("all four disjoint folds are required for capacity selection")
    all_ids = {root for fold in plan for root in fold}
    values: dict[tuple[float, int], list[Row]] = {}
    expected_grid = {(penalty, epoch) for penalty in PENALTIES for epoch in EPOCHS}
    for ordinal, record in enumerate(ordered):
        validation = plan[ordinal]
        if (
            record["fold"] != ordinal
            or record["validation_root_ids"] != validation
            or record["training_root_ids"] != sorted(all_ids - set(validation))
        ):
            raise Refused("cross-fit fold receipt does not prove held-source separation")
        trials = record["trials"]
        for trial in trials:
            if [row["root_id"] for row in trial["oof"]] != validation:
                raise Refused("each trial must predict the entire held fold exactly once")
            values.setdefault((trial["penalty"], trial["epochs"]), []).append(trial)
        if (
            len(trials) != len(expected_grid)
            or {(t["penalty"], t["epochs"]) for t in trials} != expected_grid
        ):
            raise Refused("fold trial inventory differs from the frozen grid")
    grid = [
        {
            "penalty": key[0],
            "epochs": key[1],
            "oof_mse": fmean(r["validation_mse"] for r in metrics),
            "train_mse": fmean(r["train_mse"] for r in metrics),
            "oof_selected_reward": fmean(r["validation_selected_reward"] for r in metrics),
        }
        for key, metrics in sorted(values.items())
    ]
    best = min(row["oof_mse"] for row in grid)
    chosen = min(
        (row for row in grid if row["oof_mse"] <= best + 1e-12),
        key=lambda row: (-row["penalty"], row["epochs"]),
    )
    return {"grid": grid, "chosen": chosen, "folds": FOLDS, "oof_roots": len(all_ids)}


def fit_full(rows: Sequence[Row], choice: Row, lease: Deadline) -> Row:
    full = _ordered(rows)
    if len(full) != 256 or len({r["descriptor"]["root_id"] for r in full}) != 256:
        raise Refused("the endpoint must use the exact 256 frozen TRAIN sources")
    pp = _preprocess(full)
    ((epoch, endpoint, train_mse),) = _checkpoints(
        _pack(full, pp), lease, choice["penalty"], [choice["epochs"]]
    )
    model = _export(endpoint, pp, epoch, choice["penalty"])
    return {
        "model": model,
        "model_sha256": collect._digest(model),
        "fit_mse": train_mse,
        "training_roots": len(full),
    }
