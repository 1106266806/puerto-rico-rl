"""F31 four-seat integrity, complete statistics and resumable evaluation controller."""

from __future__ import annotations

import copy
import os
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts import evaluate_stage_f31 as evaluation
from scripts import train_stage_f31 as runner
from scripts.stage_f20 import atomic_json, balanced_assignments
from scripts.stage_f21 import NeedsHandoff, ProtocolViolation
from scripts.stage_f31 import crossed_ci
from tests.training.test_stage_f31_training import close_window, instrument_root, lease


def synthetic_spec(root: Path, index: int) -> dict[str, Any]:
    return {
        "task_id": f"eval/INSTRUMENT/{index}",
        "execution_protocol": runner.PROTOCOL,
        "split": "INSTRUMENT",
        "table_id": "M2_SSS",
        "model_id": "PARENT",
        "checkpoint_sha256": runner.PARENT_SHA256,
        "checkpoint_path": str(runner.PARENT),
        "effective_config_hash": "a" * 64,
        "opponent_identity_hash": runner.file_sha256(root / "input_manifest.json"),
        "seed_index": 0,
        "seed": runner.read_json(root / "seed_manifest.json")["namespaces"]["INSTRUMENT"]["base"],
        "source_hash": runner.verify_source(root),
        "input_hash": runner.file_sha256(root / "input_manifest.json"),
        "seed_hash": runner.file_sha256(root / "seed_manifest.json"),
    }


def synthetic_rows(spec: dict[str, Any]) -> list[dict[str, Any]]:
    assert spec["split"] == "INSTRUMENT"
    rows = []
    for seat, labels in enumerate(
        balanced_assignments(evaluation.TABLE_TEMPLATES[spec["table_id"]], spec["seed_index"])
    ):
        players = [
            {
                "seat": i,
                "label": labels[i],
                "rank": i + 1,
                "score": 40 - i,
                "first_place": i == 0,
                "score_margin": -i,
                "behavior": {},
            }
            for i in range(4)
        ]
        rows.append(
            {
                **spec,
                "focal": seat,
                "permutation_index": seat,
                "labels": list(labels),
                "terminal": True,
                "terminal_rank": seat + 1,
                "first_place": seat == 0,
                "terminal_score": 40 - seat,
                "score_margin": -seat,
                "action_digest": "a" * 64,
                "terminal_digest": "b" * 64,
                "rng_state_digest": "c" * 64,
                "behavior": {},
                "public_opportunities": {},
                "role_counts": {},
                "players": players,
                "rounds": 10,
                "decisions": 100,
            }
        )
    return rows


def fault_worker(channel: Any, root_text: str, split: str) -> None:
    root = Path(root_text)
    assert split == "INSTRUMENT" and runner.validate_manifest(root)["run_kind"] == "INSTRUMENT"
    channel.send({"status": "READY", "load_seconds": 0.01})
    while True:
        request = channel.recv()
        if request == "STOP":
            channel.close()
            return
        if (root / "exit_before_commit").exists():
            os._exit(7)
        spec = request["spec"]
        receipt = evaluation.commit_shard(
            root, spec, synthetic_rows(spec), time.perf_counter(), request["deadline"], request
        )
        if (root / "pause_on_commit").exists():
            runner.request_pause(root)
        if (root / "lose_final_ack").exists() and spec["task_id"].endswith("/7"):
            channel.close()
            return
        channel.send({"status": "COMMITTED", "ack": receipt})
        if (root / "duplicate_ack").exists():
            channel.send({"status": "COMMITTED", "ack": receipt})


def fault_root(path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, list[dict[str, Any]]]:
    root = instrument_root(path)
    # All faults use explicit INSTRUMENT identity and never fake preparation gates.
    specs = [synthetic_spec(root, i) for i in range(8)]
    for i, spec in enumerate(specs):
        # Distinct paths for each task despite deliberately lightweight fake outcomes.
        spec["seed_index"] = i
        spec["seed"] += i
    atomic_json(
        root / "instrument_task_manifest.json",
        {"protocol": runner.PROTOCOL, "split": "INSTRUMENT", "tasks": specs},
    )
    monkeypatch.setattr(evaluation, "verify_tasks", lambda _root, _split: specs)
    monkeypatch.setattr(evaluation, "_eval_worker", fault_worker)
    return root, specs


def test_statistical_direction_zero_difference_and_strict_inputs() -> None:
    ranks = np.full((11, 28, 48, 4), 3)
    ranks[[2, 4, 6, 8, 10]] = 1
    gains, wins = evaluation.paired_gains(ranks, ranks == 1)
    assert gains["R_minus_U"].shape == (5, 28, 48)
    assert (gains["R_minus_U"] == 2).all()
    assert (wins["R_minus_U"] == 1).all()
    zero, _ = evaluation.paired_gains(np.full_like(ranks, 2), np.zeros_like(ranks))
    assert not zero["R_minus_U"].any()
    rng = np.random.default_rng(30030)
    reps, seeds = rng.integers(0, 5, (10000, 5)), rng.integers(0, 48, (10000, 48))
    assert crossed_ci(gains["R_minus_U"], [0, 1], reps, seeds) == (2, (2, 2))
    for group in ([], [0, 0], [28], [True]):
        with pytest.raises(ValueError):
            crossed_ci(gains["R_minus_U"], group, reps, seeds)
    assert evaluation.fixed_endpoint_ci(np.full((48, 4), 2), seeds) == (2.0, 2.0)
    for values, draws in (
        (np.zeros((23, 4)), seeds),
        (np.full((48, 4), np.nan), seeds),
        (np.ones((48, 4)), seeds.astype(float)),
        (np.ones((48, 4)), seeds + 48),
    ):
        with pytest.raises(ValueError):
            evaluation.fixed_endpoint_ci(values, draws)


def test_crossed_bootstrap_matches_independent_direct_indexing() -> None:
    rng = np.random.default_rng(30030)
    values = rng.normal(size=(5, 28, 48))
    reps = rng.integers(0, 5, (10000, 5))
    seeds = rng.integers(0, 48, (10000, 48))
    group = [0, 7, 18, 27]
    point, interval = crossed_ci(values, group, reps, seeds)
    reference = np.array(
        [values[rep][:, group][:, :, seed].mean() for rep, seed in zip(reps, seeds, strict=True)]
    )
    assert point == pytest.approx(values[:, group, :].mean(), abs=1e-12)
    assert interval == pytest.approx(np.quantile(reference, (0.025, 0.975)), abs=1e-12)


def test_label_all_required_groups_and_boundary() -> None:
    tables = {
        name: {"rank": (0.2, (0, 0.3)), "first_place": (0.1, (0, 0.2))}
        for name in evaluation.TABLE_ORDER
    }
    good = {
        "tables": tables,
        "controls": {k: tables[k] for k in evaluation.CONTROL_TABLES},
        "guards": {k: tables[k] for k in evaluation.GUARD_TABLES},
        "retention_rank": (0.2, (0.1, 0.3)),
        "pool_rank": (0.2, (0.1, 0.3)),
        "replicate_retention": [0.2, 0.1, 0.2, 0.1, 0.2],
        "macro_rank": (0.2, (0.1, 0.3)),
    }
    assert (
        evaluation.evidence_label("COMPLETE", good, good)
        == "ROLE_ONLY_ANCHOR_RETENTION_FOLLOWUP_CANDIDATE"
    )
    bad = copy.deepcopy(good)
    bad["tables"]["X01"]["rank"] = (-0.1, (-0.100001, 0))
    assert evaluation.evidence_label("COMPLETE", good, bad) == "RETENTION_SIGNAL_WITH_TRADEOFFS"
    assert evaluation.evidence_label("PAUSED", {}, {}) == "NOT_ASSESSED"
    with pytest.raises(ProtocolViolation):
        evaluation.evidence_label("COMPLETE", {**good, "controls": {}}, good)


def test_four_worker_pause_new_window_and_no_duplicate_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, specs = fault_root(tmp_path / "pause", monkeypatch)
    (root / "pause_on_commit").touch()
    result = evaluation.run_evaluation(
        root, "INSTRUMENT", 4, runner.active_window(root)["compute_finish_at"]
    )
    assert result["status"] == "INCOMPLETE" and 0 < result["complete"] < 8
    originals = {
        s["task_id"]: (evaluation.shard_dir(root, s) / "commit.json").read_bytes()
        for s in specs
        if evaluation.validated_shard(root, s)
    }
    runner.finish_pause(root, "USER_REQUEST")
    close_window(root)
    runner.ensure_window(root, time.time() + 14400, True)
    (root / "pause_on_commit").unlink()
    result = evaluation.run_evaluation(
        root, "INSTRUMENT", 4, runner.active_window(root)["compute_finish_at"]
    )
    assert result["status"] == "PASS" and result["complete"] == 8
    for spec in specs:
        if spec["task_id"] in originals:
            assert (evaluation.shard_dir(root, spec) / "commit.json").read_bytes() == originals[
                spec["task_id"]
            ]
    snapshot = (root / "instrument_status.json").read_bytes()
    repeated = evaluation.run_evaluation(
        root, "INSTRUMENT", 4, runner.active_window(root)["compute_finish_at"]
    )
    assert repeated == result and (root / "instrument_status.json").read_bytes() == snapshot


@pytest.mark.parametrize("fault", ("lose_final_ack", "duplicate_ack"))
def test_disk_commit_survives_ack_loss_and_duplicate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    root, specs = fault_root(tmp_path / fault, monkeypatch)
    (root / fault).touch()
    result = evaluation.run_evaluation(
        root, "INSTRUMENT", 1, runner.active_window(root)["compute_finish_at"]
    )
    assert result["status"] == "PASS" and result["complete"] == 8
    assert all(evaluation.validated_shard(root, s) for s in specs)
    path = evaluation.shard_dir(root, specs[0]) / "shard.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ProtocolViolation, match="hash"):
        evaluation.validated_shard(root, specs[0])


def test_unknown_worker_exit_requires_handoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _specs = fault_root(tmp_path / "exit", monkeypatch)
    (root / "exit_before_commit").touch()
    with pytest.raises(NeedsHandoff, match="unconfirmed"):
        evaluation.run_evaluation(
            root, "INSTRUMENT", 1, runner.active_window(root)["compute_finish_at"]
        )


def test_evaluation_dispatch_cutoff_starts_no_worker_and_preserves_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, specs = fault_root(tmp_path / "closed_dispatch", monkeypatch)
    monkeypatch.setattr(
        evaluation, "supervise_workers", lambda **_args: pytest.fail("worker started after cutoff")
    )
    result = evaluation.run_evaluation(root, "INSTRUMENT", 4, time.time() + 600)
    assert result["status"] == "INCOMPLETE" and result["complete"] == 0
    assert result["total"] == len(specs)
    assert not any(evaluation.validated_shard(root, spec) for spec in specs)


def test_real_low_lr_instrument_checkpoint_64_games_exact_replay(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "real_games")
    runtime = runner.build_runtime(root, "s0R", "INSTRUMENT")
    for before in (0, 2048):
        runner.execute_one_update(runtime, lease(root, "s0R", before))
    specs = evaluation.freeze_tasks(root, "INSTRUMENT")["tasks"]
    assert len(specs) == 8 and len(evaluation.TABLE_ORDER) == 28
    policies = evaluation.load_policies(root, "INSTRUMENT")
    expected = {
        s["task_id"]: evaluation.execute_shard(s, policies[s["model_id"]], time.time() + 600)
        for s in specs
    }
    result = evaluation.run_evaluation(
        root, "INSTRUMENT", 4, runner.active_window(root)["compute_finish_at"]
    )
    assert result["status"] == "PASS" and result["complete"] == 8
    for spec in specs:
        rows = runner.read_json(evaluation.shard_dir(root, spec) / "shard.json")["rows"]
        assert rows == expected[spec["task_id"]]
        damaged = copy.deepcopy(rows)
        damaged[0]["labels"] = []
        with pytest.raises(ProtocolViolation):
            evaluation.validate_shard(damaged, spec)
    runner.write_once(
        root / "instrument_replay.json",
        {
            "status": "PASS",
            "games": 64,
            "shards_executed": 16,
            "models": ["PARENT", "s0R"],
            "training_updates": 2,
            "instrument_seed": specs[0]["seed"],
        },
    )
