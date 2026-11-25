"""Frozen split, role-value model and source-game-level evaluation for MIDTERM_ROLE_Q_72_01."""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from itertools import combinations
from statistics import fmean
from typing import Any

Row = dict[str, Any]
TABLES = ("S", "E", "M1", "M2")
ROUND_BANDS = ("EARLY", "MID", "LATE")
SOURCE_DOMAINS = {"TRAIN": 720100000, "HOLDOUT": 720200000, "QUAL": 720300000}
SHORT_BATCHES = 4
BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 720600001
RIDGE_ALPHA = 4.0
TOLERANCE = 1e-12
CONCORDANCE_MARGIN = 0.05
REWARD_MARGIN = 0.03
TABLE_REWARD_FLOOR = -0.10
GATE_LEVEL = 0.9875
METHODS = ("model", "original", "short")
TRUTH_FIELDS = ("rank_reward", "tie_share", "vp_margin")


def _digest(payload: Any) -> str:
    packed = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(packed.encode("utf-8")).hexdigest()


def make_split(*, qualification: bool = False) -> list[Row]:
    """Freeze one distinct source game per root before any of the simulation runs."""
    descriptors: list[Row] = []
    for table_index, table in enumerate(TABLES):
        if qualification:
            assignments = [("QUAL", table_index, table_index % 3, table_index)]
        else:
            assignments = [
                ("TRAIN", (seat + table_index) % 4, band, (band * 4 + seat) % 6)
                for band in range(3)
                for seat in range(4)
            ] + [
                ("HOLDOUT", (2 * band + position + table_index) % 4, band, 2 * band + position)
                for band in range(3)
                for position in range(2)
            ]
        counters: dict[str, int] = defaultdict(int)
        for split, focus, band, rotation in assignments:
            index = counters[split]
            counters[split] += 1
            descriptors.append(
                {
                    "root_id": f"{split.lower()}-{table}-{index:02}",
                    "source_seed": SOURCE_DOMAINS[split] + 100 * table_index + index,
                    "table_id": table,
                    "focus": focus,
                    "rotation": rotation,
                    "round_band": ROUND_BANDS[band],
                    "split": split,
                }
            )
    return descriptors


def audit_split(descriptors: Sequence[Row], *, qualification: bool = False) -> None:
    """Verify identities against the preregistered plan, not the observed outcomes."""
    expected = {row["root_id"]: row for row in make_split(qualification=qualification)}
    actual = {row["root_id"]: row for row in descriptors}
    if len(actual) != len(descriptors) or actual != expected:
        raise ValueError("source-game assignments differ from the preregistered split")
    if len({row["source_seed"] for row in descriptors}) != len(descriptors):
        raise ValueError("source seed appears in multiple roots")


def _audit_roots(roots: Sequence[Row], split: str) -> dict[str, Row]:
    expected = {row["root_id"]: row for row in make_split() if row["split"] == split}
    actual = {row["root_id"]: row for row in roots}
    if len(actual) != len(roots) or actual.keys() != expected.keys():
        raise ValueError(f"expected every reserved {split} root exactly once")
    fields = ("table_id", "split", "focus", "round_band", "rotation")
    for root_id, root in actual.items():
        if any(root[key] != expected[root_id][key] for key in fields):
            raise ValueError(f"root descriptor mismatch: {root_id}")
        _audit_blind(root)
    return actual


def _audit_blind(root: Row) -> dict[str, Any]:
    """Refuse hidden-science fields at model and baseline ingestion."""
    allowed = {
        "root_id",
        "split",
        "table_id",
        "focus",
        "round_band",
        "context",
        "observation",
        "legal_actions",
        "rotation",
    }
    if set(root) != allowed:
        raise ValueError("blind root fields differ from the registered public schema")
    context = root["context"]
    if set(context) != {"visible", "unseen", "discard", "initial_governor", "legal", "kind"}:
        raise ValueError("unknown public-context field")
    visible = context["visible"]
    visible_fields = {
        "observation_schema_version",
        "information_mode",
        "round",
        "governor",
        "phase",
        "current_role",
        "current_actor",
        "role_availability",
        "role_doubloon_bonuses",
        "visible_plantations",
        "quarry_supply",
        "colonist_supply",
        "colonist_ship",
        "vp_supply",
        "goods_supply",
        "trading_house",
        "cargo_ships",
        "players",
        "events",
        "game_over",
        "debug",
        "governor_relative_seat",
        "current_actor_relative_seat",
    }
    player_fields = {
        "seat",
        "name",
        "doubloons",
        "secret_vp",
        "secret_vp_hidden",
        "goods",
        "plantations",
        "quarries",
        "buildings",
        "san_juan_colonists",
        "selected_role",
        "absolute_seat",
        "relative_seat",
    }
    if set(visible) != visible_fields or any(
        set(player) != player_fields for player in visible["players"]
    ):
        raise ValueError("unknown field in public snapshot")
    if (
        visible["debug"]
        or visible["game_over"]
        or any(player["secret_vp"] is not None for player in visible["players"])
    ):
        raise ValueError("omniscient or terminal context refused")
    if context["kind"] != "choose_role" or visible["current_actor"] != root["focus"]:
        raise ValueError("unexpected root kind or focus actor")
    arrays = _audit_feature_inputs(root["observation"])
    observed = [index for index, item in enumerate(arrays["action_mask"]) if item]
    public = [index for index, item in enumerate(context["legal"]) if item]
    if not 4 <= len(observed) <= 7 or observed != public or observed != root["legal_actions"]:
        raise ValueError("candidate set is not the full legal role set")
    return arrays


def predict_baselines(root: Row, focal_policy: Any) -> Row:
    """Use the same blind observations and all legal options for both frozen baselines."""
    from finite_search import short
    from finite_search.search import logits, stream
    from finite_search.work import context_from

    observation = _audit_blind(root)
    context = context_from(root["context"])
    actions = root["legal_actions"]
    # Derive randomness from the public input alone in a distinct simulation domain.
    seed = stream(
        "MIDTERM_ROLE_Q_72_01",
        "short-baseline-only",
        _digest([root["observation"], root["context"]["visible"]["events"]]),
    )
    all_logits = logits(focal_policy, observation)
    original = [float(all_logits[action]) for action in actions]
    decision = short.choose(
        context, observation, focal_policy, seed, 1, replay_batches=SHORT_BATCHES
    )
    if (
        decision.complete_batches != SHORT_BATCHES
        or decision.discarded_rollouts
        or decision.fallback is not None
        or sorted(decision.candidates) != actions
    ):
        raise ValueError("short reference did not finish all preregistered candidate batches")
    short_scores = dict(zip(decision.candidates, decision.value_sums, strict=True))
    return {
        "root_id": root["root_id"],
        "legal_actions": actions,
        "original": original,
        "short": [short_scores[action] / SHORT_BATCHES for action in actions],
        "short_batches": SHORT_BATCHES,
        "short_terminal_rollouts": decision.terminal_rollouts,
    }


def _index_targets(
    candidates: Mapping[str, Sequence[int]], labels: Sequence[Row]
) -> dict[str, dict[int, list[Row]]]:
    grouped: dict[str, dict[int, list[Row]]] = {
        root_id: {action: [] for action in actions} for root_id, actions in candidates.items()
    }
    for row in labels:
        root_id, action, repeat = row["root_id"], row["action_id"], row["replicate"]
        if root_id not in grouped or action not in grouped[root_id] or repeat not in range(4):
            raise ValueError("terminal evidence outside frozen roots, candidates or repeats")
        if any(not math.isfinite(row[key]) for key in TRUTH_FIELDS):
            raise ValueError("nonfinite terminal evidence")
        grouped[root_id][action].append(row)
    for by_action in grouped.values():
        for repeats in by_action.values():
            repeats.sort(key=lambda row: row["replicate"])
            if [row["replicate"] for row in repeats] != list(range(4)):
                raise ValueError("every candidate needs four distinct terminal repeats")
    return grouped


def _equal(left: float, right: float) -> bool:
    return math.isclose(left, right, rel_tol=0.0, abs_tol=TOLERANCE)


def _select(actions: Sequence[int], scores: Sequence[float]) -> int:
    best = max(scores)
    return min(action for action, score in zip(actions, scores, strict=True) if _equal(score, best))


def _rank_metrics(prediction: Sequence[float], truth: Sequence[float]) -> Row:
    count = ties = 0
    matches = 0.0
    for i, j in combinations(range(len(truth)), 2):
        if _equal(truth[i], truth[j]):
            continue
        count += 1
        if _equal(prediction[i], prediction[j]):
            matches += 0.5
            ties += 1
        elif (prediction[i] > prediction[j]) == (truth[i] > truth[j]):
            matches += 1
    return {
        "concordance": matches / count if count else None,
        "pair_coverage": count / math.comb(len(truth), 2),
        "prediction_tie_fraction": ties / count if count else None,
        "comparable_pairs": count,
    }


def _difference(left: float | None, right: float | None) -> float | None:
    return None if left is None or right is None else left - right


def _flatten_root(row: Row, by_action: Mapping[int, Sequence[Row]]) -> Row:
    actions = row["legal_actions"]
    means = {
        field: {action: fmean(repeat[field] for repeat in by_action[action]) for action in actions}
        for field in TRUTH_FIELDS
    }
    truth = [means["rank_reward"][action] for action in actions]
    first = [fmean(repeat["rank_reward"] for repeat in by_action[action][:2]) for action in actions]
    second = [
        fmean(repeat["rank_reward"] for repeat in by_action[action][2:]) for action in actions
    ]
    stability = _rank_metrics(first, second)
    first_best = {
        action for action, score in zip(actions, first, strict=True) if _equal(score, max(first))
    }
    second_best = {
        action for action, score in zip(actions, second, strict=True) if _equal(score, max(second))
    }
    result: Row = {
        "root_id": row["root_id"],
        "table_id": row["table_id"],
        "round_band": row["round_band"],
        "focus": row["focus"],
        "candidate_count": len(actions),
        "truth": means,
        "reward_all_tied": all(_equal(score, truth[0]) for score in truth),
        "stability_2plus2": {
            **stability,
            "reverse_concordance": _rank_metrics(second, first)["concordance"],
            "reverse_pair_coverage": _rank_metrics(second, first)["pair_coverage"],
            "top_overlap": bool(first_best & second_best),
            "top_set_equal": first_best == second_best,
            "tie_resolved_top_equal": min(first_best) == min(second_best),
        },
        "methods": {},
        "paired_model_differences": {},
    }
    for method in METHODS:
        scores = row["scores"][method]
        chosen = _select(actions, scores)
        result["methods"][method] = {
            **_rank_metrics(scores, truth),
            "selected": chosen,
            **{field: means[field][chosen] for field in TRUTH_FIELDS},
        }
    for baseline in METHODS[1:]:
        model_row, baseline_row = result["methods"]["model"], result["methods"][baseline]
        result["paired_model_differences"][baseline] = {
            field: _difference(model_row[field], baseline_row[field])
            for field in ("concordance", *TRUTH_FIELDS)
        }
    return result


def _mean(values: Sequence[float | None]) -> float | None:
    available = [value for value in values if value is not None]
    return fmean(available) if available else None


def _root_metrics(row: Row) -> dict[str, float | None]:
    values: dict[str, float | None] = {}
    for method in METHODS:
        for field, value in row["methods"][method].items():
            if field not in {"selected", "comparable_pairs"}:
                values[f"{method}.{field}"] = value
    for baseline in METHODS[1:]:
        for field, value in row["paired_model_differences"][baseline].items():
            values[f"model_minus_{baseline}.{field}"] = value
    for field, value in row["stability_2plus2"].items():
        if field != "comparable_pairs":
            values[f"stability_2plus2.{field}"] = value
    return values


def _quantile(values: Sequence[float], quantile: float) -> float:
    offset = (len(values) - 1) * quantile
    lower = math.floor(offset)
    upper = math.ceil(offset)
    return values[lower] + (offset - lower) * (values[upper] - values[lower])


def _summary(rows: Sequence[Row], *, intervals: bool) -> Row:
    metrics = [_root_metrics(row) for row in rows]
    fields = tuple(metrics[0])
    out = {
        "source_roots": len(rows),
        "all_tied_roots": sum(row["reward_all_tied"] for row in rows),
        "comparable_roots": sum(not row["reward_all_tied"] for row in rows),
        "candidate_count": sum(row["candidate_count"] for row in rows),
        "candidate_pair_count": sum(math.comb(row["candidate_count"], 2) for row in rows),
        "comparable_pair_count": sum(row["methods"]["model"]["comparable_pairs"] for row in rows),
        "metrics": {field: {"mean": _mean([row[field] for row in metrics])} for field in fields},
    }
    if intervals:
        groups = [
            [index for index, row in enumerate(rows) if row["table_id"] == table]
            for table in TABLES
        ]
        rng = random.Random(BOOTSTRAP_SEED)
        draws: dict[str, list[float]] = {field: [] for field in fields}
        for _ in range(BOOTSTRAP_DRAWS):
            sample = [rng.choice(group) for group in groups for _ in group]
            for field, values in draws.items():
                value = _mean([metrics[index][field] for index in sample])
                if value is not None:
                    values.append(value)
        for field, values in draws.items():
            values.sort()
            summary = out["metrics"][field]
            summary["defined_bootstrap_draws"] = len(values)
            for level, key in ((0.95, "ci_95"), (GATE_LEVEL, "ci_9875")):
                tail = (1.0 - level) / 2.0
                summary[key] = (
                    [_quantile(values, tail), _quantile(values, 1.0 - tail)] if values else None
                )
    return out


def evaluate_holdout(seal: Row, holdout_labels: Sequence[Row]) -> Row:
    """Join only sealed predictions and held-out terminal evidence."""
    content = {key: value for key, value in seal.items() if key != "seal_sha256"}
    if seal["seal_sha256"] != _digest(content):
        raise ValueError("prediction seal digest mismatch")
    rows = seal["rows"]
    expected = [row for row in make_split() if row["split"] == "HOLDOUT"]
    keys = ("root_id", "table_id", "focus", "round_band")
    if len(rows) != len(expected) or any(
        any(row[key] != plan[key] for key in keys) for row, plan in zip(rows, expected, strict=True)
    ):
        raise ValueError("prediction seal does not contain the prescribed holdout")
    candidates = {row["root_id"]: row["legal_actions"] for row in rows}
    targets = _index_targets(candidates, holdout_labels)
    results = [_flatten_root(row, targets[row["root_id"]]) for row in rows]
    pooled = _summary(results, intervals=True)
    tables = {
        table: _summary([row for row in results if row["table_id"] == table], intervals=True)
        for table in TABLES
    }
    tests = {
        f"model_minus_{baseline}.{field}": margin
        for baseline in METHODS[1:]
        for field, margin in (("concordance", CONCORDANCE_MARGIN), ("rank_reward", REWARD_MARGIN))
    }
    gate_components = {}
    for field, margin in tests.items():
        estimate = pooled["metrics"][field]["mean"]
        interval = pooled["metrics"][field]["ci_9875"]
        gate_components[field] = {
            "margin": margin,
            "positive": estimate is not None and estimate >= margin and interval[0] > 0.0,
            "negative": estimate is not None and estimate <= -margin and interval[1] < 0.0,
        }
    table_guard = all(
        table["metrics"][f"model_minus_{baseline}.rank_reward"]["mean"] >= TABLE_REWARD_FLOOR
        for table in tables.values()
        for baseline in METHODS[1:]
    )
    if all(test["positive"] for test in gate_components.values()) and table_guard:
        outcome = "MODEL_WINS"
    elif any(test["negative"] for test in gate_components.values()):
        outcome = "MODEL_DEGRADES"
    else:
        outcome = "INSUFFICIENT_EVIDENCE"
    return {
        "seal_sha256": seal["seal_sha256"],
        "outcome": outcome,
        "optional_game_scientific_gate": outcome == "MODEL_WINS",
        "gate": {**gate_components, "table_reward_guard": table_guard},
        "terminal_metric_definitions": {
            "rank_reward": (
                "Existing terminal_rank: 1 - 2*i/(K-1) for zero-based rank-group index i "
                "among K rank groups. A single group receives 1."
            ),
            "tie_share": "1 divided by first-place tie-group size for any winner, otherwise 0.",
            "vp_margin": "Focal final VP minus the highest opponent final VP.",
            "pair_concordance": (
                "Root-mean over empirical non-tied truth pairs; predicted ties receive 0.5. "
                "All-truth-tied roots only contribute to coverage and selection metrics."
            ),
            "selected_role": "Highest method score; ties within 1e-12 use smallest action ID.",
            "interval": "Percentile bootstrap, resample whole source roots within each table.",
        },
        "bootstrap_draws": BOOTSTRAP_DRAWS,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "source_root_summary": pooled,
        "per_table": tables,
        "per_root": results,
    }


_BASE_FEATURES = (
    "round",
    "available_roles",
    "colonist_supply",
    "vp_supply",
    "colonist_ship",
    "own_vp",
    "cash_advantage",
    "goods_advantage",
    "occupied_island_advantage",
    "building_advantage",
    "colonist_advantage",
    "trade_house_fill",
    "ship_space",
    "role_doubloons",
)
_ROLE_INTERACTIONS = (
    "round",
    "vp_supply",
    "cash_advantage",
    "goods_advantage",
    "occupied_island_advantage",
    "building_advantage",
    "colonist_advantage",
)
_ROLE_ACTIONS = tuple(range(7))
_FEATURE_NAMES = _BASE_FEATURES + tuple(
    f"role_{action}_{name}" for action in _ROLE_ACTIONS for name in ("offset", *_ROLE_INTERACTIONS)
)


def _audit_feature_inputs(observation: Mapping[str, Any]) -> dict[str, Any]:
    """Read only the exact rules-visible v2 policy observation contract."""
    import numpy as np

    from puerto_rico.rl.observation import POLICY_OBSERVATION_SPEC, validate_policy_observation

    spec = POLICY_OBSERVATION_SPEC
    if observation.keys() != spec.shapes.keys():
        raise ValueError("model input is not a projected rules-visible observation")
    arrays = {}
    for key, dtype in spec.dtypes.items():
        raw = np.asarray(observation[key])
        array = raw.astype(dtype, copy=False)
        if not np.array_equal(array, raw):
            raise ValueError(f"invalid observation values for {key}")
        arrays[key] = array
    validate_policy_observation(arrays)
    players = arrays["players"]
    if (
        list(players[:, 0]) != [0, 1, 2, 3]
        or players[0, 3] != 0
        or np.any(players[1:, 2] != -1)
        or np.any(players[1:, 3] != 1)
        or np.any(arrays["final_scores"] != -1)
        or np.any(arrays["rank_by_player"] != -1)
        or arrays["global_features"][11] != 0
    ):
        raise ValueError("private opponent VP, terminal information or noncanonical view refused")
    return arrays


def _design(observation: Mapping[str, Any], legal_actions: Sequence[int]) -> list[list[float]]:
    from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
    from puerto_rico.core.enums import Role

    arrays = _audit_feature_inputs(observation)
    mask = arrays["action_mask"]
    actual = [index for index, enabled in enumerate(mask) if enabled]
    if (
        actual != list(legal_actions)
        or not 4 <= len(actual) <= 7
        or any(action not in _ROLE_ACTIONS for action in actual)
    ):
        raise ValueError("model scores only full legal role sets")
    globals_, players = arrays["global_features"], arrays["players"]

    def advantage(values: Any) -> float:
        return float(values[0]) - fmean(values[1:])

    features = {
        "round": float(globals_[0]),
        "available_roles": float(len(actual)),
        "colonist_supply": float(globals_[5]),
        "vp_supply": float(globals_[8]),
        "colonist_ship": float(globals_[6]),
        "own_vp": float(players[0, 2]),
        "cash_advantage": advantage(players[:, 1]),
        "goods_advantage": advantage(players[:, 5]),
        "occupied_island_advantage": advantage(arrays["island"][:, :, 1].sum(axis=1)),
        "building_advantage": advantage(arrays["buildings"][:, :, 0].sum(axis=1)),
        "colonist_advantage": advantage(players[:, 11]),
        "trade_house_fill": float(globals_[10]),
        "ship_space": float(arrays["ships"][:, 3].sum()),
    }
    role_rows = {action: tuple(Role).index(role) for action, role in enumerate(FOUR_PLAYER_ROLES)}
    if tuple(role_rows) != _ROLE_ACTIONS:
        raise ValueError("role-action schema changed")
    for action, role_row in role_rows.items():
        if bool(arrays["roles"][role_row, 0]) != (action in actual):
            raise ValueError("role availability and action mask disagree")
    design = []
    for action in actual:
        features["role_doubloons"] = float(arrays["roles"][role_rows[action], 1])
        vector = [features[name] for name in _BASE_FEATURES]
        for role in _ROLE_ACTIONS:
            if role == action:
                vector.extend([1.0, *(features[name] for name in _ROLE_INTERACTIONS)])
            else:
                vector.extend([0.0] * (1 + len(_ROLE_INTERACTIONS)))
        design.append(vector)
    return design


def fit_model(train_roots: Sequence[Row], train_labels: Sequence[Row]) -> Row:
    """Fit a predeclared weighted ridge model using all and only 48 train roots."""
    import numpy as np

    roots = _audit_roots(train_roots, "TRAIN")
    candidates = {root_id: root["legal_actions"] for root_id, root in roots.items()}
    targets = _index_targets(candidates, train_labels)
    design: list[list[float]] = []
    response: list[float] = []
    weights: list[float] = []
    evidence = []
    for root_id in sorted(roots):
        root = roots[root_id]
        actions = candidates[root_id]
        root_design = _design(root["observation"], actions)
        means = []
        for action in actions:
            rewards = [row["rank_reward"] for row in targets[root_id][action]]
            means.append(fmean(rewards))
            evidence.append([root_id, action, rewards])
        design.extend(root_design)
        response.extend(means)
        weights.extend([1.0 / len(actions)] * len(actions))
    x, y, w = np.asarray(design), np.asarray(response), np.asarray(weights)
    center = np.average(x, axis=0, weights=w)
    scale = np.sqrt(np.average((x - center) ** 2, axis=0, weights=w))
    scale[scale <= TOLERANCE] = 1.0
    standardized = (x - center) / scale
    intercept = float(np.average(y, weights=w))
    weighted = standardized.T * w
    coefficients = np.linalg.solve(
        weighted @ standardized + RIDGE_ALPHA * np.eye(len(_FEATURE_NAMES)),
        weighted @ (y - intercept),
    )
    return {
        "schema": "midterm-role-q-ridge-v1",
        "features": list(_FEATURE_NAMES),
        "alpha": RIDGE_ALPHA,
        "intercept": intercept,
        "center": center.tolist(),
        "scale": scale.tolist(),
        "coefficients": coefficients.tolist(),
        "train_roots": len(roots),
        "train_action_targets": len(response),
        "training_input_sha256": _digest([design, evidence]),
    }


def model_scores(
    model: Row, observation: Mapping[str, Any], legal_actions: Sequence[int]
) -> list[float]:
    """Score candidates from the visible observation and frozen model alone."""
    import numpy as np

    if (
        model["schema"] != "midterm-role-q-ridge-v1"
        or model["features"] != list(_FEATURE_NAMES)
        or model["alpha"] != RIDGE_ALPHA
        or model["train_roots"] != 48
    ):
        raise ValueError("frozen shared model schema or hyperparameter mismatch")
    x = np.asarray(_design(observation, legal_actions))
    center, scale, coefficients = (
        np.asarray(model[key], dtype=float) for key in ("center", "scale", "coefficients")
    )
    if any(vector.shape != (len(_FEATURE_NAMES),) for vector in (center, scale, coefficients)):
        raise ValueError("model coefficient or preprocessor shape mismatch")
    if np.any(scale <= 0):
        raise ValueError("invalid scale")
    scores = model["intercept"] + ((x - center) / scale) @ coefficients
    if not np.isfinite(scores).all():
        raise ValueError("nonfinite shared model scores")
    return [float(score) for score in scores]


def select_model_role(
    model: Row, observation: Mapping[str, Any], legal_actions: Sequence[int]
) -> int:
    """Use the common deterministic policy for exact ties."""
    return _select(legal_actions, model_scores(model, observation, legal_actions))


def seal_predictions(model: Row, holdout_roots: Sequence[Row], baseline_rows: Sequence[Row]) -> Row:
    """Hash every model and baseline prediction without reading terminal holdout outcomes."""
    roots = _audit_roots(holdout_roots, "HOLDOUT")
    by_root = {baseline["root_id"]: baseline for baseline in baseline_rows}
    if len(by_root) != len(baseline_rows) or by_root.keys() != roots.keys():
        raise ValueError("frozen baseline set differs from prescribed holdout")
    rows = []
    for plan in make_split():
        if plan["split"] != "HOLDOUT":
            continue
        root_id = plan["root_id"]
        root, baseline = roots[root_id], by_root[root_id]
        actions = root["legal_actions"]
        if baseline["legal_actions"] != actions or baseline["short_batches"] != SHORT_BATCHES:
            raise ValueError("baseline must score every candidate for all complete short batches")
        base_scores = {key: baseline[key] for key in METHODS[1:]}
        if any(
            len(scores) != len(actions) or not all(math.isfinite(x) for x in scores)
            for scores in base_scores.values()
        ):
            raise ValueError("incomplete or nonfinite baseline scores")
        rows.append(
            {
                "root_id": root_id,
                "table_id": root["table_id"],
                "round_band": root["round_band"],
                "focus": root["focus"],
                "legal_actions": actions,
                "scores": {
                    "model": model_scores(model, root["observation"], actions),
                    **base_scores,
                },
                "blind_root_sha256": _digest(root),
                "baseline_sha256": _digest(baseline),
            }
        )
    seal = {
        "schema": "midterm-role-q-seal-v1",
        "model_sha256": _digest(model),
        "split_sha256": _digest(make_split()),
        "short_batches": SHORT_BATCHES,
        "rows": rows,
    }
    return {**seal, "seal_sha256": _digest(seal)}
