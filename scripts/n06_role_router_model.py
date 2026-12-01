"""Learn a fixed three-head Ridge router from complete, matched N05 outcomes."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import math
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")

import numpy as np
from experiment_ops.core import checked, copy_verified, encoded, publish, read
from numpy.typing import NDArray

from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import BuildingKind, DecisionKind, Good, InformationMode, Role
from scripts.n05_role_economy_policy import CAPTAIN_ID, ROLE_IDS

PROTOCOL = "pr-final-20261202-role-router-n6"
MODEL_BASENAME = "n06-role-router-ridge-model.json"
OOF_BASENAME = "n06-role-router-oof.json"
FIT_RECEIPT_BASENAME = "n06-role-router-fit-receipt.json"
N05_EXIT_PATH = Path("evidence/native-exit.json")
N05_SEED_COUNT = 48
TABLES = ("T_S", "T_X", "T_E", "T_E6")
TARGET_ARMS = ("B", "C", "D")
FOLDS = 6
RIDGE_PENALTY = 32.0
THRESHOLD = 0.10
FEATURE_NAMES = (
    "round",
    "own_doubloons",
    "own_minus_opponent_mean_doubloons",
    "used_city_spaces",
    "occupied_quarries",
    "own_held_barrels",
    "maximum_opponent_held_barrels",
    "forecast_craftsman_lead_barrels",
    "own_maximum_opening_load_barrels",
    "maximum_opponent_opening_load_barrels",
    "captain_card_doubloons",
    "craftsman_card_doubloons",
    "best_other_role_immediate_cash_minus_captain_card_doubloons",
    "vp_supply",
    "colonist_supply",
    "colonist_ship",
    "captain_eligible",
    "craftsman_eligible",
    *(f"original_role_{role.value}" for role in Role),
)


def digest(value: Any) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def _max_opening_load(row: Mapping[str, Any]) -> int:
    return max(
        (
            0,
            *(item["barrels"] for item in row["physical_ship_options"]),
            *row["wharf_goods"].values(),
        )
    )


def feature_vector(
    observation: Mapping[str, Any], original_action_id: int, evidence: Mapping[str, Any]
) -> NDArray[np.float64]:
    """Project the fixed public quantities from the first eligible, nonending root."""
    captain, craftsman = evidence["captain"], evidence["craftsman"]
    flags = (captain["eligible"], craftsman["eligible"])
    if (
        observation.get("information_mode") != InformationMode.RULES_VISIBLE.value
        or observation.get("debug") is not False
        or evidence["original_action_id"] != original_action_id
        or (observation["round"], observation["current_actor"])
        != (evidence["round"], evidence["focal_seat"])
        or evidence["ending_events"]
        or any(type(value) is not bool for value in flags)
        or not any(flags)
        or original_action_id not in ROLE_IDS.values()
    ):
        raise ValueError("N06 requires an eligible, nonending public role root")
    own = next(
        player for player in observation["players"] if player["seat"] == evidence["focal_seat"]
    )
    others = [player for player in observation["players"] if player["seat"] != own["seat"]]
    loading = captain["load_by_seat"]
    if len(others) != 3 or len(loading) != 4 or loading[0]["seat"] != own["seat"]:
        raise ValueError("N06 needs one focal and three opposing public player boards")
    own_cash = own["doubloons"]
    role_coins = observation["role_doubloon_bonuses"]
    captain_cash = role_coins[Role.CAPTAIN.value]
    other_role_cash = max(
        row["immediate_cash"]
        for row in evidence["role_candidates"]
        if row["action_id"] != CAPTAIN_ID
    )
    vector = np.asarray(
        (
            observation["round"],
            own_cash,
            own_cash - sum(player["doubloons"] for player in others) / 3,
            sum(
                BUILDING_CATALOG[BuildingKind(tile["kind"])].city_spaces
                for tile in own["buildings"]
            ),
            sum(tile["colonists"] > 0 for tile in own["quarries"]),
            sum(own["goods"][good.value] for good in Good),
            max(sum(player["goods"][good.value] for good in Good) for player in others),
            craftsman["lead_barrels"],
            _max_opening_load(loading[0]),
            max(_max_opening_load(row) for row in loading[1:]),
            captain_cash,
            role_coins[Role.CRAFTSMAN.value],
            other_role_cash - captain_cash,
            observation["vp_supply"],
            observation["colonist_supply"],
            observation["colonist_ship"],
            *map(int, flags),
            *(int(ROLE_IDS[role] == original_action_id) for role in Role),
        ),
        dtype=np.float64,
    )
    if vector.shape != (len(FEATURE_NAMES),) or not np.isfinite(vector).all():
        raise ValueError("N06 root features are missing or nonfinite")
    return vector


def route_scores(scores: Mapping[str, float]) -> str:
    if set(scores) != set(TARGET_ARMS) or not all(
        math.isfinite(value) for value in scores.values()
    ):
        raise ValueError("N06 requires finite B, C and D predictions")
    best = max(TARGET_ARMS, key=scores.__getitem__)
    return best if scores[best] > THRESHOLD else "A"


@dataclass(frozen=True, slots=True)
class RoleRouterModel:
    feature_mean: tuple[float, ...]
    feature_scale: tuple[float, ...]
    coefficients: tuple[tuple[float, ...], ...]
    intercepts: tuple[float, ...]

    def predict(self, values: Sequence[float] | NDArray[np.float64]) -> dict[str, float]:
        vector = np.asarray(values, dtype=np.float64)
        if vector.shape != (len(FEATURE_NAMES),) or not np.isfinite(vector).all():
            raise ValueError("invalid N06 public feature vector")
        standardized = (vector - self.feature_mean) / self.feature_scale
        fitted = np.asarray(self.intercepts) + np.asarray(self.coefficients) @ standardized
        if not np.isfinite(fitted).all():
            raise ValueError("nonfinite N06 predictions")
        return dict(zip(TARGET_ARMS, map(float, fitted), strict=True))

    def route(self, values: Sequence[float] | NDArray[np.float64]) -> str:
        return route_scores(self.predict(values))

    def parameters(self) -> dict[str, Any]:
        return {
            "feature_mean": list(self.feature_mean),
            "feature_scale": list(self.feature_scale),
            "coefficients": dict(zip(TARGET_ARMS, map(list, self.coefficients), strict=True)),
            "intercepts": dict(zip(TARGET_ARMS, self.intercepts, strict=True)),
        }


def table_weights(tables: Sequence[str]) -> NDArray[np.float64]:
    counts = Counter(tables)
    if set(counts) != set(TABLES):
        raise ValueError("all four training tables need at least one rooted scene per fit")
    return np.asarray(
        [len(tables) / (len(TABLES) * counts[table]) for table in tables], dtype=np.float64
    )


def fit_ridge(
    values: Sequence[Sequence[float]], labels: Sequence[Sequence[float]], tables: Sequence[str]
) -> RoleRouterModel:
    x, y = np.asarray(values, dtype=np.float64), np.asarray(labels, dtype=np.float64)
    if (
        x.shape != (len(tables), len(FEATURE_NAMES))
        or y.shape != (len(tables), len(TARGET_ARMS))
        or not np.isfinite(x).all()
        or not np.isfinite(y).all()
    ):
        raise ValueError("N06 needs 25 finite features and three finite rank labels per row")
    weights = table_weights(tables)
    center = np.average(x, axis=0, weights=weights)
    residual = x - center
    scale = np.sqrt(np.average(residual**2, axis=0, weights=weights))
    # Keep mathematically constant columns exact even if a weighted sum rounded the center.
    constant = np.all(x == x[0], axis=0)
    center[constant] = x[0, constant]
    scale[constant | (scale == 0)] = 1.0
    design = (x - center) / scale
    intercept = np.average(y, axis=0, weights=weights)
    weighted = design * weights[:, None]
    penalty = RIDGE_PENALTY * np.eye(len(FEATURE_NAMES), dtype=np.float64)
    beta = np.linalg.solve(design.T @ weighted + penalty, weighted.T @ (y - intercept))
    if not all(np.isfinite(array).all() for array in (center, scale, beta, intercept)):
        raise ValueError("nonfinite N06 fit")
    return RoleRouterModel(
        tuple(map(float, center)),
        tuple(map(float, scale)),
        tuple(tuple(map(float, coefficients)) for coefficients in beta.T),
        tuple(map(float, intercept)),
    )


def model_document(model: RoleRouterModel, provenance: Mapping[str, Any]) -> dict[str, Any]:
    result = {
        "schema": 1,
        "protocol": PROTOCOL,
        "dtype": "float64",
        "feature_names": list(FEATURE_NAMES),
        "target_arms": list(TARGET_ARMS),
        "ridge_penalty": RIDGE_PENALTY,
        "threshold": THRESHOLD,
        "provenance": dict(provenance),
        **model.parameters(),
    }
    return {**result, "binding_sha256": digest(result)}


def load_model(path: Path, expected_sha256: str) -> RoleRouterModel:
    value = read(checked(path, expected_sha256))
    binding = value.pop("binding_sha256", None)
    if (
        binding != digest(value)
        or (value.get("schema"), value.get("protocol"), value.get("dtype"))
        != (1, PROTOCOL, "float64")
        or (value.get("threshold"), value.get("ridge_penalty")) != (THRESHOLD, RIDGE_PENALTY)
        or value.get("feature_names") != list(FEATURE_NAMES)
        or value.get("target_arms") != list(TARGET_ARMS)
        or not isinstance(value.get("provenance"), dict)
    ):
        raise ValueError("N06 model identity, numeric contract or feature allowlist differs")
    coefficients, intercepts = value["coefficients"], value["intercepts"]
    if (
        not isinstance(coefficients, dict)
        or not isinstance(intercepts, dict)
        or set(coefficients) != set(TARGET_ARMS)
        or set(intercepts) != set(TARGET_ARMS)
    ):
        raise ValueError("N06 model target heads differ")
    vectors = [
        value["feature_mean"],
        value["feature_scale"],
        *(coefficients[arm] for arm in TARGET_ARMS),
    ]
    if (
        not all(
            isinstance(vector, list) and len(vector) == len(FEATURE_NAMES) for vector in vectors
        )
        or not all(
            type(item) in (float, int) and math.isfinite(item)
            for item in (*intercepts.values(), *(v for vector in vectors for v in vector))
        )
        or any(scale <= 0 for scale in vectors[1])
    ):
        raise ValueError("N06 model requires finite parameters and positive scales")
    means, scales, *heads = (tuple(map(float, vector)) for vector in vectors)
    return RoleRouterModel(
        means, scales, tuple(heads), tuple(float(intercepts[a]) for a in TARGET_ARMS)
    )


def common_root_of_scene(
    scene: Mapping[str, Any], spec: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Rebuild the shared prefix to the first eligible root without reading outcomes."""
    from scripts import n05_role_economy_games as runner

    names = ("A", *TARGET_ARMS)
    traces = [scene[arm]["actions"] for arm in names]
    ledgers = [
        {row["semantic_index"]: row for row in scene[arm]["role_selections"]} for arm in names
    ]
    if any(
        len(ledger) != len(scene[arm]["role_selections"])
        for arm, ledger in zip(names, ledgers, strict=True)
    ):
        raise ValueError("duplicate N05 role ledger index")
    state = runner.n03.new_game(seed=spec["seed"])
    codec = runner.n03.ActionCodec()
    focal = spec["seat"]
    visited = set()
    for index, baseline in enumerate(traces[0]):
        if any(index >= len(trace) for trace in traces):
            raise ValueError("N05 arm ended before the mutual root")
        decision = state.pending_decision
        if (
            decision is not None
            and decision.actor == focal
            and decision.kind is DecisionKind.CHOOSE_ROLE
        ):
            if any(index not in ledger for ledger in ledgers):
                raise ValueError("N05 arm omitted a shared focal role root")
            visited.add(index)
            mask = codec.legal_action_mask(state, decision)
            legal_ids = [i for i, legal in enumerate(mask) if legal]
            observation = runner.n03.observe(state, focal)
            original = ledgers[0][index]["original_action_id"]
            scores = ledgers[0][index]["original_legal_logits"]
            if [row[0] for row in scores] != legal_ids or original not in legal_ids:
                raise ValueError("N05 original role scores differ from the replayed legal mask")
            logits = [0.0] * len(mask)
            for action_id, score in scores:
                logits[action_id] = score
            prefix = digest(traces[0][:index])
            for arm, ledger, trace in zip(names, ledgers, traces, strict=True):
                rebuilt = runner.role_entry(
                    arm, index, prefix, observation, decision, mask, logits, original
                )
                actual = codec.encode(runner.n03.action_from_dict(trace[index]))
                if rebuilt != ledger[index] or actual != rebuilt["actual_action_id"]:
                    raise ValueError("N05 arms disagree on the replayed public role root")
            shared = ledgers[0][index]
            if shared["captain_eligible"] or shared["craftsman_eligible"]:
                return {
                    "table": spec["table"],
                    "seed_index": spec["index"],
                    "seed": spec["seed"],
                    "seat": focal,
                    "fold": spec["index"] % FOLDS,
                    "original_action_id": original,
                    "prefix_semantic_actions": index,
                    "prefix_sha256": prefix,
                    "public_root_sha256": shared["public_hash"],
                    "features": feature_vector(observation, original, shared["evidence"]).tolist(),
                }
        if any(trace[index] != baseline for trace in traces[1:]):
            raise ValueError("N05 semantic traces diverge before the first eligible root")
        runner.n03.apply_action(state, runner.n03.action_from_dict(baseline))
    if not state.game_over or any(
        len(trace) != len(traces[0]) or set(ledger) != visited
        for ledger, trace in zip(ledgers, traces, strict=True)
    ):
        raise ValueError("N05 no-root trajectories do not share a complete role ledger")
    return None


def _scene_key(row: Mapping[str, Any]) -> tuple[str, int, int]:
    return row["table"], row["seed_index"], row["seat"]


def verified_n05_rows(
    summary_sha: str, exit_sha: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Authenticate all N05 blocks, then pair public roots with their own four outcomes."""
    from scripts import n05_role_economy_games as runner
    from scripts import n05_role_economy_summary as summaries

    summary, _ = runner.dual_read(runner.paths(summaries.SUMMARY_PATH), summary_sha)
    exit_row, _ = runner.dual_read(runner.paths(N05_EXIT_PATH), exit_sha)
    base = runner.load_base()
    binding = base.binding()
    blocks = [(table, index) for table in TABLES for index in range(N05_SEED_COUNT)]
    if (
        runner.ARMS != ("A", *TARGET_ARMS)
        or set(runner.TABLES) != set(TABLES)
        or len(runner.SEEDS) != N05_SEED_COUNT
        or len(set(runner.SEEDS)) != N05_SEED_COUNT
        or summary.get("schema") != 1
        or summary.get("plan") != runner.plan()
        or any(
            summary.get(key) != binding[key]
            for key in (
                "protocol",
                "source_commit",
                "selected_base",
                "base_selection_sha256",
                "execution_manifest_sha256",
            )
        )
        or summary["selected_base"] != "s0M"
        or base.learned is not None
        or exit_row.get("status") != "PASS"
        or exit_row.get("source_commit") != summary["source_commit"]
        or exit_row.get("survivors")
        or exit_row.get("unknown")
        or exit_row.get("successful_production_chunks") != 100
        or (
            summary.get("games"),
            summary.get("paired_scenes"),
            summary.get("seed_blocks"),
            summary.get("table_seed_blocks"),
        )
        != (3072, 768, N05_SEED_COUNT, len(blocks))
    ):
        raise ValueError("N06 requires complete D/F N05 replay and native exit under frozen s0M")
    by_block = {(row["table"], row["seed_index"]): row for row in summary["inventory"]}
    if len(summary["inventory"]) != len(blocks) or set(by_block) != set(blocks):
        raise ValueError("N05 replayed block inventory differs from the registered universe")
    for side, root in enumerate(runner.ROOTS):
        if set((root / "dev").rglob("*.json")) != {
            runner.block_paths(*key)[side] for key in blocks
        }:
            raise ValueError(f"N05 raw block inventory differs: {root}")
    qualification = runner.qualification_digest(base)
    inputs = runner.n03.input_inventory()
    prepared = {}
    for table, index in blocks:
        report = by_block[table, index]
        paths = runner.block_paths(table, index)
        relative = paths[0].relative_to(runner.ROOTS[0]).as_posix()
        if (report["file"], report["seed"]) != (relative, runner.SEEDS[index]):
            raise ValueError("N05 replay inventory points to a different seed or file")
        raw, fingerprint = runner.dual_read(paths, report["sha256"])
        if (
            any(raw[key] != value for key, value in binding.items())
            or (raw["table"], raw["seed_index"], raw["seed"]) != (table, index, runner.SEEDS[index])
            or raw["qualification_sha256"] != qualification
            or raw["input_sha256"] != inputs
            or len(raw["scenes"]) != 4
        ):
            raise ValueError("N05 raw block differs from the verified study and seed")
        for seat, scene in enumerate(raw["scenes"]):
            spec = runner.schedule(table, index, seat)
            if scene["seat"] != seat:
                raise ValueError("N05 scene seat differs from the replayed inventory")
            for arm in runner.ARMS:
                runner.verify_game(scene[arm], spec, arm, base, replay=False)
            match = common_root_of_scene(scene, spec)
            if match is not None:
                prepared[table, index, seat] = {
                    **match,
                    "block": relative,
                    "block_sha256": fingerprint,
                }

    rows = []
    # Finish all first-root extraction before looking at any terminal label fields.
    for table, index in blocks:
        raw, _ = runner.dual_read(
            runner.block_paths(table, index), by_block[table, index]["sha256"]
        )
        for seat, scene in enumerate(raw["scenes"]):
            observed = summaries.verified_scene(scene, table, index, seat)
            root = prepared.get((table, index, seat))
            if root is None:
                if any(value is not None for value in observed.first_divergences.values()):
                    raise ValueError("N05 no-root scene unexpectedly diverged")
                continue
            ranks = {arm: observed.games[arm].rank for arm in runner.ARMS}
            rows.append(
                {
                    **root,
                    "ranks": ranks,
                    "rank_A_minus_arm": {arm: ranks["A"] - ranks[arm] for arm in TARGET_ARMS},
                }
            )
    if len(rows) != len(prepared) or not rows:
        raise ValueError("N05 approved root and outcome inventory differs")
    return rows, {
        "n05_summary_sha256": summary_sha,
        "n05_exit_sha256": exit_sha,
        "n05_source_commit": summary["source_commit"],
        "n05_base_selection_sha256": binding["base_selection_sha256"],
        "s0m_checkpoint_sha256": binding["s0m_checkpoint_sha256"],
    }


def _fit_rows(rows: Sequence[Mapping[str, Any]]) -> RoleRouterModel:
    return fit_ridge(
        [row["features"] for row in rows],
        [[row["rank_A_minus_arm"][arm] for arm in TARGET_ARMS] for row in rows],
        [row["table"] for row in rows],
    )


def _prediction(row: Mapping[str, Any], model: RoleRouterModel) -> dict[str, Any]:
    scores = model.predict(row["features"])
    route = route_scores(scores)
    return {
        **{key: row[key] for key in ("table", "seed_index", "seat", "fold", "rank_A_minus_arm")},
        "scores": scores,
        "route": route,
        "realized_rank_gain": 0 if route == "A" else row["rank_A_minus_arm"][route],
    }


def grouped_oof(rows: Sequence[dict[str, Any]], seed_count: int) -> dict[str, Any]:
    keys = [_scene_key(row) for row in rows]
    if (
        not keys
        or len(set(keys)) != len(keys)
        or any(
            type(index) is not int or not 0 <= index < seed_count or row["fold"] != index % FOLDS
            for (_, index, _), row in zip(keys, rows, strict=True)
        )
    ):
        raise ValueError("invalid or duplicated N05 seed/fold provenance")
    folds, predictions = [], {}
    for fold in range(FOLDS):
        train = [row for row in rows if row["fold"] != fold]
        test = [row for row in rows if row["fold"] == fold]
        fitted = _fit_rows(train)
        folds.append(
            {
                "fold": fold,
                "validation_seed_indices": [
                    index for index in range(seed_count) if index % FOLDS == fold
                ],
                "training_rows": len(train),
                "validation_rows": len(test),
                "training_root_counts_by_table": dict(Counter(row["table"] for row in train)),
                "training_weight_per_table": len(train) / len(TABLES),
                "training_rows_sha256": digest(train),
                "parameters": fitted.parameters(),
            }
        )
        predictions.update((_scene_key(row), _prediction(row, fitted)) for row in test)
    if set(predictions) != set(keys):
        raise ValueError("N06 out-of-fold predictions omitted training roots")
    return {"folds": folds, "predictions": [predictions[key] for key in keys]}


def _coverage(predictions: Sequence[Mapping[str, Any]], scenes: int) -> dict[str, Any]:
    counts = Counter(row["route"] for row in predictions)
    no_root = scenes - len(predictions)
    rooted = {arm: counts[arm] for arm in ("A", *TARGET_ARMS)}
    return {
        "scenes": scenes,
        "rooted": len(predictions),
        "no_root_always_A": no_root,
        "rooted_routes": rooted,
        "all_scene_routes": {**rooted, "A": rooted["A"] + no_root},
        "descriptive_mean_realized_rank_gain_all_scenes": (
            sum(row["realized_rank_gain"] for row in predictions) / scenes
        ),
    }


def fit_artifacts(
    rows: Sequence[dict[str, Any]], provenance: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    oof = grouped_oof(rows, N05_SEED_COUNT)
    fitted = _fit_rows(rows)
    full_scores = [_prediction(row, fitted) for row in rows]
    all_scenes = N05_SEED_COUNT * len(TABLES) * 4
    coverage = {
        "all": _coverage(oof["predictions"], all_scenes),
        "by_table": {
            table: _coverage(
                [row for row in oof["predictions"] if row["table"] == table], N05_SEED_COUNT * 4
            )
            for table in TABLES
        },
    }
    identity = {**provenance, "training_rows": len(rows), "training_rows_sha256": digest(rows)}
    model = model_document(fitted, identity)
    oof_doc = {
        "schema": 1,
        "protocol": PROTOCOL,
        "provenance": identity,
        "feature_names": list(FEATURE_NAMES),
        "fold_assignment": "original N05 seed_index % 6, all tables and seats together",
        "weights": "number of training roots / (4 * number of training roots at this table)",
        "training_rows": list(rows),
        **oof,
        "coverage": coverage,
        "full_fit_scores": full_scores,
    }
    receipt = {
        "schema": 1,
        "protocol": PROTOCOL,
        "status": "PASS",
        "provenance": identity,
        "coverage": coverage,
        "full_fit_coverage": _coverage(full_scores, all_scenes),
        "final_root_counts_by_table": dict(Counter(row["table"] for row in rows)),
        "final_weight_per_table": len(rows) / len(TABLES),
        "artifacts": {MODEL_BASENAME: digest(model), OOF_BASENAME: digest(oof_doc)},
    }
    return model, oof_doc, receipt


def verify_source_commit(commit: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("literal full local N06 source commit required")
    for name in (
        "scripts/n06_role_router_model.py",
        "tests/training/test_n06_role_router_model.py",
    ):
        data = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=ROOT, timeout=30)
        if data != (ROOT / name).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError(f"N06 working source differs from the registered local commit: {name}")


def publish_fit(
    primary: Path, backup: Path, values: tuple[dict[str, Any], dict[str, Any], dict[str, Any]]
) -> dict[str, Any]:
    p, b = primary.resolve(), backup.resolve()
    if (
        not primary.is_absolute()
        or not backup.is_absolute()
        or (p.drive.upper(), b.drive.upper()) != ("D:", "F:")
    ):
        raise ValueError("an independent D primary and F backup are required for the N06 fit")
    model, oof, receipt = values
    for name, value in ((MODEL_BASENAME, model), (OOF_BASENAME, oof)):
        publish(b / name, value)
        if copy_verified(b / name, p / name) != receipt["artifacts"][name]:
            raise ValueError(f"N06 fit artifact bytes differ: {name}")
    model_sha = receipt["artifacts"][MODEL_BASENAME]
    load_model(p / MODEL_BASENAME, model_sha)
    load_model(b / MODEL_BASENAME, model_sha)
    publish(b / FIT_RECEIPT_BASENAME, receipt)
    receipt_sha = copy_verified(b / FIT_RECEIPT_BASENAME, p / FIT_RECEIPT_BASENAME)
    return {**receipt, "receipt_sha256": receipt_sha}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("fit",))
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--n05-summary-sha256", required=True)
    parser.add_argument("--n05-exit-sha256", required=True)
    parser.add_argument("--output-primary", required=True, type=Path)
    parser.add_argument("--output-backup", required=True, type=Path)
    args = parser.parse_args()
    verify_source_commit(args.source_commit)
    rows, provenance = verified_n05_rows(
        args.n05_summary_sha256.lower(), args.n05_exit_sha256.lower()
    )
    result = publish_fit(
        args.output_primary,
        args.output_backup,
        fit_artifacts(
            rows,
            {**provenance, "source_commit": args.source_commit, "numpy_version": np.__version__},
        ),
    )
    print(encoded(result).decode("utf-8"), end="", flush=True)


if __name__ == "__main__":
    main()
