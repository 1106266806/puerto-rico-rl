"""F21 protocol and transaction tests; no synthetic counts enter formal runs."""

from __future__ import annotations

import dataclasses
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from scripts import train_stage_f21 as runner
from scripts.stage_f20 import atomic_json, update_extra
from scripts.stage_f21 import (
    PILOT_SAMPLES,
    PROTOCOL,
    RUN_IDS,
    TARGET_SAMPLES,
    GenerationStore,
    RecoveryIdentity,
    allocate_seeds,
    commit_update,
    freeze_budget,
    make_update_lease,
    validate_ready,
)

from puerto_rico.rl.ppo import require_torch


def _identity() -> RecoveryIdentity:
    return RecoveryIdentity(
        protocol=PROTOCOL,
        run_kind="INSTRUMENT",
        run_id="r0A",
        arm="A",
        replicate=0,
        target_samples=PILOT_SAMPLES,
        schedule_target_samples=TARGET_SAMPLES,
        training_seed=220_000_001,
        started_at=100.0,
        deadline_at=64_900.0,
        source_manifest_hash="source",
        input_manifest_hash="input",
        seed_manifest_hash="seeds",
        plan_hash="instrument",
    )


def _instrument_payload(identity: RecoveryIdentity, samples: int = 2048) -> dict[str, Any]:
    torch = require_torch()
    return {
        "model_state": {"weight": torch.tensor([1.0, 2.0])},
        "optimizer_state": {"state": {"exp_avg": torch.tensor([0.0])}},
        "global_env_steps": 1_300_000 + samples,
        "update_count": 123,
        "config": {"rollout_steps": 512},
        "stage_f21_state": {
            "recovery_identity": dataclasses.asdict(identity),
            "added_samples": samples,
            "added_updates": samples // 2048,
            "parent_update_count": 122,
            "collector_state": {"rng_state": [1], "lanes": [0, 1, 2, 3]},
            "opponents": [{}, {}, {}, {}],
            "telemetry": {"role_samples": 1},
        },
    }


def _instrument_root(tmp_path: Path) -> Path:
    root = tmp_path / "instrument"
    manifest = {
        "protocol": PROTOCOL,
        "started_at": time.time(),
        "deadline_at": time.time() + 18 * 3600,
        "target_samples": TARGET_SAMPLES,
        "workers": 4,
        "torch_threads": 1,
    }
    atomic_json(root / "manifest.json", manifest)
    atomic_json(
        root / "input_manifest.json", runner.read_json(runner.RUN_ROOT / "input_manifest.json")
    )
    atomic_json(
        root / "seed_manifest.json", runner.read_json(runner.RUN_ROOT / "seed_manifest.json")
    )
    atomic_json(root / "source_manifest.json", runner.source_identity())
    atomic_json(root / "pilot_spec.json", {"kind": "INSTRUMENT", "target": PILOT_SAMPLES})
    return root


def test_f21_fixed_counts_and_boundary() -> None:
    assert len(RUN_IDS) * TARGET_SAMPLES == 6_291_456
    assert TARGET_SAMPLES // 2048 == 512
    assert update_extra("B", 409 * 2048, TARGET_SAMPLES) == 0
    assert update_extra("B", 408 * 2048, TARGET_SAMPLES) > 0


def test_f21_budget_uses_full_evaluation_and_never_shrinks_target() -> None:
    feasible = freeze_budget(
        started_at=0, now=3000, pilot_cycle_seconds=380, dev_seconds=2200, holdout_seconds=17000
    )
    assert feasible is not None
    assert feasible.deadline == 64800
    assert feasible.train_finish < feasible.dev_finish < feasible.holdout_finish
    assert (
        freeze_budget(
            started_at=0,
            now=20000,
            pilot_cycle_seconds=380,
            dev_seconds=2200,
            holdout_seconds=17000,
        )
        is None
    )
    with pytest.raises(ValueError, match="nonfinite"):
        freeze_budget(
            started_at=0,
            now=float("nan"),
            pilot_cycle_seconds=380,
            dev_seconds=2200,
            holdout_seconds=17000,
        )


def test_f21_seed_progressions_are_exact_and_disjoint() -> None:
    plan = allocate_seeds({220_000_000}, [(220_000_001, 1_000_003, 100)], start=220_000_000)
    assert plan["TRAIN_r0"]["base"] == 220_000_002
    from scripts.stage_f20 import progression_intersects

    occupied = []
    for spec in plan.values():
        progression = (spec["base"], spec["stride"], spec["count"])
        assert all(not progression_intersects(*progression, *other) for other in occupied)
        occupied.append(progression)


def test_f21_ready_rejects_identity_changes() -> None:
    expected = {
        "protocol": PROTOCOL,
        "target_samples": TARGET_SAMPLES,
        "started_at": 1.0,
        "deadline_at": 64801.0,
        "source_manifest_hash": "s",
        "input_manifest_hash": "i",
        "seed_manifest_hash": "z",
        "frozen_plan_hash": "p",
    }
    ready = {**expected, "status": "PASS", "all_g1_pass": True, "missing": []}
    validate_ready(ready, expected)
    for key in expected:
        with pytest.raises(ValueError, match="identity mismatch"):
            validate_ready({**ready, key: "changed"}, expected)
    with pytest.raises(ValueError, match="missing"):
        validate_ready({**ready, "missing": ["test"]}, expected)


def test_f21_update_lease_limits_each_update_not_segment() -> None:
    lease = make_update_lease("r0A", 65_536, 1000, 100)
    assert lease.to_samples == 67_584
    assert lease.deadline_at == 1000
    with pytest.raises(TimeoutError):
        make_update_lease("r0A", 65_536, 1000, 1000)


def test_f21_pointer_is_only_commit_marker_and_rejects_corruption(tmp_path: Path) -> None:
    identity = _identity()
    store = GenerationStore(tmp_path / "run", identity)
    payload = _instrument_payload(identity)
    receipt = {"task_id": "train/r0A/000002048", "added_samples": 2048, "update_count": 1}
    generation = commit_update(store, payload, receipt, time.time() + 30)
    assert store.committed_samples() == 2048
    assert store.pointer()["current"]["sha256"]
    assert store.committed_checkpoint() == generation
    generation.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="damaged"):
        store.committed_samples()


def test_f21_generation_without_pointer_never_counts(tmp_path: Path) -> None:
    identity = _identity()
    store = GenerationStore(tmp_path / "run", identity)
    generation = store.generation_path(1)
    generation.parent.mkdir(parents=True)
    generation.write_bytes(b"uncommitted")
    assert store.committed_samples() == 0
    committed = commit_update(
        store,
        _instrument_payload(identity),
        {"task_id": "x", "added_samples": 2048, "update_count": 1},
        time.time() + 30,
    )
    assert committed.is_file()
    assert store.committed_samples() == 2048
    assert len(list((store.run_dir / "quarantine").glob("update_*.pt"))) == 1


def test_f21_pointer_failure_preserves_orphan_then_retries(monkeypatch, tmp_path: Path) -> None:
    identity = _identity()
    store = GenerationStore(tmp_path / "run", identity)
    receipt = {"task_id": "train/r0A/000002048", "added_samples": 2048, "update_count": 1}
    original = store.commit_pointer

    def interrupted(*_args, **_kwargs):
        raise OSError("injected pointer failure")

    monkeypatch.setattr(store, "commit_pointer", interrupted)
    with pytest.raises(OSError, match="injected"):
        commit_update(store, _instrument_payload(identity), receipt, time.time() + 30)
    assert store.committed_samples() == 0
    assert store.generation_path(1).exists()
    monkeypatch.setattr(store, "commit_pointer", original)
    commit_update(store, _instrument_payload(identity), receipt, time.time() + 30)
    assert store.committed_samples() == 2048
    assert len(list((store.run_dir / "quarantine").glob("update_*.pt"))) == 1


def test_f21_spawned_wave_is_one_update_and_resumable(tmp_path: Path) -> None:
    root = _instrument_root(tmp_path)
    first = runner.run_training_wave(root, ("r0A",), 2048, "PILOT", time.time() + 180)
    assert first["status"] == "PASS"
    assert len(first["acks"]["r0A"]) == 1
    assert first["acks"]["r0A"][0]["added_samples"] == 2048
    second = runner.run_training_wave(root, ("r0A",), 2048, "PILOT", time.time() + 180)
    assert second == first


@pytest.mark.parametrize("run_id", ("r0A", "r0B"))
def test_f21_real_formal_rollout_and_cross_process_restore(tmp_path: Path, run_id: str) -> None:
    root = _instrument_root(tmp_path)
    runtime = runner.build_runtime(root, run_id, "PILOT")
    lease = make_update_lease(run_id, 0, time.time() + 180, time.time())
    ack = runner.execute_one_update(runtime, lease)
    assert ack["added_samples"] == 2048
    assert runtime["store"].committed_samples() == 2048
    local = runner.build_runtime(root, run_id, "PILOT")
    assert local["added"] == 2048
    model_digest = runner.f20_runner._digest(local["model"].state_dict())
    script = (
        "import json,sys; from pathlib import Path; "
        "from scripts import train_stage_f21 as r; "
        "x=r.build_runtime(Path(sys.argv[1]),sys.argv[2],'PILOT'); "
        "print(json.dumps({'added':x['added'],'model':r.f20_runner._digest(x['model'].state_dict())}))"
    )
    process = subprocess.run(
        [sys.executable, "-c", script, str(root), run_id],
        cwd=runner.ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert process.returncode == 0, process.stderr
    cross = json.loads(process.stdout)
    assert cross == {"added": 2048, "model": model_digest}
