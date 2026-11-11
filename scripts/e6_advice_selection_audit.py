"""Independent, read-only acceptance of the complete three-arm E6 experiment.

No policy, fit, linear solve, or new game is executed. Existing complete semantic
logs are compared, without replaying them through the engine in this audit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import time
from collections import Counter
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

# Set these before importing NumPy or a module that might import Torch/BLAS.
for _variable in (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[_variable] = "1"

import numpy as np  # noqa: E402 -- numeric thread limits precede the NumPy import.

TABLES = ("T_E", "T_M", "T_X", "T_S")
ARMS = ("P", "E", "G")
COMPARISONS = ("G_minus_P", "G_minus_E")
BLOCKS, PARENTS, SEATS, REPEATS = 12, 3, 4, 2
COLLECTION, TRIPLES, BOOTSTRAP = 384, 576, 10000
TAILS, ATOL = (0.0125, 0.9875), 1e-12
SCIENCE_CUTOFF = datetime.fromisoformat("2026-11-12T07:30:00+08:00").timestamp()
KINDS = {"choose_role", "choose_building_or_pass", "choose_good_or_pass", "colonist_allocation"}
SCALE = np.array([3, 1, 12], dtype=np.int64)


def check_time() -> None:
    if time.time() >= SCIENCE_CUTOFF:
        raise TimeoutError("Independent statistics are forbidden at or after the scientific cutoff")


def metadata_digest(value: Any) -> str:
    """Reproduce the registered typed metadata digest, without importing a learner."""
    digest = hashlib.sha256()

    def atom(tag: str, raw: bytes) -> None:
        digest.update(tag.encode() + b":" + str(len(raw)).encode() + b":" + raw)

    def visit(item: Any) -> None:
        if type(item) is dict:
            atom("dict", str(len(item)).encode())
            for key in sorted(item, key=lambda x: (type(x).__name__, repr(x))):
                visit(key)
                visit(item[key])
        elif type(item) in (list, tuple):
            atom(type(item).__name__, str(len(item)).encode())
            for child in item:
                visit(child)
        elif type(item) is str:
            atom("str", item.encode())
        elif item is None or type(item) in (int, bool):
            atom(type(item).__name__, repr(item).encode())
        elif type(item) is float and math.isfinite(item):
            atom("float", item.hex().encode())
        else:
            raise ValueError("Unsupported or nonfinite training metadata")

    visit(value)
    return digest.hexdigest()


def independent_outcome(game: Mapping[str, Any], seat: int) -> np.ndarray:
    """Recalculate relative margin, competition rank, and tied first-place share."""
    result = game["result"]
    scores = result["scores"]
    groups = result["ranking_groups"]
    if (
        set(scores) != set(range(SEATS))
        or any(type(x) is not int for x in scores)
        or any(type(x) is not int for x in scores.values())
    ):
        raise ValueError("Natural terminal scores must contain four integer seat scores")
    if (
        not isinstance(groups, list)
        or not groups
        or any(not isinstance(group, list) or not group for group in groups)
        or any(type(seat) is not int for group in groups for seat in group)
        or sorted(x for group in groups for x in group) != list(range(SEATS))
    ):
        raise ValueError("Terminal ranking groups must partition all four seats")
    rank = 1
    for group in groups:
        if seat in group:
            break
        rank += len(group)
    win_twelfths = 12 // len(groups[0]) if seat in groups[0] else 0
    if type(result["rank"]) is not int or result["rank"] != rank:
        raise ValueError("Saved terminal competition rank differs from the ranking groups")
    if result["win"] != win_twelfths / 12:
        raise ValueError("Saved tied winner share differs from the ranking groups")
    relative_thirds = sum(scores[seat] - scores[other] for other in range(SEATS) if other != seat)
    result_values: np.ndarray = np.array([relative_thirds, -rank, win_twelfths], dtype=np.int64)
    return result_values


def require_same_trajectory(left: Mapping[str, Any], right: Mapping[str, Any]) -> None:
    for key in ("result", "probes", "final_rng", "final_opponents"):
        if left[key] != right[key]:
            raise ValueError(f"Selected complete trajectories differ at {key}")


def verify_alternative(base: Mapping[str, Any], alternative: Mapping[str, Any], mode: str) -> None:
    """Independently verify prefix clocks, first opportunity, and real action choice."""
    before, after = base["result"], alternative["result"]
    if before["spec"] != after["spec"]:
        raise ValueError("Three-arm payload scenes differ")
    advice_trace = alternative["teacher_trace"]
    if type(alternative["queries"]) is not int or alternative["queries"] != len(advice_trace):
        raise ValueError("Teacher query count differs from the complete query trace")
    event = alternative["opportunity"]
    disagreements = [row["action_index"] for row in advice_trace if row["disagreed"]]
    if event is None:
        if disagreements or alternative["trigger"] is not None:
            raise ValueError("A no-opportunity arm contains an intervention")
        require_same_trajectory(base, alternative)
        return
    index = event["action_index"]
    if (
        type(index) is not int
        or index < 0
        or index >= len(before["actions"])
        or index >= len(after["actions"])
        or disagreements != [index]
        or not advice_trace
        or advice_trace[-1]["action_index"] != index
        or alternative["queries"] != event["queries"]
        or event["kind"] not in KINDS
        or not 1 <= event["round"] <= 6
        or type(event["accepted"]) is not bool
        or event["p_action"] == event["e_action"]
    ):
        raise ValueError(
            "The recorded intervention is not the first eligible complete disagreement"
        )
    if mode == "E":
        if event["accepted"] is not True or event["score"] is not None:
            raise ValueError("Always-advice arm did not adopt its first opportunity")
    elif mode == "G":
        prediction = event["score"]
        if (
            type(prediction) not in (int, float)
            or not math.isfinite(prediction)
            or event["accepted"] != (prediction >= 0.50)
        ):
            raise ValueError("Gate acceptance differs from its fixed half-point threshold")
    else:
        raise ValueError("Unknown independent audit condition")
    if before["actions"][:index] != after["actions"][:index]:
        raise ValueError("Real action histories differ before the intervention")
    if before["actions"][index] != event["p_action"]:
        raise ValueError("Saved original proposal differs from the real baseline action")
    prefix = [row for row in alternative["probes"] if row["action_index"] <= index]
    expected_probe = {
        key: event[key]
        for key in (
            "action_index",
            "round",
            "kind",
            "before_hash",
            "rng_before",
            "p_action",
            "rng_after",
        )
    }
    if not prefix or base["probes"][: len(prefix)] != prefix or prefix[-1] != expected_probe:
        raise ValueError("Pre-intervention state or original focal RNG clock differs")
    chosen = event["e_action"] if event["accepted"] else event["p_action"]
    if after["actions"][index] != chosen:
        raise ValueError("Actually played semantic action differs from the selected proposal")
    if event["accepted"]:
        if alternative["trigger"] != event:
            raise ValueError("Accepted opportunity lacks its exact one-time trigger")
    else:
        if alternative["trigger"] is not None:
            raise ValueError("A rejected proposal produced a trigger")
        require_same_trajectory(base, alternative)


def independent_trace_checks(games: Mapping[str, Mapping[str, Any]]) -> None:
    base, always, gated = (games[name] for name in ARMS)
    if (
        base["queries"] != 0
        or base["teacher_trace"]
        or base["trigger"] is not None
        or base["opportunity"] is not None
    ):
        raise ValueError("Original baseline unexpectedly queried or adopted advice")
    for game in games.values():
        result = game["result"]
        if (
            game["root"] is not None
            or result["replay_verified"] is not True
            or not isinstance(result["actions"], list)
            or not result["actions"]
            or any(not isinstance(action, dict) for action in result["actions"])
            or not isinstance(result["state_hash"], str)
            or len(result["state_hash"]) != 64
        ):
            raise ValueError("Missing complete semantic log or saved terminal replay identity")
    verify_alternative(base, always, "E")
    verify_alternative(base, gated, "G")
    left, right = always["opportunity"], gated["opportunity"]
    if (left is None) != (right is None):
        raise ValueError("Always-advice and gated arms saw different opportunities")
    if left is not None:
        if {k: v for k, v in left.items() if k not in {"accepted", "score"}} != {
            k: v for k, v in right.items() if k not in {"accepted", "score"}
        }:
            raise ValueError("Always-advice and gated arms did not share the same first proposal")
        require_same_trajectory(always if right["accepted"] else base, gated)


def independent_statistics(
    values: np.ndarray, seed: int, check: Callable[[], None]
) -> dict[str, Any]:
    """Calculate both effects directly from complete integer terminal outcomes."""
    if values.shape != (4, BLOCKS, PARENTS, SEATS, 3, 3) or values.dtype.kind != "i":
        raise ValueError("Independent statistics require all 576 three-arm integer outcomes")
    check()
    differences: np.ndarray = np.empty((4, BLOCKS, PARENTS, SEATS, 2, 3), dtype=np.int64)
    for condition, reference in enumerate((0, 1)):
        differences[..., condition, :] = values[..., 2, :] - values[..., reference, :]
    per_table = differences.sum(axis=(1, 2, 3)) / (BLOCKS * PARENTS * SEATS * SCALE)
    per_parent = differences.sum(axis=(0, 1, 3)) / (4 * BLOCKS * SEATS * SCALE)
    per_table_parent = differences.sum(axis=(1, 3)) / (BLOCKS * SEATS * SCALE)
    overall = differences.sum(axis=(0, 1, 2, 3)) / (TRIPLES * SCALE)
    np.testing.assert_allclose(overall, per_table.sum(axis=0) / 4, atol=ATOL, rtol=0)
    block_effects = differences[..., 0].sum(axis=(2, 3)) / (PARENTS * SEATS * 3)
    generator = np.random.default_rng(seed)
    boot_tables: np.ndarray = np.empty((4, BOOTSTRAP, 2), dtype=np.float64)
    for table in range(4):
        check()
        block_ids = generator.integers(low=0, high=BLOCKS, size=(BOOTSTRAP, BLOCKS))
        for contrast in range(2):
            boot_tables[table, :, contrast] = (
                block_effects[table, :, contrast][block_ids].sum(axis=1) / BLOCKS
            )
    boot_overall = boot_tables.sum(axis=0) / 4
    intervals = np.quantile(boot_overall, TAILS, axis=0, method="linear").T
    table_intervals = np.quantile(boot_tables, TAILS, axis=1, method="linear").transpose(1, 2, 0)
    criteria = {
        "effect": bool(overall[0, 0] >= 0.50),
        "gp_ci_positive": bool(intervals[0, 0] > 0),
        "ge_ci_positive": bool(intervals[1, 0] > 0),
        "overall_rank": bool(overall[0, 1] >= -0.05),
        "tables_rank": bool(np.min(per_table[:, 0, 1]) >= -0.10),
        "parents_rank": bool(np.min(per_parent[:, 0, 1]) >= -0.10),
        "parents_margin": bool(np.min(per_parent[:, 0, 0]) >= -0.50),
        "positive_parents": bool(np.count_nonzero(per_parent[:, 0, 0] > 0) >= 2),
        "table_parent_margin": bool(np.min(per_table_parent[:, :, 0, 0]) >= -1.00),
    }
    if all(criteria.values()):
        scientific = "ADVICE_SELECTION_ADMITTED"
    elif intervals[0, 1] < 0:
        scientific = "ADVICE_SELECTION_DEGRADATION"
    else:
        scientific = "ADVICE_SELECTION_NOT_ADMITTED"
    contrasts = {}
    for c, name in enumerate(COMPARISONS):
        contrasts[name] = dict(
            combined=overall[c].tolist(),
            margin_ci97_5=intervals[c].tolist(),
            tables={name: per_table[t, c].tolist() for t, name in enumerate(TABLES)},
            table_margin_ci97_5={
                name: table_intervals[t, c].tolist() for t, name in enumerate(TABLES)
            },
            parents=per_parent[:, c].tolist(),
            table_parents={
                name: per_table_parent[t, :, c].tolist() for t, name in enumerate(TABLES)
            },
        )
    absolute = values.sum(axis=(1, 2, 3)) / (BLOCKS * PARENTS * SEATS * SCALE)
    absolute[..., 1] = -absolute[..., 1]
    check()
    return dict(
        status=scientific,
        triples=TRIPLES,
        games=3 * TRIPLES,
        columns=["relative_margin", "rank_improvement", "win_share_improvement"],
        comparisons=contrasts,
        gates=criteria,
        absolute_columns=["relative_margin", "rank", "win_share"],
        absolute={
            table: {arm: absolute[t, a].tolist() for a, arm in enumerate(ARMS)}
            for t, table in enumerate(TABLES)
        },
        bootstrap=BOOTSTRAP,
        bootstrap_seed=seed,
        primary_quantiles=list(TAILS),
    )


def compare_registered(actual: Any, independent: Any, path: str = "result") -> float:
    """Compare numeric values at 1e-12; boolean or status differences always fail."""
    if isinstance(independent, dict):
        if not isinstance(actual, Mapping):
            raise ValueError(f"Missing registered mapping: {path}")
        maximum = 0.0
        if path.endswith("gates") and set(actual) != set(independent):
            raise ValueError("Registered scientific gate names differ")
        for name, expected in independent.items():
            if name not in actual:
                raise ValueError(f"Missing registered field: {path}.{name}")
            maximum = max(maximum, compare_registered(actual[name], expected, path + "." + name))
        return maximum
    if type(independent) is bool:
        if type(actual) is not bool or actual != independent:
            raise ValueError(f"Strict scientific boolean differs: {path}")
        return 0.0
    if isinstance(independent, list):
        if not isinstance(actual, list) or len(actual) != len(independent):
            raise ValueError(f"Registered sequence shape differs: {path}")
        return max(
            (
                compare_registered(a, b, path + f"[{i}]")
                for i, (a, b) in enumerate(zip(actual, independent, strict=True))
            ),
            default=0.0,
        )
    if type(independent) in (int, float):
        if type(actual) not in (int, float) or not math.isfinite(actual):
            raise ValueError(f"Registered numeric value is invalid: {path}")
        error = float(abs(actual - independent))
        if error > ATOL:
            raise ValueError(f"Independent numeric value differs beyond 1e-12: {path}")
        return error
    if actual != independent:
        raise ValueError(f"Independent exact value differs: {path}")
    return 0.0


def training_boundary(
    runner: Any, manifest: str, refs: Any, check: Callable[[], None]
) -> dict[str, Any]:
    """Check the frozen endpoint came only from the registered training scenes."""
    ops, plan = runner.ops, runner.ops.schedule()
    receipt = ops.get("learning/gate.json")
    if receipt["status"] != "PASS" or receipt["manifest"] != manifest:
        raise ValueError("The unique fitted gate does not belong to the completed experiment")
    saved = ops.load(receipt["payload"], receipt["sha256"])
    expected_parents = {name: refs[name]["sha256"] for name in ("P0", "P1", "P2")}
    if any(
        saved[key] != receipt[key]
        for key in ("roots", "dataset_sha", "parents", "feature_contract")
    ):
        raise ValueError("Gate payload and training receipt disagree")
    if (
        saved["parents"] != expected_parents
        or saved["feature_contract"] != "e6-public-consequence-rbf-gate-v1"
    ):
        raise ValueError("The fitted gate lost its original parent or feature identity")
    model = saved["model"]
    if (
        model["fitted_endpoints"] != 1
        or model["threshold"] != 0.50
        or model["ridge"] != 1.0
        or tuple(model["dimensions"]) != (6147, 77, 77)
        or model["contract"] != saved["feature_contract"]
        or model["observation_contract"] != "expert-pool-p2-observation-v1"
    ):
        raise ValueError("The fitted endpoint changed its preregistered learning configuration")
    training_rows = saved["training"]
    if len({row["index"] for row in training_rows}) != len(training_rows):
        raise ValueError("A training root appears more than once")
    by_index = {row["index"]: row for row in training_rows}
    sources: list[dict[str, Any]] = []
    counts: Counter[int] = Counter()
    for index, case in enumerate(plan["collection"]):
        check()
        parent, scene = case["parent"], case["scene"]
        original = ops.get(f"collection/{index:03}.json")
        expected = dict(
            scene=scene,
            parent=parent,
            model=expected_parents[f"P{parent}"],
            mode="O",
            capture_root=True,
            gate=None,
            manifest=manifest,
        )
        if original["identity"] != expected:
            raise ValueError("Training collection identity differs from the registered scene")
        collection = ops.load(original["payload"], original["sha256"])
        if collection["result"]["spec"] != scene or collection["trigger"] is not None:
            raise ValueError("Training collection stopped being an original-parent trajectory")
        records = [ops.get(f"labels/{index:03}_{repeat}.json") for repeat in range(REPEATS)]
        for repeat, record in enumerate(records):
            if (record["index"], record["repeat"], record["collection"]) != (
                index,
                repeat,
                original["sha256"],
            ):
                raise ValueError("Training label does not belong to its registered original root")
        root = collection["root"]
        if root is None:
            if index in by_index or any(row["status"] != "NO_OPPORTUNITY" for row in records):
                raise ValueError("A no-opportunity collection entered model training")
            continue
        if index not in by_index or any(row["status"] != "PASS" for row in records):
            raise ValueError(
                "A genuine root or its fixed continuation repeats are missing from training"
            )
        row = by_index[index]
        if root["parent"] != parent or root["lane"]["spec"] != scene or row["parent"] != parent:
            raise ValueError("A fitted root belongs to a different parent or scene")
        for repeat, record in enumerate(records):
            if record["seed"] != ops.seed("continuation", index, repeat):
                raise ValueError("A training continuation changed its registered random stream")
        repeats = [record["delta_thirds"] / 3 for record in records]
        compare_registered(row["repeats"], repeats, "training.repeats")
        compare_registered(row["target"], sum(repeats) / REPEATS, "training.target")
        counts[parent] += 1
        sources.append(
            dict(index=index, collection=original["sha256"], labels=metadata_digest(records))
        )
    if set(by_index) != {row["index"] for row in sources}:
        raise ValueError("The fitted endpoint contains an unregistered training source")
    if [row["index"] for row in training_rows] != [row["index"] for row in sources]:
        raise ValueError("The fitted endpoint changed the original fixed training row order")
    if len(sources) != receipt["roots"] or model["samples"] != len(sources):
        raise ValueError("Model and training source root counts differ")
    if metadata_digest(sources) != receipt["dataset_sha"]:
        raise ValueError("Independent training source metadata digest differs")
    if len(sources) < 128 or min(counts[p] for p in range(PARENTS)) < 32:
        raise ValueError("The fitted endpoint violates the fixed root coverage requirement")
    if receipt["roots_by_parent"] != [counts[p] for p in range(PARENTS)]:
        raise ValueError("Reported parent root coverage differs from the actual training sources")
    return dict(
        status="PASS",
        roots=len(sources),
        by_parent=[counts[p] for p in range(PARENTS)],
        dataset_sha=receipt["dataset_sha"],
        gate_sha=receipt["sha256"],
        endpoint_fitted_again=False,
        label_terminal_payloads_reopened=False,
        label_boundary=(
            "Repeat targets were checked against committed label receipts; full label terminal "
            "payloads were already verified by the frozen fit stage."
        ),
    )


def audit_archive(runner: Any, check: Callable[[], None]) -> dict[str, Any]:
    """Read every complete confirmation payload, then compare independent mathematics."""
    check_time()
    check()
    ops = runner.ops
    if not ops.exists("result.json") or not ops.exists("evaluation/complete.json"):
        raise ValueError("Complete result.json and evaluation/complete.json are required")
    source = ops.get("result.json")
    complete = ops.get("evaluation/complete.json")
    plan = ops.schedule()
    if (
        tuple(runner.TABLES) != TABLES
        or (runner.BLOCKS, runner.PARENTS, runner.SEATS, runner.TRIPLES)
        != (BLOCKS, PARENTS, SEATS, TRIPLES)
        or len(plan["collection"]) != COLLECTION
        or len(plan["evaluation"]) != 4 * BLOCKS
        or plan["triples"] != TRIPLES
        or complete["triples"] != TRIPLES
        or source["triples"] != TRIPLES
        or source["games"] != 3 * TRIPLES
    ):
        raise ValueError("Incomplete or altered fixed confirmation registration")
    training_seeds = {case["scene"]["seed"] for case in plan["collection"]}
    confirmation_seeds = {scene["seed"] for block in plan["evaluation"] for scene in block}
    if training_seeds & confirmation_seeds:
        raise ValueError("Training and confirmation scenes share a game seed")
    for index, case in enumerate(plan["collection"]):
        table_id, within = divmod(index, 8 * PARENTS * SEATS)
        block, remainder = divmod(within, PARENTS * SEATS)
        parent, seat = divmod(remainder, SEATS)
        if case != dict(scene=runner.scene("train", TABLES[table_id], block, seat), parent=parent):
            raise ValueError("Training scene block, parent, or domain changed")
    manifest = ops.authority_sha("manifest")
    if source["manifest"] != manifest or source["bootstrap_seed"] != plan["bootstrap"]:
        raise ValueError("Registered result manifest or bootstrap stream differs")
    refs = runner.evidence()["parents"]
    training = training_boundary(runner, manifest, refs, check)
    if (
        source["gate_sha256"] != training["gate_sha"]
        or source["dataset_sha"] != training["dataset_sha"]
        or source["training_roots"] != training["roots"]
    ):
        raise ValueError("Confirmation does not use the single original fitted gate")
    values: np.ndarray = np.empty((4, BLOCKS, PARENTS, SEATS, 3, 3), dtype=np.int64)
    seen: set[tuple[str, int, int, int]] = set()
    query_counts: Counter[str] = Counter()
    opportunities = accepted = 0
    for table_id, table in enumerate(TABLES):
        for block in range(BLOCKS):
            check()
            block_id = table_id * BLOCKS + block
            scenes = [runner.scene("confirmation", table, block, seat) for seat in range(SEATS)]
            if plan["evaluation"][block_id] != scenes:
                raise ValueError("Registered confirmation scene order changed")
            for parent in range(PARENTS):
                for seat, scene in enumerate(scenes):
                    check()
                    key = (table, block, parent, seat)
                    if key in seen:
                        raise ValueError("Duplicate complete three-arm identity")
                    seen.add(key)
                    name = runner.eval_path(block_id, parent, seat)
                    triple = ops.get(name)
                    if (
                        triple["status"] != "PASS"
                        or triple["scene"] != scene
                        or triple["parent"] != parent
                        or triple["gate"] != training["gate_sha"]
                        or set(triple["arms"]) != set(ARMS)
                    ):
                        raise ValueError("A complete triple has a different registered identity")
                    games = {}
                    for position, arm in enumerate(ARMS):
                        check()
                        receipt = ops.get(name.removesuffix(".json") + f"_{arm}.json")
                        expected = dict(
                            scene=scene,
                            parent=parent,
                            model=refs[f"P{parent}"]["sha256"],
                            mode=arm,
                            capture_root=False,
                            gate=training["gate_sha"] if arm == "G" else None,
                            manifest=manifest,
                        )
                        if receipt != triple["arms"][arm] or receipt["identity"] != expected:
                            raise ValueError(
                                "A confirmation arm lost its frozen model or manifest identity"
                            )
                        game = ops.load(receipt["payload"], receipt["sha256"])
                        if game["result"]["spec"] != scene:
                            raise ValueError("A terminal payload belongs to a different scene")
                        values[table_id, block, parent, seat, position] = independent_outcome(
                            game, seat
                        )
                        query_counts[arm] += game["queries"]
                        games[arm] = game
                    independent_trace_checks(games)
                    event = games["G"]["opportunity"]
                    opportunities += event is not None
                    accepted += event is not None and event["accepted"]
    if len(seen) != TRIPLES:
        raise ValueError("All 576 unique confirmation triples are required")
    attempts = ops.budget_used("evaluation")
    if not 3 * TRIPLES <= attempts <= runner.CAPS["evaluation"]:
        raise ValueError("Physical confirmation starts exceed the frozen allowance")
    if source["physical_games"] != attempts:
        raise ValueError("Reported physical confirmation starts differ from the ledger")
    calculated = independent_statistics(values, plan["bootstrap"], check)
    maximum_error = compare_registered(source, calculated)
    compare_registered(source["teacher_queries"], dict(query_counts), "result.teacher_queries")
    compare_registered(source["decisions"]["opportunities"], opportunities, "result.opportunities")
    compare_registered(source["decisions"]["accepted"], accepted, "result.accepted")
    check_time()
    check()
    return dict(
        mathematical_status="PASS",
        scientific_status=calculated["status"],
        registered_scientific_status=source["status"],
        manifest=manifest,
        gate_sha256=training["gate_sha"],
        dataset_sha=training["dataset_sha"],
        triples=len(seen),
        terminal_payloads=3 * len(seen),
        physical_confirmation_games=attempts,
        maximum_numeric_error=maximum_error,
        tolerance=ATOL,
        strict_boolean_comparison=True,
        training_confirmation_isolation=training,
        complete_selected_trajectory_checks="PASS",
        semantic_actions_present=True,
        fresh_engine_replays=0,
        terminal_state_evidence=(
            "Complete semantic action logs, saved replay_verified flags, and terminal state hashes "
            "were read; this independent audit did not replay the engine or reconstruct terminal "
            "hidden state."
        ),
        new_policy_games=0,
        new_model_fits=0,
        new_optimizer_updates=0,
        opportunities=opportunities,
        accepted=accepted,
        teacher_queries=dict(query_counts),
        independent=calculated,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--max-seconds", type=float, default=300.0)
    args = parser.parse_args()
    if not 0 < args.max_seconds <= 300:
        raise ValueError("Independent audit must use a positive time limit of at most 300 seconds")
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError("Independent audit evidence must not overwrite an existing file")
    started, monotonic = time.time(), time.monotonic()

    def check() -> None:
        check_time()
        if time.monotonic() - monotonic >= args.max_seconds:
            raise TimeoutError("Independent audit exceeded its bounded native unit")

    from scripts import e6_advice_selection as runner

    if any(output.is_relative_to(root.resolve()) for root in (runner.PRIMARY, runner.BACKUP)):
        raise ValueError("Independent audit output must stay outside the scientific artifact roots")
    status, code = {}, 0
    try:
        check()
        status = audit_archive(runner, check)
        status["registered_result_sha256"] = hashlib.sha256(
            (runner.BACKUP / "result.json").read_bytes()
        ).hexdigest()
    except Exception as error:
        status = dict(mathematical_status="FAIL", error_type=type(error).__name__, error=str(error))
        code = 1
    status.update(
        started_at=started,
        finished_at=time.time(),
        wall_seconds=time.monotonic() - monotonic,
        audit_implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        numpy_version=np.__version__,
        numeric_thread_environment={
            name: os.environ[name]
            for name in (
                "OMP_NUM_THREADS",
                "MKL_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "NUMEXPR_NUM_THREADS",
            )
        },
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf8") as stream:
        json.dump(status, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"mathematical_status": status["mathematical_status"], "output": str(output)}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
