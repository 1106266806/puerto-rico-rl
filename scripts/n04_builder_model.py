"""Fit and read the fixed N04 public-root Ridge policy."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import math
import os
import re
import subprocess
import sys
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

PROTOCOL = "pr-final-20261202-builder-gate-n4"
MODEL_BASENAME = "n04-builder-ridge-model.json"
OOF_BASENAME = "n04-builder-oof.json"
FIT_RECEIPT_BASENAME = "n04-builder-fit-receipt.json"
THRESHOLD = 0.10
RIDGE_PENALTY = 32.0
FOLDS = 6
TABLES = ("T_S", "T_X", "T_E", "T_E6")
N03_SEED_COUNT = 48
_GOODS = ("indigo", "sugar", "tobacco", "coffee")
_CATEGORIES = ("production", "small_violet", "large_violet", "pass")
_ROOT_COUNTS = (
    "round",
    "own_doubloons",
    "used_city_spaces",
    "occupied_quarries",
    "builder_privilege",
    "vp_supply",
    "colonist_supply",
    "legal_option_count",
)
FEATURE_NAMES = (
    *_ROOT_COUNTS,
    "original_effective_price",
    "alternative_effective_price",
    "alternative_minus_original_printed_vp",
    "original_face_up_matching_plantations",
    "alternative_own_matching_plantations",
    "alternative_face_up_matching_plantations",
    *(f"original_production_good_{good}" for good in _GOODS),
    *(f"alternative_category_{category}" for category in _CATEGORIES),
)


def digest(value: Any) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def _count(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("public counts must be nonnegative integers")
    return value


def feature_vector(features: Mapping[str, Any]) -> NDArray[np.float64]:
    """Project only the pre-action allowlist; the two candidates come from the N03 rule."""
    original, alternative = features["original"], features["chosen"]
    good, category = original["production_good"], alternative["category"]
    if (
        original["category"] != "production"
        or good not in _GOODS
        or category not in _CATEGORIES
        or type(features["builder_privilege"]) is not bool
    ):
        raise ValueError("expected a qualifying Builder root with a registered alternative")
    values = [
        int(features[key]) if key == "builder_privilege" else _count(features[key])
        for key in _ROOT_COUNTS
    ]
    values.extend(
        (
            _count(original["effective_price"]),
            _count(alternative["effective_price"]),
            _count(alternative["printed_vp"]) - _count(original["printed_vp"]),
            _count(original["face_up_matching_plantations"]),
            _count(alternative["own_matching_plantations"]),
            _count(alternative["face_up_matching_plantations"]),
            *(int(good == candidate) for candidate in _GOODS),
            *(int(category == candidate) for candidate in _CATEGORIES),
        )
    )
    return np.asarray(values, dtype=np.float64)


def should_choose_alternative(score: float) -> bool:
    if not math.isfinite(score):
        raise ValueError("nonfinite Builder prediction")
    return score > THRESHOLD


@dataclass(frozen=True, slots=True)
class RidgeBuilderModel:
    feature_mean: tuple[float, ...]
    feature_scale: tuple[float, ...]
    coefficients: tuple[float, ...]
    intercept: float

    def score_vector(self, values: Sequence[float] | NDArray[np.float64]) -> float:
        vector = np.asarray(values, dtype=np.float64)
        if vector.shape != (len(FEATURE_NAMES),) or not np.isfinite(vector).all():
            raise ValueError("invalid public feature vector")
        standardized = (vector - self.feature_mean) / self.feature_scale
        score = float(self.intercept + np.dot(standardized, self.coefficients))
        if not math.isfinite(score):
            raise ValueError("nonfinite Builder prediction")
        return score

    def predict(self, features: Mapping[str, Any]) -> float:
        return self.score_vector(feature_vector(features))

    def choose_alternative(self, features: Mapping[str, Any]) -> bool:
        return should_choose_alternative(self.predict(features))

    def parameters(self) -> dict[str, Any]:
        return {
            "feature_mean": list(self.feature_mean),
            "feature_scale": list(self.feature_scale),
            "coefficients": list(self.coefficients),
            "intercept": self.intercept,
        }


def fit_ridge(values: Sequence[Sequence[float]], labels: Sequence[float]) -> RidgeBuilderModel:
    """Compute an unweighted, single-penalty FP64 fit from this training set only."""
    x = np.asarray(values, dtype=np.float64)
    y = np.asarray(labels, dtype=np.float64)
    if (
        x.ndim != 2
        or not len(x)
        or x.shape[1] != len(FEATURE_NAMES)
        or y.shape != (len(x),)
        or not np.isfinite(x).all()
        or not np.isfinite(y).all()
    ):
        raise ValueError("a nonempty finite 22-column design and one label per row are required")
    means = x.mean(axis=0)
    scale = x.std(axis=0, ddof=0)
    scale[scale == 0.0] = 1.0
    design = (x - means) / scale
    intercept = float(y.mean())
    penalty = RIDGE_PENALTY * np.eye(len(FEATURE_NAMES), dtype=np.float64)
    coefficients = np.linalg.solve(design.T @ design + penalty, design.T @ (y - intercept))
    if not all(np.isfinite(values).all() for values in (means, scale, coefficients, intercept)):
        raise ValueError("nonfinite fitted Builder model")
    return RidgeBuilderModel(
        tuple(map(float, means)),
        tuple(map(float, scale)),
        tuple(map(float, coefficients)),
        intercept,
    )


def model_document(model: RidgeBuilderModel, provenance: Mapping[str, Any]) -> dict[str, Any]:
    value = {
        "schema": 1,
        "protocol": PROTOCOL,
        "dtype": "float64",
        "feature_names": list(FEATURE_NAMES),
        "ridge_penalty": RIDGE_PENALTY,
        "threshold": THRESHOLD,
        "provenance": dict(provenance),
        **model.parameters(),
    }
    return {**value, "binding_sha256": digest(value)}


def load_model(path: Path, expected_sha256: str) -> RidgeBuilderModel:
    """Read exactly the selected human-readable fit, with no refit or fallback."""
    value = read(checked(path, expected_sha256))
    binding = value.pop("binding_sha256", None)
    if (
        binding != digest(value)
        or (value.get("schema"), value.get("protocol"), value.get("dtype"))
        != (1, PROTOCOL, "float64")
        or value.get("feature_names") != list(FEATURE_NAMES)
        or value.get("ridge_penalty") != RIDGE_PENALTY
        or value.get("threshold") != THRESHOLD
        or not isinstance(value.get("provenance"), dict)
    ):
        raise ValueError("N04 model identity, numeric contract or feature allowlist differs")
    vectors = [value[key] for key in ("feature_mean", "feature_scale", "coefficients")]
    intercept = value["intercept"]
    if (
        not all(
            isinstance(vector, list) and len(vector) == len(FEATURE_NAMES) for vector in vectors
        )
        or not all(
            type(item) in (float, int) and math.isfinite(item)
            for item in (intercept, *(item for vector in vectors for item in vector))
        )
        or any(item <= 0 for item in vectors[1])
    ):
        raise ValueError("N04 model requires finite parameters and positive scales")
    means, scales, coefficients = (tuple(map(float, vector)) for vector in vectors)
    return RidgeBuilderModel(means, scales, coefficients, float(intercept))


def _key(row: Mapping[str, Any]) -> tuple[str, int, int]:
    return row["table"], row["seed_index"], row["seat"]


def build_training_row(label: Mapping[str, Any]) -> dict[str, Any]:
    """Bind a verified root, its two recorded terminal ranks, and its exact design row."""
    if label["triggered"] is not True or label["pre_action_public"] is None:
        raise ValueError("only triggered N03 roots can be training rows")
    public = label["pre_action_public"]
    ranks = {arm: label["terminal_labels"][arm]["rank"] for arm in ("A", "B")}
    if any(type(rank) is not int or not 1 <= rank <= 4 for rank in ranks.values()):
        raise ValueError("N03 rank label is outside a four-player terminal ranking")
    source = label["source"]
    return {
        "table": label["table"],
        "seed_index": label["seed_index"],
        "seed": label["seed"],
        "seat": label["seat"],
        "fold": label["seed_index"] % FOLDS,
        "block": source["block"],
        "block_sha256": source["sha256"],
        "public_root_sha256": public["sha256"],
        "prefix_sha256": label["prefix"]["sha256"],
        "prefix_semantic_actions": label["prefix"]["semantic_action_count"],
        "original_action_id": label["actions"]["original_action_id"],
        "alternative_action_id": label["actions"]["alternative_action_id"],
        "features": feature_vector(public["features"]).tolist(),
        "rank_A": ranks["A"],
        "rank_B": ranks["B"],
        "rank_A_minus_B": ranks["A"] - ranks["B"],
    }


def _fit_rows(rows: Sequence[Mapping[str, Any]]) -> RidgeBuilderModel:
    return fit_ridge([row["features"] for row in rows], [row["rank_A_minus_B"] for row in rows])


def _prediction(row: Mapping[str, Any], model: RidgeBuilderModel) -> dict[str, Any]:
    score = model.score_vector(row["features"])
    return {
        **{key: row[key] for key in ("table", "seed_index", "seat", "fold", "rank_A_minus_B")},
        "score": score,
        "choose_alternative": should_choose_alternative(score),
    }


def grouped_oof(rows: Sequence[dict[str, Any]], seed_count: int) -> dict[str, Any]:
    """Hold out every table and seat of each original seed in the same fold."""
    keys = [_key(row) for row in rows]
    if (
        not keys
        or len(set(keys)) != len(keys)
        or any(
            type(index) is not int or not 0 <= index < seed_count or row["fold"] != index % FOLDS
            for (_, index, _), row in zip(keys, rows, strict=True)
        )
    ):
        raise ValueError("invalid or duplicated N03 seed/fold provenance")
    folds, predictions = [], {}
    for fold in range(FOLDS):
        validation_indices = [index for index in range(seed_count) if index % FOLDS == fold]
        training_indices = [index for index in range(seed_count) if index % FOLDS != fold]
        training = [row for row in rows if row["seed_index"] in training_indices]
        validation = [row for row in rows if row["seed_index"] in validation_indices]
        model = _fit_rows(training)
        folds.append(
            {
                "fold": fold,
                "training_seed_indices": training_indices,
                "validation_seed_indices": validation_indices,
                "training_rows": len(training),
                "validation_rows": len(validation),
                "training_rows_sha256": digest(training),
                "parameters": model.parameters(),
            }
        )
        predictions.update((_key(row), _prediction(row, model)) for row in validation)
    if set(keys) != set(predictions):
        raise ValueError("six-fold coverage differs from the training root inventory")
    return {"folds": folds, "predictions": [predictions[key] for key in keys]}


def _coverage(predictions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    ranks = [row["rank_A_minus_B"] for row in predictions]
    scores = [row["score"] for row in predictions]
    changes = [row["rank_A_minus_B"] for row in predictions if row["choose_alternative"]]
    return {
        "total": len(scores),
        "min": min(scores, default=None),
        "max": max(scores, default=None),
        "hold_count": len(scores) - len(changes),
        "switch_count": len(changes),
        "switch_fraction": len(changes) / len(scores) if scores else None,
        "mean_always_switch_rank_gain": sum(ranks) / len(ranks) if ranks else None,
        "mean_policy_rank_gain": sum(changes) / len(scores) if scores else None,
    }


def verified_n03_rows(summary_sha: str, labels_sha: str) -> list[dict[str, Any]]:
    """Verify complete dual copies and prove that labels did not cross matched scenes."""
    from scripts import n03_builder_once as runner
    from scripts import n03_builder_summary as summaries

    primary, backup = runner.ROOTS
    summary_file = runner.dev.paired_file(
        primary / summaries.SUMMARY_PATH, backup / summaries.SUMMARY_PATH, summary_sha
    )
    labels_file = runner.dev.paired_file(
        primary / summaries.LABELS_PATH, backup / summaries.LABELS_PATH, labels_sha
    )
    summary, bundle = read(summary_file), read(labels_file)
    planned = runner.plan()
    if (
        runner.ARMS != ("A", "B")
        or set(runner.TABLES) != set(TABLES)
        or len(set(runner.SEEDS)) != N03_SEED_COUNT
        or summary["protocol"] != runner.PROTOCOL
        or bundle["protocol"] != runner.PROTOCOL
        or summary["schema"] != 1
        or bundle["schema"] != 1
        or summary["plan"] != planned
    ):
        raise ValueError("N03 reports differ from the locked protocol")
    records = bundle["labels"]
    count = len(records)
    blocks = [(table, index) for table in TABLES for index in range(N03_SEED_COUNT)]
    if (
        summary["paired_labels"] != {"file": summaries.LABELS_PATH.as_posix(), "sha256": labels_sha}
        or count != len(blocks) * 4
        or (count, count * 2) != (summary["pairs"], summary["games"])
        or (bundle["label_count"], summary["seed_blocks"], summary["table_seed_blocks"])
        != (count, N03_SEED_COUNT, len(blocks))
    ):
        raise ValueError("N03 sample inventory is incomplete or has a different paired-label hash")
    by_label_key = {_key(row): row for row in records}
    by_block_key = {(row["table"], row["seed_index"]): row for row in summary["inventory"]}
    if (
        len(by_label_key) != count
        or len(summary["inventory"]) != len(blocks)
        or set(by_block_key) != set(blocks)
        or set(by_label_key) != {(*block, seat) for block in blocks for seat in range(4)}
    ):
        raise ValueError("N03 block or paired outcome key missing or duplicated")
    for side, root in enumerate(runner.ROOTS):
        if set((root / "dev").rglob("*.json")) != {
            runner.block_paths(*key)[side] for key in blocks
        }:
            raise ValueError(f"N03 raw block inventory differs: {root}")

    selected = []
    for table, index in blocks:
        block_record = by_block_key[table, index]
        block_primary, block_backup = runner.block_paths(table, index)
        relative = block_primary.relative_to(primary).as_posix()
        if block_record["file"] != relative:
            raise ValueError("N03 report names a different source block")
        fingerprint = block_record["sha256"]
        block = read(runner.dev.paired_file(block_primary, block_backup, fingerprint))
        runner.verify_block(block, table, index, replay=False)
        for seat, pair in enumerate(block["pairs"]):
            expected, _, _ = summaries.scene_label(pair, table, index, seat, relative, fingerprint)
            actual = by_label_key[table, index, seat]
            if actual != expected:
                raise ValueError(
                    f"N03 public root or A/B outcomes mismatch: {table}/{index}/{seat}"
                )
            if actual["triggered"]:
                selected.append(build_training_row(actual))
    if len(selected) != summary["triggered"]["triggered_pairs"] or not selected:
        raise ValueError("N03 trigger coverage differs from the replayed summary")
    return selected


def fit_artifacts(
    rows: Sequence[dict[str, Any]], provenance: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    oof = grouped_oof(rows, N03_SEED_COUNT)
    model = _fit_rows(rows)
    final_scores = [_prediction(row, model) for row in rows]
    oof_scores = oof["predictions"]
    all_pairs = len(TABLES) * N03_SEED_COUNT * 4
    coverage = {
        "all_n03_pairs": all_pairs,
        "trigger_rows": len(rows),
        "trigger_fraction": len(rows) / all_pairs,
        "oof": _coverage(oof_scores),
        "by_table": {
            table: {
                "all_n03_pairs": N03_SEED_COUNT * 4,
                **_coverage([row for row in oof_scores if row["table"] == table]),
            }
            for table in TABLES
        },
    }
    final_score_summary = _coverage(final_scores)
    identity = {**provenance, "training_rows": len(rows), "training_rows_sha256": digest(rows)}
    model_value = model_document(model, identity)
    oof_value = {
        "schema": 1,
        "protocol": PROTOCOL,
        "provenance": identity,
        "feature_names": list(FEATURE_NAMES),
        "fold_assignment": "original N03 seed_index % 6, all tables and seats together",
        "training_rows": list(rows),
        **oof,
        "coverage": coverage,
        "full_fit_policy_scores": final_scores,
    }
    receipt = {
        "schema": 1,
        "protocol": PROTOCOL,
        "status": "PASS",
        "provenance": identity,
        "coverage": coverage,
        "full_fit_scores": final_score_summary,
        "artifacts": {MODEL_BASENAME: digest(model_value), OOF_BASENAME: digest(oof_value)},
    }
    return model_value, oof_value, receipt


def verify_source_commit(commit: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("literal full local source commit required")
    files = ("scripts/n04_builder_model.py", "tests/training/test_n04_builder_model.py")
    for name in files:
        data = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=ROOT, timeout=30)
        if data != (ROOT / name).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError(f"working source differs from the registered commit: {name}")


def publish_fit(
    primary: Path,
    backup: Path,
    values: tuple[dict[str, Any], dict[str, Any], dict[str, Any]],
) -> dict[str, Any]:
    p, b = primary.resolve(), backup.resolve()
    if not primary.is_absolute() or not backup.is_absolute() or p.drive != "D:" or b.drive != "F:":
        raise ValueError("an independent D primary and F backup are required for the N04 fit")
    model, oof, receipt = values
    for name, value in ((MODEL_BASENAME, model), (OOF_BASENAME, oof)):
        target = b / name
        publish(target, value)
        if copy_verified(target, p / name) != receipt["artifacts"][name]:
            raise ValueError(f"N04 fit artifact bytes differ: {name}")
    model_digest = receipt["artifacts"][MODEL_BASENAME]
    load_model(p / MODEL_BASENAME, model_digest)
    load_model(b / MODEL_BASENAME, model_digest)
    receipt_path = b / FIT_RECEIPT_BASENAME
    publish(receipt_path, receipt)
    receipt_sha = copy_verified(receipt_path, p / FIT_RECEIPT_BASENAME)
    return {**receipt, "receipt_sha256": receipt_sha}


def main() -> None:
    from final_night01_dev import verify_disk_space

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("fit",))
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--n03-summary-sha256", required=True)
    parser.add_argument("--n03-labels-sha256", required=True)
    parser.add_argument("--output-primary", required=True, type=Path)
    parser.add_argument("--output-backup", required=True, type=Path)
    args = parser.parse_args()
    verify_disk_space()
    verify_source_commit(args.source_commit)
    summary_sha, labels_sha = args.n03_summary_sha256.lower(), args.n03_labels_sha256.lower()
    rows = verified_n03_rows(summary_sha, labels_sha)
    values = fit_artifacts(
        rows,
        {
            "source_commit": args.source_commit,
            "n03_summary_sha256": summary_sha,
            "n03_labels_sha256": labels_sha,
            "numpy_version": np.__version__,
        },
    )
    verify_disk_space()
    result = publish_fit(args.output_primary, args.output_backup, values)
    print(encoded(result).decode("utf-8"), end="", flush=True)


if __name__ == "__main__":
    main()
