"""F25 paired seed statistics, model loading and real four-seat replay."""

from __future__ import annotations

import multiprocessing
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts import evaluate_stage_f25 as evaluation
from scripts import train_stage_f25 as runner
from scripts.stage_f20 import balanced_assignments
from scripts.stage_f21 import ProtocolViolation
from scripts.stage_f25 import crossed_ci
from scripts.train_stage_f20 import _digest
from tests.training.test_stage_f25_training import _instrument_root, _lease

from puerto_rico.rl.crossplay import load_model_policies


def test_fixed_tables_models_and_paired_direction() -> None:
    assert len(evaluation.TABLE_ORDER) == 28
    assert len(evaluation.RETENTION_TABLES) == 22
    assert len(evaluation.POOL_TABLES) == 6
    assert evaluation.EXPECTED_SHARDS == {"CALIBRATION": 504, "EVALUATION": 4704}
    assert evaluation.config_path_for_model("s0L").name == "ppo_stage_f25_L.json"
    ranks = np.full((7, 28, 24, 4), 3)
    first = np.zeros_like(ranks)
    for m in (2, 4, 6):
        ranks[m] = 1
        first[m] = 1
    rank, win = evaluation.paired_gains(ranks, first)
    assert np.all(rank["L_minus_R"] == 2)
    assert np.all(win["L_minus_R"] == 1)
    assert np.all(rank["R_minus_PARENT"] == 0)
    rng = np.random.default_rng(25025)
    reps = rng.integers(0, 3, size=(10000, 3))
    seeds = rng.integers(0, 24, size=(10000, 24))
    assert crossed_ci(rank["L_minus_R"], [0, 1], reps, seeds) == (2, (2, 2))
    for group in ([], [0, 0], [-1], [28]):
        with pytest.raises(ValueError):
            crossed_ci(rank["L_minus_R"], group, reps, seeds)


def _summary() -> dict[str, Any]:
    row = {"rank": (0.2, (0.1, 0.3)), "first_place": (0.1, (0.0, 0.2))}
    tables = {name: dict(row) for name in evaluation.TABLE_ORDER}
    return {
        "retention_rank": (0.2, (0.1, 0.3)),
        "pool_rank": (0.2, (0.1, 0.3)),
        "replicate_retention": [0.1, 0.2, 0.3],
        "macro_rank": (0.2, (0.1, 0.3)),
        "tables": tables,
        "controls": {name: tables[name] for name in evaluation.CONTROL_TABLES},
    }


def test_labels_and_nonempty_exact_groups() -> None:
    lr, lp = _summary(), _summary()
    assert evaluation.evidence_label("INVALID", {}, {}) == "NOT_ASSESSED"
    assert evaluation.evidence_label("COMPLETE", lr, lp) == "LOW_LR_RETENTION_FOLLOWUP_CANDIDATE"
    lp["pool_rank"] = (0.099, (0.01, 0.2))
    assert evaluation.evidence_label("COMPLETE", lr, lp) == "RETENTION_SIGNAL_WITH_TRADEOFFS"
    lr["retention_rank"] = (0.1, (0, 0.2))
    assert evaluation.evidence_label("COMPLETE", lr, lp) == "NO_SUPPORTED_RETENTION_REPAIR"
    lp["tables"] = {}
    with pytest.raises(ValueError):
        evaluation.evidence_label("COMPLETE", lr, lp)


def _replay_group(
    root_text: str, checkpoint_text: str, specs: list[dict[str, Any]], output: Any
) -> None:
    from scripts.train_stage_f11 import _load_frozen_policies

    from puerto_rico.rl.ppo import configure_torch_threads

    configure_torch_threads(1)
    source = runner.f21_train.inputs()[1]
    frozen, _, _, _ = _load_frozen_policies(runner.ROOT, source)
    endpoints = runner.read_json(runner.f21_train.RUN_ROOT / "endpoint_models.json")
    entries = [
        {
            "id": f"P{i}",
            "checkpoint": endpoints[f"r{i}A"]["path"],
            "config": str(evaluation.config_path_for_model("PARENT")),
        }
        for i in range(3)
    ]
    entries += [
        {
            "id": "PARENT",
            "checkpoint": str(runner.PARENT),
            "config": str(evaluation.config_path_for_model("PARENT")),
        },
        {
            "id": "s0L",
            "checkpoint": checkpoint_text,
            "config": str(evaluation.config_path_for_model("s0L")),
        },
    ]
    models = load_model_policies(entries)
    results = []
    for spec in specs:
        policies = {
            **frozen,
            **{f"P{i}": models[f"P{i}"] for i in range(3)},
            "E": models[spec["model_id"]],
        }
        results.append(evaluation.execute_shard(spec, policies, time.time() + 300))
    if output is None:
        runner.atomic_json(Path(root_text) / "reference.json", {"rows": results})
    else:
        output.put(results)


def test_real_low_lr_checkpoint_64_game_cross_process_replay(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path / "replay", target=2048)
    runtime = runner.build_runtime(root, "s0L", "INSTRUMENT")
    runner.execute_one_update(runtime, _lease("s0L", 0))
    checkpoint = runtime["store"].committed_checkpoint()
    assert checkpoint is not None
    seed = runner.read_json(
        runner.ROOT
        / "runs/strategy_diagnostics/stage_f22_candidate_confirmation/seed_manifest.json"
    )["namespaces"]["CALIBRATION"]["base"]
    specs = []
    for table in ("M3_D0_3", "D03", "H02", "H03"):
        for model in ("PARENT", "s0L"):
            path = runner.PARENT if model == "PARENT" else checkpoint
            specs.append(
                dict(
                    task_id=f"instrument/{table}/{model}",
                    execution_protocol=runner.PROTOCOL,
                    split="INSTRUMENT",
                    table_id=table,
                    model_id=model,
                    checkpoint_sha256=runner.file_sha256(path),
                    seed_index=0,
                    seed=int(seed),
                    source_hash=runner.verify_source(root),
                    input_hash=runner.file_sha256(root / "input_manifest.json"),
                    seed_hash=runner.file_sha256(root / "seed_manifest.json"),
                    effective_config_hash=runner.file_sha256(
                        evaluation.config_path_for_model(model)
                    ),
                    opponent_identity_hash=runner.file_sha256(root / "input_manifest.json"),
                )
            )
    _replay_group(str(root), str(checkpoint), specs, None)
    context = multiprocessing.get_context("spawn")
    output = context.Queue()
    child = context.Process(target=_replay_group, args=(str(root), str(checkpoint), specs, output))
    try:
        child.start()
        result = output.get(timeout=300)
        child.join(timeout=10)
        assert child.exitcode == 0
    finally:
        if child.is_alive():
            child.terminate()
        child.join(timeout=5)
        output.close()
        output.join_thread()
    reference = runner.read_json(root / "reference.json")["rows"]
    assert _digest(reference) == _digest(result)
    for spec, rows in zip(specs, reference, strict=True):
        evaluation.validate_shard(rows, spec)
        damaged = [dict(row) for row in rows]
        damaged[0]["labels"] = list(
            balanced_assignments(evaluation.TABLE_TEMPLATES[spec["table_id"]], 0)[1]
        )
        damaged[0]["effective_config_hash"] = "wrong"
        with pytest.raises(ProtocolViolation):
            evaluation.validate_shard(damaged, spec)
