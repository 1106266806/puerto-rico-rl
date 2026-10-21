"""F44 scope, independent numerics, complete task identities and real terminal Jobs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scripts.f44_audit import independent_summary
from scripts.f44_context import ENGINEERING, MODELS, SCOPE, TABLES, require_stage
from scripts.f44_evaluation import validate_task_set
from scripts.f44_native import exit_population, native, run_command, snapshot, state
from scripts.f44_protocol import env, replication_budget
from scripts.f44_seeds import parse_manifest
from scripts.f44_statistics import paired_summary, shared_draws
from scripts.training_runtime_safety import ProcessIdentity


@pytest.mark.parametrize(
    "stage",
    [
        "PILOT",
        "CALIBRATION",
        "FORMAL",
        "FORMAL_TRAINING",
        "DEV",
        "CONFIRM",
        "DIAGNOSTIC",
        "TRAIN",
        "SWAP_POLICY",
    ],
)
def test_scope_refuses_outside(stage: str) -> None:
    with pytest.raises(ValueError):
        require_stage(SCOPE, stage)


@pytest.mark.parametrize(
    "stage",
    [
        "preflight",
        "source_gate",
        "replicate",
        "g5",
        "analyze",
        "audit",
        "deliver",
        "postcheck",
        "status",
        "INSTRUMENT",
    ],
)
def test_scope_exact(stage: str) -> None:
    require_stage(SCOPE, stage)
    with pytest.raises(ValueError):
        require_stage("wrong", stage)


@pytest.mark.parametrize("bad", [0, -1, True, float("nan"), float("inf"), "1"])
def test_budget_rejects_bad_evidence(bad: Any) -> None:
    with pytest.raises(ValueError):
        replication_budget(1792260000, 1792250000, 6000, bad)


def test_budget_frozen_scale_and_cutoffs() -> None:
    b = replication_budget(1792260000, 1792250000, 6500, 100)
    assert b["fits"] and b["evaluation_seconds"] == 5400 and b["g5_seconds"] == 9000
    assert not replication_budget(1792272700, 1792260000, 6500, 100)["fits"]
    assert replication_budget(1792260000, 1792250000, 8000, 200)["evaluation_seconds"] == 8000


@pytest.mark.parametrize("sign", [-1, 0, 1])
def test_statistics_match_independent(sign: int) -> None:
    x = np.full((3, 2, 64, 4), sign * 0.125)
    d = shared_draws()
    from scripts.f42_audit import compare

    count = [0]
    error = [0.0]
    compare(independent_summary(x, d), paired_summary(x, d), count, error)
    assert error[0] <= 1e-12 and count[0] > 1000
    np.testing.assert_allclose(paired_summary(x, d)["table_results"]["point"], sign * 0.125)


def test_full_random_statistics_and_shared_baseline() -> None:
    rng = np.random.default_rng(123)
    rank = rng.integers(1, 5, (4, 2, 64, 4)).astype(float)
    x = rank[0:1] - rank[1:]
    d = shared_draws()
    from scripts.f42_audit import compare

    compare(independent_summary(x, d), paired_summary(x, d), [0], [0.0])
    np.testing.assert_array_equal(d, shared_draws())
    assert paired_summary(x, d)["table_results"]["point"][3][0] == pytest.approx(x[:, 0].mean())


def test_seed_cluster_outlier_and_seats() -> None:
    x = np.full((3, 2, 64, 4), -0.001)
    x[:, :, 0, :] = 1
    v = paired_summary(x, shared_draws())["table_results"]
    assert np.asarray(v["point"]).min() > 0
    assert np.asarray(v["leave_one_seed_out"])[:, :, 0].max() < 0
    assert np.asarray(v["loo_sign_flips"]).min() == 1


@pytest.mark.parametrize("mode", ["missing", "duplicate", "model", "table", "seed", "seat"])
def test_inventory_refuses_bad_identity(mode: str) -> None:
    tasks = [
        {
            "model_id": m,
            "table_id": t,
            "seed_index": s,
            "seed": 900000 + s,
            "focal_seats": [0, 1, 2, 3],
        }
        for s in range(64)
        for t in TABLES
        for m in MODELS
    ]
    validate_task_set(tasks)
    if mode == "missing":
        tasks.pop()
    elif mode == "duplicate":
        tasks[-1] = tasks[0]
    elif mode == "model":
        tasks[0]["model_id"] = "new"
    elif mode == "table":
        tasks[0]["table_id"] = "X02"
    elif mode == "seed":
        tasks[0]["seed"] = 88
    else:
        tasks[0]["focal_seats"] = [0, 1, 2]
    with pytest.raises(ValueError):
        validate_task_set(tasks)


@pytest.mark.parametrize(
    "value",
    [
        {"unknown_seed_format": 1},
        {"namespaces": {"x": {"base": 1, "count": -1, "stride": 1}}},
        {"instrument_seed": True},
    ],
)
def test_unknown_seed_manifest_refused(value: Any) -> None:
    with pytest.raises(ValueError):
        parse_manifest(value)


def test_seed_legacy_formats_and_reservations() -> None:
    a, b = parse_manifest(
        {
            "namespaces": {"x": {"base": 100, "stride": 2, "count": 3}},
            "instrument_reservation": [200, 1, 4],
            "reused_seeds": [300],
        }
    )
    assert (100, 2, 3) in a and (200, 1, 4) in a and 300 in b
    a, b = parse_manifest(
        {
            "seed_namespaces": {"train": {"start": 100, "count": 4}},
            "training_seed": {"base": 100, "stride": 1000003, "namespace": "train"},
        }
    )
    assert (100, 1000003, 4) in a


def test_native_reused_pid_never_is_matching() -> None:
    rows, _ = snapshot()
    own = native.identity(os.getpid())
    assert own is not None
    assert state(own, rows) == "MATCHING_ALIVE"
    reused = ProcessIdentity(own.pid, own.created_ticks + 1)
    assert state(reused, rows) == "PID_REUSED_NATIVE_SNAPSHOT"
    assert exit_population({reused})["status"] == "PASS"


def test_real_stray_worker_refuses_exit_proof() -> None:
    process = subprocess.Popen(
        [sys.executable, "-c", "import time;time.sleep(30)"],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    identity = native.identity(process.pid)
    assert identity is not None
    try:
        with pytest.raises(RuntimeError, match="still alive"):
            exit_population({identity})
    finally:
        native.terminate(identity, time.time() + 5)
        process.wait(timeout=5)
    assert exit_population({identity})["status"] == "PASS"


def test_real_two_phase_content_and_writer_descendant_exit() -> None:
    label = "f44_terminal_fixture_" + uuid.uuid4().hex[:8]
    output = ENGINEERING / (label + ".json")
    code = "import subprocess,sys,json,os; from pathlib import Path; child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(2)']); Path(sys.argv[1]).write_text(json.dumps({'status':'CONTENT_VERIFIED_PENDING_EXIT','writer':os.getpid(),'child':child.pid}));"  # noqa: E501
    receipt = run_command([sys.executable, "-c", code, str(output)], label, time.time() + 20, env())
    saved = json.loads(output.read_text())
    assert saved["status"] == "CONTENT_VERIFIED_PENDING_EXIT"
    assert receipt["exit_kind"] == "NATIVE_NORMAL_EXIT" and receipt["returncode"] == 0
    identities = set()
    for p in (ENGINEERING / "native").glob("*.json"):
        row = json.loads(p.read_text())
        if row["pid"] in {saved["writer"], saved["child"]}:
            identities.add(ProcessIdentity(row["pid"], row["created_ticks"]))
    assert any(i.pid == saved["writer"] for i in identities)
    assert exit_population(identities)["status"] == "PASS"


def test_native_worker_deadline_exits_real_process() -> None:
    code = "import time;from scripts.f44_evaluation import OperationDeadline;\nwith OperationDeadline(time.time()+.3):time.sleep(30)"  # noqa: E501
    p = subprocess.Popen(
        [sys.executable, "-c", code], env=env(), creationflags=subprocess.CREATE_NO_WINDOW
    )
    p.wait(timeout=10)
    assert p.returncode == 124


def test_command_timeout_records_failure_and_reaps() -> None:
    label = "f44_timeout_" + uuid.uuid4().hex[:8]
    with pytest.raises(TimeoutError):
        run_command(
            [sys.executable, "-c", "import time;time.sleep(30)"], label, time.time() + 0.5, env()
        )
    receipt = json.loads((ENGINEERING / "commands" / label / "exit.json").read_text())
    assert receipt["exit_kind"] == "ERROR_OR_UNKNOWN"


@pytest.mark.parametrize(
    "model,effort",
    [("gpt-6-luna", "medium"), ("gpt-6.1-sol", "xhigh"), ("gpt-6.1-sol", "high"), (None, None)],
)
def test_actual_agent_configuration_refusal(model: Any, effort: Any) -> None:
    from scripts.f44_protocol import require_agent

    with pytest.raises(ValueError):
        require_agent(model, effort)


def test_actual_agent_configuration_acceptance() -> None:
    from scripts.f44_protocol import require_agent

    require_agent("gpt-6-astra", "high")


def test_scoped_exit_proof_and_global_controller_lock(monkeypatch: Any, tmp_path: Path) -> None:
    import scripts.f44_native as module

    monkeypatch.setattr(module, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(module, "ENGINEERING", tmp_path / "engineering")
    lock = tmp_path / "controller.lock"
    lock.write_text("active outer driver")
    try:
        assert module.exit_population(set())["status"] == "PASS"
        with pytest.raises(RuntimeError, match="lock remains"):
            module.clear()
    finally:
        lock.unlink()


def test_execution_context_exposes_bound_inputs_and_source() -> None:
    from scripts.f44_context import ExecutionContext

    context = ExecutionContext()
    context.validate()
    assert len(context.input_roots) == 5 and len(context.source_hash) == 64


def test_completed_rollout_survives_replay_failure(monkeypatch: Any, tmp_path: Path) -> None:
    import scripts.f44_evaluation as module

    policy = module.CountedPolicy(object())

    def fake_game(**kwargs: Any) -> dict[str, Any]:
        policy.calls += 3
        return {"trace": {}, "terminal_digest": "test-only"}

    def fail_replay(*args: Any) -> None:
        raise ValueError("injected replay failure")

    monkeypatch.setattr(module, "play_recorded_game", fake_game)
    monkeypatch.setattr(module, "verify_replay", fail_replay)
    spec = {"table_id": "X01", "seed_index": 0, "seed": 1, "task_id": "test-only"}
    with pytest.raises(ValueError, match="injected replay failure"):
        module.execute(spec, {"E": policy}, time.time() + 10, tmp_path)
    saved = json.loads((tmp_path / "rollout_f0.json").read_text())
    assert saved["model_inference_calls"] == 3 and "replay" not in saved
    assert (tmp_path / "seat_0_started.json").exists()


@pytest.mark.parametrize("stage,expected", [("G1", 101), ("G5", 201)])
def test_explicit_replay_seed_ignores_cleared_outer_context(
    monkeypatch: Any, tmp_path: Path, stage: str, expected: int
) -> None:
    import hashlib

    from tests.training.validation_seeds import replay_seed

    for key in (
        "VALIDATION_SEED_PROTOCOL",
        "VALIDATION_SEED_STAGE",
        "VALIDATION_REPLAY_NAMESPACE",
        "F50_CONTEXT",
    ):
        monkeypatch.delenv(key, raising=False)
    p = tmp_path / "binding.json"
    p.write_text(
        json.dumps({"namespaces": {"G1_REPLAY": {"base": 101}, "G5_REPLAY": {"base": 201}}})
    )
    monkeypatch.delenv("F44_CONTEXT", raising=False)
    monkeypatch.delenv("F42_CONTEXT", raising=False)
    monkeypatch.setenv("VALIDATION_SEED_MANIFEST", str(p))
    monkeypatch.setenv(
        "VALIDATION_SEED_MANIFEST_SHA256", hashlib.sha256(p.read_bytes()).hexdigest().upper()
    )
    monkeypatch.setenv("F42_VALIDATION_STAGE", stage)
    assert replay_seed() == expected
    p.write_text("{}")
    with pytest.raises(ValueError, match="manifest changed"):
        replay_seed()


def test_explicit_replay_seed_missing_sha_is_not_silent_fallback(
    monkeypatch: Any, tmp_path: Path
) -> None:
    from tests.training.validation_seeds import replay_seed

    for key in (
        "VALIDATION_SEED_PROTOCOL",
        "VALIDATION_SEED_STAGE",
        "VALIDATION_REPLAY_NAMESPACE",
        "F50_CONTEXT",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("VALIDATION_SEED_MANIFEST", str(tmp_path / "missing.json"))
    monkeypatch.delenv("VALIDATION_SEED_MANIFEST_SHA256", raising=False)
    with pytest.raises(KeyError):
        replay_seed()


@pytest.mark.parametrize("offset", [-1, 901, float("nan")])
def test_legacy_observer_rejects_invalid_fixture_deadline(offset: float) -> None:
    from scripts.f41_restart_watch import observer_deadline

    with pytest.raises(ValueError):
        observer_deadline(
            {
                "run_kind": "INSTRUMENT",
                "deadline_at": time.time() + offset,
                "engineering_deadline_at": time.time() + 30,
            }
        )


def test_legacy_observer_preserves_historical_production_deadline() -> None:
    from scripts.f41_restart_watch import observer_deadline, r

    assert observer_deadline({"deadline_at": time.time() + 900}) == r.DEADLINE_AT
