"""Public pre-action features and the frozen E6 consequence regression gate.

Only counterfactual terminal outcomes are supervision. Prediction consumes the
existing rules-visible observation and the two proposed semantic actions; it
never advances either action to inspect a real hidden-state afterstate.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, cast

import numpy as np
from numpy.typing import NDArray

from puerto_rico.core.enums import BuildingKind, Good, Role
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.expert_pool_p2_observation import CONTRACT as OBSERVATION_CONTRACT
from puerto_rico.rl.expert_pool_p2_observation import encode

CONTRACT = "e6-public-consequence-rbf-gate-v1"
RIDGE = 1.0
THRESHOLD = 0.50
ACTION_TYPES = (
    "choose_role",
    "build_building",
    "sell_good",
    "submit_colonist_allocation",
    "pass_optional_action",
)
ROLES = tuple(item.value for item in Role)
BUILDINGS = tuple(item.value for item in BuildingKind)
GOODS = tuple(item.value for item in Good)
TARGETS = tuple(
    f"{kind}:{i}" for kind in ("plantation", "quarry", "building") for i in range(12)
) + ("san_juan",)
ACTION_DIM = len(ACTION_TYPES) + len(ROLES) + len(BUILDINGS) + len(GOODS) + len(TARGETS)
FEATURE_DIMS = (6144 + 3, ACTION_DIM, ACTION_DIM)
KINDS = {
    "choose_role": ("choose_role",),
    "choose_building_or_pass": ("build_building", "pass_optional_action"),
    "choose_good_or_pass": ("sell_good", "pass_optional_action"),
    "colonist_allocation": ("submit_colonist_allocation",),
}
type Array = NDArray[np.float64]
type Blocks = tuple[Array, Array, Array]


def action_vector(action: Mapping[str, Any]) -> Array:
    """Encode the four admitted action families with stable catalog indices."""
    kind = action.get("action_type")
    if kind not in ACTION_TYPES:
        raise ValueError("Unsupported gate semantic action")
    result: Array = np.zeros(ACTION_DIM, dtype=np.float64)
    result[ACTION_TYPES.index(kind)] = 1.0
    offset = len(ACTION_TYPES)
    if kind == "choose_role":
        result[offset + ROLES.index(action["role"])] = 1.0
    offset += len(ROLES)
    if kind == "build_building":
        result[offset + BUILDINGS.index(action["building"])] = 1.0
    offset += len(BUILDINGS)
    if kind == "sell_good":
        result[offset + GOODS.index(action["good"])] = 1.0
    offset += len(GOODS)
    if kind == "submit_colonist_allocation":
        seen = set()
        total = 0
        for target, amount in action["placements"]:
            if (
                target not in TARGETS
                or target in seen
                or type(amount) is not int
                or not 0 <= amount <= 79
            ):
                raise ValueError("Invalid gate allocation target or amount")
            seen.add(target)
            total += amount
            result[offset + TARGETS.index(target)] = amount
        if total > 79:
            raise ValueError("Gate allocation exceeds the public colonist bound")
    return result


def feature_blocks(
    env: PuertoRicoEnv,
    p_action: Mapping[str, Any],
    e_action: Mapping[str, Any],
    parent: int,
) -> Blocks:
    """Read only the current rules-visible input and public proposed actions."""
    if type(parent) is not int or parent not in range(3):
        raise ValueError("Gate requires a registered focal parent")
    if env.state is None or env.state.pending_decision is None:
        raise ValueError("Gate requires a current semantic decision")
    kind = env.state.pending_decision.kind.value
    if kind not in KINDS or any(
        a.get("action_type") not in KINDS[kind] for a in (p_action, e_action)
    ):
        raise ValueError("Gate actions do not match an admitted decision kind")
    frame = encode(env, env.agent_selection)
    if frame.contract != OBSERVATION_CONTRACT or frame.flat.shape != (6144,):
        raise ValueError("Gate observation contract changed")
    identity: Array = np.zeros(3, dtype=np.float64)
    identity[parent] = 1.0
    blocks = (
        np.concatenate((frame.flat.astype(np.float64), identity)),
        action_vector(p_action),
        action_vector(e_action),
    )
    _blocks(blocks)
    return blocks


def _blocks(value: Sequence[Any]) -> Blocks:
    if len(value) != 3:
        raise ValueError("Gate requires three feature blocks")
    arrays = tuple(np.asarray(block, dtype=np.float64) for block in value)
    if any(
        block.shape != (size,) or not np.isfinite(block).all()
        for block, size in zip(arrays, FEATURE_DIMS, strict=True)
    ):
        raise ValueError("Gate feature block has invalid shape or nonfinite values")
    return cast(Blocks, arrays)


def _distance(left: Array, right: Array) -> Array:
    # The clamp removes only floating-point cancellation around exact equality.
    return np.maximum(
        np.sum(left * left, axis=1)[:, None]
        + np.sum(right * right, axis=1)[None, :]
        - 2 * left @ right.T,
        0.0,
    )


def fit(xs: Sequence[Sequence[Any]], ys: Sequence[float]) -> dict[str, Any]:
    """Fit one fixed endpoint; normalization and bandwidth use training X only."""
    if len(xs) < 2:
        raise ValueError("Gate requires at least two training roots")
    data = [_blocks(row) for row in xs]
    y: Array = np.asarray(ys, dtype=np.float64)
    if y.shape != (len(data),) or not np.isfinite(y).all():
        raise ValueError("Gate targets have invalid shape or nonfinite values")
    means, scales, active_columns, standardized = [], [], [], []
    for i in range(len(FEATURE_DIMS)):
        block = np.stack([row[i] for row in data])
        mean = block.mean(axis=0)
        std = block.std(axis=0)
        active = std > 0
        scale = np.where(active, std, 1.0)
        means.append(mean)
        scales.append(scale)
        active_columns.append(active)
        standardized.append((block - mean) / scale * active / np.sqrt(max(int(active.sum()), 1)))
    x = np.concatenate(standardized, axis=1)
    distance = _distance(x, x)
    # Repeated first-opportunity observations are legitimate rows. Give exact
    # duplicate inputs exact zero distance before selecting a nonzero bandwidth.
    _, groups = np.unique(x, axis=0, return_inverse=True)
    distance[groups[:, None] == groups[None, :]] = 0.0
    positive = distance[np.triu_indices(len(x), 1)]
    positive = positive[positive > 0]
    # Identical feature rows carry no distinctions; the centered fit is constant.
    bandwidth = float(np.median(positive)) if len(positive) else 1.0
    kernel = np.exp(-distance / (2.0 * bandwidth))
    kernel_mean = kernel.mean(axis=0)
    kernel_grand_mean = float(kernel.mean())
    centered = kernel - kernel_mean[None, :] - kernel_mean[:, None] + kernel_grand_mean
    target_mean = float(y.mean())
    alpha = np.linalg.solve(centered + RIDGE * np.eye(len(y)), y - target_mean)
    if not np.isfinite(alpha).all():
        raise FloatingPointError("Nonfinite gate regression endpoint")
    return dict(
        contract=CONTRACT,
        observation_contract=OBSERVATION_CONTRACT,
        dimensions=FEATURE_DIMS,
        ridge=RIDGE,
        threshold=THRESHOLD,
        samples=len(data),
        means=means,
        scales=scales,
        active_columns=active_columns,
        train_x=x,
        bandwidth_squared=bandwidth,
        identical_features=not len(positive),
        kernel_mean=kernel_mean,
        kernel_grand_mean=kernel_grand_mean,
        target_mean=target_mean,
        alpha=alpha,
        fitted_endpoints=1,
        optimizer_updates=0,
    )


def predict(model: Mapping[str, Any], blocks: Sequence[Any]) -> float:
    """Apply saved training statistics without changing the model or any RNG."""
    if (
        model.get("contract") != CONTRACT
        or model.get("observation_contract") != OBSERVATION_CONTRACT
        or tuple(model.get("dimensions", ())) != FEATURE_DIMS
        or model.get("ridge") != RIDGE
        or model.get("threshold") != THRESHOLD
        or model.get("fitted_endpoints") != 1
    ):
        raise ValueError("Gate model contract or fixed configuration changed")
    arrays = _blocks(blocks)
    pieces = []
    for i, dimension in enumerate(FEATURE_DIMS):
        mean, scale = (np.asarray(model[key][i], dtype=np.float64) for key in ("means", "scales"))
        active = np.asarray(model["active_columns"][i])
        if (
            mean.shape != (dimension,)
            or scale.shape != (dimension,)
            or active.shape != (dimension,)
            or active.dtype != np.bool_
            or not np.isfinite(mean).all()
            or not np.isfinite(scale).all()
            or np.any(scale <= 0)
        ):
            raise ValueError("Invalid saved gate training normalization")
        pieces.append((arrays[i] - mean) / scale * active / np.sqrt(max(int(active.sum()), 1)))
    x = np.concatenate(pieces)[None, :]
    train = np.asarray(model["train_x"], dtype=np.float64)
    n = model["samples"]
    alpha = np.asarray(model["alpha"], dtype=np.float64)
    average = np.asarray(model["kernel_mean"], dtype=np.float64)
    bandwidth = float(model["bandwidth_squared"])
    if (
        type(n) is not int
        or n < 2
        or train.shape != (n, sum(FEATURE_DIMS))
        or alpha.shape != (n,)
        or average.shape != (n,)
        or bandwidth <= 0
        or not np.isfinite(bandwidth)
        or not all(np.isfinite(a).all() for a in (train, alpha, average))
    ):
        raise ValueError("Invalid saved gate regression arrays")
    distance = _distance(x, train)[0]
    distance[np.all(train == x[0], axis=1)] = 0.0
    kernel = np.exp(-distance / (2.0 * bandwidth))
    centered = kernel - kernel.mean() - average + float(model["kernel_grand_mean"])
    result = float(model["target_mean"] + centered @ alpha)
    if not np.isfinite(result):
        raise FloatingPointError("Nonfinite gate prediction")
    return result


def accept(model: Mapping[str, Any], blocks: Sequence[Any]) -> bool:
    """Use the single preregistered half-point adoption threshold."""
    return predict(model, blocks) >= THRESHOLD
