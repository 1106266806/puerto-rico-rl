"""Real pool-ratio updates and cross-window transaction recovery."""

from __future__ import annotations

import base64
import dataclasses
import pickle
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from scripts import stage_f30r as protocol
from scripts import train_stage_f30r as runner
from scripts.stage_f20 import atomic_json, file_sha256
from scripts.stage_f21 import ProtocolViolation
from scripts.train_stage_f20 import _digest


def test_anchor_math_masking_and_gradient_direction() -> None:
    import math

    torch = runner.require_torch()
    mask = torch.tensor([[True, True, False]])
    teacher = torch.tensor([[math.log(0.75), math.log(0.25), 10_000.0]], requires_grad=True)
    logits = torch.tensor([[0.0, 0.0, -10_000.0]], requires_grad=True)
    reference = protocol.legal_log_probs(teacher, mask)
    loss = protocol.parent_policy_kl(logits, reference, mask)
    expected = 0.75 * math.log(1.5) + 0.25 * math.log(0.5)
    assert loss.item() == pytest.approx(expected, abs=1e-7)
    loss.backward()
    assert teacher.grad is None
    assert torch.allclose(logits.grad, torch.tensor([[-0.25, 0.25, 0.0]]), atol=1e-7)
    identical = protocol.parent_policy_kl(teacher, reference, mask)
    assert identical.item() == pytest.approx(0.0, abs=1e-7)
    single = torch.tensor([[False, True, False]])
    one = torch.tensor([[1e4, -1e4, 1e4]], requires_grad=True)
    zero = protocol.parent_policy_kl(one, protocol.legal_log_probs(teacher, single), single)
    zero.backward()
    assert zero.item() == 0.0 and not one.grad.any()


@pytest.mark.parametrize("bad", ("empty", "shape", "dtype", "nan", "reference", "normalization"))
def test_anchor_rejects_invalid_probability_inputs(bad: str) -> None:
    torch = runner.require_torch()
    logits = torch.zeros((2, 3))
    mask = torch.ones_like(logits, dtype=torch.bool)
    reference = protocol.legal_log_probs(logits, mask)
    if bad == "empty":
        mask[0] = False
    elif bad == "shape":
        mask = mask[:, :2]
    elif bad == "dtype":
        mask = mask.float()
    elif bad == "nan":
        logits[0, 0] = float("nan")
    elif bad == "reference":
        reference[0, 0] = float("inf")
    else:
        reference.fill_(0.0)
    with pytest.raises((ValueError, FloatingPointError)):
        protocol.parent_policy_kl(logits, reference, mask)


def test_reference_construction_preserves_rng_and_is_not_in_optimizer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from puerto_rico.rl.ppo import build_policy

    root = instrument_root(tmp_path / "reference")
    runtime = runner.build_runtime(root, "s0W", "INSTRUMENT")
    torch = runner.require_torch()
    reference = runtime["reference"]
    assert not reference.training and all(not p.requires_grad for p in reference.parameters())
    parent_digest = _digest(reference.state_dict())
    rng = torch.get_rng_state().clone()
    with torch.random.fork_rng(devices=[]):
        clone = build_policy(runtime["config"])
    assert torch.equal(rng, torch.get_rng_state())
    clone.eval().requires_grad_(False)
    optimizer = torch.optim.Adam(clone.parameters(), lr=protocol.LEARNING_RATE)
    with pytest.raises(ValueError, match="optimizer"):
        protocol.F30PPOUpdater(runtime["model"], runtime["config"], optimizer, clone, 0.1)
    steps = []
    reference_calls = []
    original_step = runtime["optimizer"].step
    original_forward = reference.forward

    def step(*args, **kwargs):
        norm = torch.sqrt(sum(p.grad.square().sum() for p in runtime["model"].parameters()))
        assert float(norm) <= runtime["config"].max_grad_norm + 1e-5
        steps.append(float(norm))
        return original_step(*args, **kwargs)

    def forward(observations):
        reference_calls.append(len(steps))
        return original_forward(observations)

    monkeypatch.setattr(runtime["optimizer"], "step", step)
    monkeypatch.setattr(reference, "forward", forward)
    runner.execute_one_update(runtime, lease(root, "s0W", 0))
    assert len(steps) == 16 and reference_calls == [0, 0, 0, 0]
    assert _digest(reference.state_dict()) == parent_digest
    assert all(p.grad is None for p in reference.parameters())
    payload = torch.load(runtime["store"].committed_checkpoint(), weights_only=False)
    metrics = payload["stage_f24_state"]["last_update"]
    assert metrics["anchor_loss"] >= -1e-6
    assert metrics["parent_kl_after"] >= -1e-5


def test_reference_identity_changes_refused_before_weight_load(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "reference_identity")
    identity = runner.recovery_identity(root, "s0W", "INSTRUMENT")
    for bad in (
        dataclasses.replace(identity, anchor_beta=0.0),
        dataclasses.replace(identity, role_weight=1.0),
        dataclasses.replace(identity, other_weight=2.0),
        dataclasses.replace(identity, normalization="MINIBATCH_MEAN_ONE"),
        dataclasses.replace(identity, role_definition="ROLE_PHASE"),
        dataclasses.replace(identity, anchor_beta=True),
        dataclasses.replace(identity, anchor_direction="LEARNER_TO_PARENT"),
        dataclasses.replace(identity, anchor_temperature=2.0),
        dataclasses.replace(identity, anchor_scope="POOL_ONLY"),
        dataclasses.replace(identity, reference_checkpoint_sha256="a" * 64),
        dataclasses.replace(identity, reference_config_hash="a" * 64),
        dataclasses.replace(identity, effective_config_hash="a" * 64),
        dataclasses.replace(identity, objective_config_hash="a" * 64),
    ):
        with pytest.raises(ProtocolViolation):
            bad.validate()


def test_both_arms_begin_with_identical_core_collector_and_rng(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "paired_initial")
    c = runner.build_runtime(root, "s0U", "INSTRUMENT")
    for lane in c["collector"].lanes:
        c["collector"]._start_lane(lane)
    c["collector"]._initialized = True
    c_state = c["collector"].state_snapshot()
    c_state.pop("phase")  # Provenance identifies the arm, not a game-state difference.
    left = {
        "model": c["model"].state_dict(),
        "adam": c["optimizer"].state_dict(),
        "collector": c_state,
        "opponents": runner.snapshot_opponents(c["collector"]),
    }
    k = runner.build_runtime(root, "s0W", "INSTRUMENT")
    for lane in k["collector"].lanes:
        k["collector"]._start_lane(lane)
    k["collector"]._initialized = True
    k_state = k["collector"].state_snapshot()
    k_state.pop("phase")
    right = {
        "model": k["model"].state_dict(),
        "adam": k["optimizer"].state_dict(),
        "collector": k_state,
        "opponents": runner.snapshot_opponents(k["collector"]),
    }
    for field in left:
        assert _digest(left[field]) == _digest(right[field]), field
    assert c["updater"].beta == 0.10 and k["updater"].beta == 0.10


def instrument_root(path: Path, target: int = 4096) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    now = time.time()
    atomic_json(
        path / "manifest.json",
        {**protocol.experiment_spec(), "run_kind": "INSTRUMENT", "started_at": now},
    )
    atomic_json(
        path / "windows/0001/window.json",
        {
            **protocol.execution_window(now, now + 3600),
            "window_id": "0001",
            "manifest_hash": file_sha256(path / "manifest.json"),
            "previous_closure_sha256": None,
        },
    )
    runner.freeze_input_and_source(path)
    used = runner.read_json(runner.origin.RUN_ROOT / "seed_manifest.json")["namespaces"][
        "EVALUATION"
    ]["base"]
    atomic_json(
        path / "seed_manifest.json",
        {
            "protocol": protocol.PROTOCOL,
            "namespaces": {"INSTRUMENT": {"base": used, "stride": 1, "count": 1}},
            "instrument_reservation": [
                protocol.INSTRUMENT_BASE,
                protocol.SEED_STRIDE,
                protocol.INSTRUMENT_COUNT,
            ],
        },
    )
    atomic_json(
        path / "instrument_spec.json",
        {"protocol": protocol.PROTOCOL, "run_kind": "INSTRUMENT", "target_samples": target},
    )
    return path


def lease(root: Path, run_id: str, before: int) -> dict:
    now = time.time()
    return {
        "task_id": f"train/INSTRUMENT/{run_id}/{before + 2048:09d}",
        "run_id": run_id,
        "from_samples": before,
        "to_samples": before + 2048,
        "dispatched_at": now,
        "deadline_at": now + 600,
        "window_id": runner.active_window(root)["window_id"],
        "window_hash": runner.window_hash(root),
    }


def close_window(root: Path) -> None:
    # Test fixture closes only after its synchronous update or bounded child exits.
    atomic_json(root / "execution_status.json", {"status": "PAUSED", "window_id": "0001"})
    atomic_json(root / "windows/0001/pause_result.json", {"status": "PAUSED", "window_id": "0001"})
    atomic_json(
        root / "windows/0001/closure.json",
        {
            "safe_to_sleep": True,
            "survivors": [],
            "ended_at": time.time(),
            "window_id": "0001",
            "window_hash": runner.window_hash(root),
            "window_result_sha256": file_sha256(root / "windows/0001/pause_result.json"),
            "lock_released": True,
        },
    )


def semantic_payload(path: Path) -> dict:
    payload = runner.require_torch().load(path, map_location="cpu", weights_only=False)
    stage = payload["stage_f24_state"]
    collector = stage["collector_state"]
    collector = {
        **collector,
        "lanes": [
            {**lane, "environment": pickle.loads(base64.b64decode(lane["environment"]))}
            for lane in collector["lanes"]
        ],
    }
    rollout = {
        k: v
        for k, v in stage["last_rollout"].items()
        if k not in {"rollout_seconds", "env_steps_per_second"}
    }
    return {
        **{
            k: payload[k]
            for k in ("model_state", "optimizer_state", "global_env_steps", "update_count")
        },
        "collector_state": collector,
        "opponents": stage["opponents"],
        "added_samples": stage["added_samples"],
        "added_updates": stage["added_updates"],
        "last_rollout": rollout,
        "last_update": stage["last_update"],
        "last_role_samples": stage["last_role_samples"],
    }


def test_fixed_curricula_window_and_fairness() -> None:
    assert len(protocol.RUN_IDS) == 6
    p20, f20 = protocol.curriculum("U")
    p10, f10 = protocol.curriculum("W")
    assert p20 == p10 and p20["FROZEN_POOL"] == 0.20
    assert sum(p20.values()) == pytest.approx(1)
    assert f20["FROZEN_POOL"] == pytest.approx(0.15)
    assert f10 == f20
    window = protocol.execution_window(protocol.FIRST_STOP_AT - 7200, protocol.FIRST_STOP_AT)
    assert window["dispatch_stop_at"] == protocol.FIRST_STOP_AT - 1800
    assert window["compute_finish_at"] == protocol.FIRST_STOP_AT - 900
    for start in (float("nan"), protocol.FIRST_STOP_AT - 1800):
        with pytest.raises(ValueError):
            protocol.execution_window(start, protocol.FIRST_STOP_AT)
    cursors = dict.fromkeys(protocol.RUN_IDS, 65536)
    assert protocol.next_barrier(protocol.TARGET_SAMPLES, cursors, []) == 65536
    cursors["s0W"] += 2048
    assert protocol.next_barrier(protocol.TARGET_SAMPLES, cursors, [65536]) == 131072
    with pytest.raises(ProtocolViolation):
        protocol.next_barrier(protocol.TARGET_SAMPLES, cursors, [])


@pytest.mark.parametrize("arm", ("U", "W"))
def test_sample_accounting_and_pool_floors(arm: str) -> None:
    targets, _floors = protocol.curriculum(arm)
    samples = {k: round(v * protocol.TARGET_SAMPLES) for k, v in targets.items()}
    samples[protocol.OLD_ORDER[0]] += protocol.TARGET_SAMPLES - sum(samples.values())
    assert protocol.validate_distribution(samples, arm)["status"] == "PASS"
    bad = {**samples, "FROZEN_POOL": 0}
    bad[protocol.OLD_ORDER[0]] += samples["FROZEN_POOL"]
    with pytest.raises(ProtocolViolation):
        protocol.validate_distribution(bad, arm)
    with pytest.raises(ProtocolViolation):
        protocol.validate_distribution({**samples, "FROZEN_POOL": True}, arm)


@pytest.mark.parametrize("run_id", ("s0U", "s0W"))
def test_two_real_updates_exact_after_cross_process_new_window(tmp_path: Path, run_id: str) -> None:
    direct_root = instrument_root(tmp_path / "direct")
    resumed_root = instrument_root(tmp_path / "resumed")
    direct = runner.build_runtime(direct_root, run_id, "INSTRUMENT")
    for before in (0, 2048):
        runner.execute_one_update(direct, lease(direct_root, run_id, before))
    first = runner.build_runtime(resumed_root, run_id, "INSTRUMENT")
    old_identity = first["identity"]
    old_lease = lease(resumed_root, run_id, 0)
    runner.execute_one_update(first, old_lease)
    close_window(resumed_root)
    runner.ensure_window(resumed_root, time.time() + 3600, True)
    assert runner.recovery_identity(resumed_root, run_id, "INSTRUMENT") == old_identity
    assert "deadline_at" not in dataclasses.asdict(old_identity)
    with pytest.raises(ProtocolViolation, match="lease"):
        runner.validate_lease(resumed_root, old_lease)
    code = (
        "import sys; from pathlib import Path; "
        "from scripts import train_stage_f30r as r; "
        "from tests.training.test_stage_f30r_training import lease; "
        "root=Path(sys.argv[1]); run=sys.argv[2]; "
        "x=r.build_runtime(root,run,'INSTRUMENT'); "
        "r.execute_one_update(x,lease(root,run,2048))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code, str(resumed_root), run_id],
        cwd=runner.ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert completed.returncode == 0, completed.stderr
    store = runner.GenerationStore(resumed_root / "instrument" / run_id, old_identity)
    left = semantic_payload(direct["store"].committed_checkpoint())
    right = semantic_payload(store.committed_checkpoint())
    for key in left:
        assert _digest(left[key]) == _digest(right[key]), key


def test_u_matches_f28_k_two_full_updates(tmp_path: Path) -> None:
    from scripts import train_stage_f28 as old
    from tests.training.test_stage_f28_training import instrument_root as old_root_fixture
    from tests.training.test_stage_f28_training import lease as old_lease

    from puerto_rico.rl.stage_f4 import capture_f4_rng_state

    root = instrument_root(tmp_path / "f30")
    old_root = old_root_fixture(tmp_path / "f28")
    runtime = runner.build_runtime(root, "s0U", "INSTRUMENT")
    prior = old.build_runtime(old_root, "s0K", "INSTRUMENT")
    assert _digest(runtime["optimizer"].state_dict()) == _digest(prior["optimizer"].state_dict())
    for before in (0, 2048):
        rng = capture_f4_rng_state(runtime["collector"].lanes)
        runner.execute_one_update(runtime, lease(root, "s0U", before))
        old.restore_f4_rng_state(rng, prior["collector"].lanes)
        old.execute_one_update(prior, old_lease(old_root, "s0K", before))
        assert _digest(runtime["model"].state_dict()) == _digest(prior["model"].state_dict())
        assert _digest(runtime["optimizer"].state_dict()) == _digest(
            prior["optimizer"].state_dict()
        )
        for key in (
            "policy_loss",
            "value_loss",
            "entropy",
            "approx_kl",
            "clip_fraction",
            "grad_norm",
        ):
            assert runtime["store"].committed_checkpoint() is not None
            new = runner.require_torch().load(
                runtime["store"].committed_checkpoint(), weights_only=False
            )
            previous = runner.require_torch().load(
                prior["store"].committed_checkpoint(), weights_only=False
            )
            assert (
                new["stage_f24_state"]["last_update"][key]
                == previous["stage_f24_state"]["last_update"][key]
            )


def test_window_overlap_old_protocol_and_source_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = instrument_root(tmp_path / "guard")
    with pytest.raises(runner.NeedsHandoff):
        runner.ensure_window(root, time.time() + 4000, True)
    monkeypatch.setattr(runner, "source_identity", lambda: {"changed": True})
    monkeypatch.setattr(
        runner, "build_policy", lambda _config: pytest.fail("weight construction occurred")
    )
    with pytest.raises(ProtocolViolation, match="source"):
        runner.build_runtime(root, "s0W", "INSTRUMENT")
    value = runner.read_json(root / "manifest.json")
    atomic_json(root / "manifest.json", {**value, "protocol": runner.origin.PROTOCOL})
    with pytest.raises(ProtocolViolation):
        runner.validate_manifest(root)


def test_watchdog_reaps_persistently_registered_orphan(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "orphan")
    script = (
        "import subprocess,sys; "
        "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
        "print(p.pid,flush=True); sys.stdin.read(1)"
    )
    controller = subprocess.Popen(
        [sys.executable, "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    child_pid = int(controller.stdout.readline())
    stamp = runner.process_start(controller.pid)
    child_created = runner.process_start(child_pid)
    try:
        runner.register_process(root, child_pid, "test_orphan", owner_pid=controller.pid)
        controller.stdin.write("x")
        controller.stdin.flush()
        controller.wait(timeout=10)
        runner.watchdog(root, controller.pid, stamp, "0001")
        assert not runner.process_running(child_pid, child_created)
        evidence = list((root / "windows/0001/cleanups").glob("*.json"))
        assert runner.read_json(evidence[0])["survivors"] == []
    finally:
        if controller.poll() is None:
            controller.kill()
        controller.wait(timeout=5)
        runner.terminate_registered(child_pid, child_created, time.time() + 5)


def test_pause_consumed_once_and_status_does_not_create(tmp_path: Path) -> None:
    missing = tmp_path / "absent"
    assert runner.status(missing)["status"] == "NOT_STARTED" and not missing.exists()
    with pytest.raises(FileNotFoundError):
        runner.request_pause(missing)
    root = instrument_root(tmp_path / "pause")
    request = runner.request_pause(root)
    assert runner.request_pause(root)["request_id"] == request["request_id"]
    assert runner.pause_requested(root)
    result = runner.finish_pause(root, "USER_REQUEST")
    assert result["status"] == "ENGINEERING_CHECKPOINT"
    assert not runner.pause_requested(root)
    assert not (root / "final.json").exists()


def test_four_real_workers_completed_wave_reentry_keeps_timing(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "wave")
    result = runner.run_training_wave(
        root, protocol.WAVES[0], 4096, "INSTRUMENT", runner.active_window(root)["compute_finish_at"]
    )
    assert result["status"] == "PASS" and set(result["cursors"].values()) == {4096}
    path = root / "instrument" / f"wave_000004096_{'_'.join(protocol.WAVES[0])}.json"
    before = path.read_bytes(), path.stat().st_mtime_ns
    close_window(root)
    runner.ensure_window(root, time.time() + 3600, True)
    repeated = runner.run_training_wave(
        root, protocol.WAVES[0], 4096, "INSTRUMENT", runner.active_window(root)["compute_finish_at"]
    )
    assert repeated == result
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


def test_identity_changes_lr_arm_or_curriculum_are_rejected(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "identity")
    identity = runner.recovery_identity(root, "s0W", "INSTRUMENT")
    for bad in (
        dataclasses.replace(identity, learning_rate=3e-4),
        dataclasses.replace(identity, arm="U"),
        dataclasses.replace(identity, protocol=runner.origin.PROTOCOL),
        dataclasses.replace(identity, curriculum_hash="a" * 64),
    ):
        with pytest.raises(ProtocolViolation):
            bad.validate()


def test_immutable_json_semantics_and_conflicts(tmp_path: Path) -> None:
    path = tmp_path / "fixed.json"
    runner.write_once(path, {"array": ("U", "W"), "scalar": 1})
    before = path.read_bytes(), path.stat().st_mtime_ns
    runner.write_once(path, {"scalar": 1, "array": ["U", "W"]})
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    for changed in (
        {"array": ["W", "U"], "scalar": 1},
        {"array": ["U", "W"], "scalar": True},
    ):
        with pytest.raises(ProtocolViolation):
            runner.write_once(path, changed)


def test_waitable_process_identity_rejects_reused_pid(tmp_path: Path) -> None:
    child = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.read(1)"], stdin=subprocess.PIPE
    )
    try:
        created = runner.process_start(child.pid)
        assert created is not None
        root = instrument_root(tmp_path / "native_kill")
        runner.register_process(root, child.pid, "native_identity_test")
        assert not runner.terminate_registered(child.pid, created + 10, time.time() + 5)
        assert child.poll() is None
        assert runner.terminate_registered(child.pid, created, time.time() + 5)
        child.wait(timeout=5)
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=5)


def test_receipt_window_bounds_and_strict_manifest_types(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "receipt")
    receipt = lease(root, "s0W", 0)
    runner.verify_receipt_window(root, receipt)
    for bad in (
        {**receipt, "window_hash": "a" * 64},
        {**receipt, "deadline_at": receipt["dispatched_at"] + 901},
    ):
        with pytest.raises(ProtocolViolation):
            runner.verify_receipt_window(root, bad)
    manifest = runner.read_json(root / "manifest.json")
    atomic_json(root / "manifest.json", {**manifest, "training_started": 0})
    with pytest.raises(ProtocolViolation):
        runner.validate_manifest(root)


def test_watchdog_records_observed_descendant_after_controller_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = instrument_root(tmp_path / "observed")
    script = (
        "import subprocess,sys; "
        "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
        "print(p.pid,flush=True); sys.stdin.read(1)"
    )
    controller = subprocess.Popen(
        [sys.executable, "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    child_pid = int(controller.stdout.readline())
    created = runner.process_start(controller.pid)
    child_created = runner.process_start(child_pid)
    observed = threading.Event()
    original = runner._publish_owned_process
    errors = []

    def register(*args, **kwargs):
        result = original(*args, **kwargs)
        if result["pid"] == child_pid:
            observed.set()
        return result

    monkeypatch.setattr(runner, "_publish_owned_process", register)

    def watch():
        try:
            runner.watchdog(root, controller.pid, created, "0001")
        except BaseException as error:
            errors.append(error)

    thread = threading.Thread(target=watch)
    thread.start()
    try:
        assert observed.wait(timeout=10), "watchdog never registered the actual child"
        controller.stdin.write("x")
        controller.stdin.flush()
        controller.wait(timeout=5)
        thread.join(timeout=10)
        assert not thread.is_alive() and not errors
        assert not runner.process_running(child_pid, child_created)
        path = next((root / "windows/0001/cleanups").glob("*.json"))
        assert str(child_pid) in runner.read_json(path)["registered_descendants"]
    finally:
        if controller.poll() is None:
            controller.terminate()
        controller.wait(timeout=5)
        if child_created is not None:
            runner.terminate_registered(child_pid, child_created, time.time() + 5)
        thread.join(timeout=10)


def test_authenticated_historical_view_rejects_engine_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts import diagnose_stage_f19 as diagnostic
    from tests.training.f27_legacy_web_compat import f18_authenticated_source_view

    f18_authenticated_source_view(monkeypatch)
    original = diagnostic.f18.file_hash
    engine = (runner.ROOT / "src/puerto_rico/core/engine.py").resolve()

    def changed(path: Path) -> str:
        return "0" * 64 if Path(path).resolve() == engine else original(path)

    monkeypatch.setattr(diagnostic.f18, "file_hash", changed)
    with pytest.raises(ValueError, match="protected historical source"):
        diagnostic.f18.source_identity()


def test_local_commit_gate_rejects_untracked_code_and_ignores_remote_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "git_fixture"
    repo.mkdir()

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True, timeout=15)

    git("init", "-b", "codex/f28-fixture")
    git(
        "-c",
        "user.name=F30 fixture",
        "-c",
        "user.email=f28@example.invalid",
        "commit",
        "--allow-empty",
        "-m",
        "test: fixture base",
    )
    execution = repo / "execution.py"
    execution.write_text("# isolated local backup fixture\n", encoding="utf-8")
    root = tmp_path / "backup"
    source = {"protocol": runner.PROTOCOL, "files": {"execution.py": file_sha256(execution)}}
    atomic_json(root / "source_manifest.json", source)
    monkeypatch.setattr(runner, "ROOT", repo)
    monkeypatch.setattr(runner, "source_identity", lambda: source)
    with pytest.raises(subprocess.CalledProcessError):
        runner.verify_local_commit(root)
    git("add", "execution.py")
    git(
        "-c",
        "user.name=F30 fixture",
        "-c",
        "user.email=f28@example.invalid",
        "commit",
        "-m",
        "test: tracked execution",
    )
    atomic_json(
        root / "remote_backup.json",
        {"backup_status": "PUSH_PENDING", "reason": "test-only timeout"},
    )
    assert runner.verify_local_commit(root)["status"] == "VERIFIED"


def test_phase_schedule_reserves_g5_and_rejects_bad_timing(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "schedule")
    window = runner.active_window(root)
    short = protocol.phase_schedule(window, [100.0, 20.0])
    assert short["g5_reserve_seconds"] == 3600
    assert short["evaluation_finish_at"] == window["compute_finish_at"] - 3600
    long = protocol.phase_schedule(window, [4000.0, 20.0])
    assert long["g5_reserve_seconds"] == 5025
    for values in ([], [0.0], [float("nan")], [True]):
        with pytest.raises(ProtocolViolation):
            protocol.phase_schedule(window, values)
    for stage in ("G1", "G5"):
        commands = runner.validation_commands(stage)
        assert "tests/training/f27_legacy_web_compat.py" in next(
            c for c in commands if "format" in c
        )


def test_validation_attempts_keep_failed_source_and_reexecute_full_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = instrument_root(tmp_path / "attempts")
    source_file = tmp_path / "fixture_source.txt"
    trace = tmp_path / "trace.txt"
    allow = tmp_path / "allow"
    source_file.write_text("old", encoding="utf-8")
    commands = [
        [
            sys.executable,
            "-c",
            "from pathlib import Path; import sys; "
            "p=Path(sys.argv[1]); p.write_text((p.read_text() if p.exists() else '')+'run\\n')",
            str(trace),
        ],
        [
            sys.executable,
            "-c",
            "from pathlib import Path; import sys; "
            "sys.exit(0 if Path(sys.argv[1]).exists() else 7)",
            str(allow),
        ],
    ]
    monkeypatch.setattr(runner, "validation_commands", lambda _stage: commands)
    monkeypatch.setattr(
        runner, "source_identity", lambda: {"fixture_sha": file_sha256(source_file)}
    )
    with pytest.raises(ProtocolViolation, match="validation failed"):
        runner.run_validation(root, "G1")
    old_progress = next((root / "validation_attempts/g1").glob("*/progress.json"))
    original = old_progress.read_bytes()
    source_file.write_text("new", encoding="utf-8")
    allow.touch()
    result = runner.run_validation(root, "G1")
    assert result["status"] == "PASS" and len(result["results"]) == 2
    assert trace.read_text().splitlines() == ["run", "run"]
    assert old_progress.read_bytes() == original
    assert len(list((root / "validation_attempts/g1").glob("*/progress.json"))) == 2
    before = (root / "validation_g1.json").stat().st_mtime_ns
    assert runner.run_validation(root, "G1") == result
    assert (root / "validation_g1.json").stat().st_mtime_ns == before
    # Simulate interruption after immutable attempt result but before accepted publication.
    (root / "validation_g1.json").unlink()
    assert runner.run_validation(root, "G1") == result
    assert trace.read_text().splitlines() == ["run", "run"]


def test_failed_pytest_retry_preserves_first_attempt_instrument_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = instrument_root(tmp_path / "pytest_retry")
    allow = tmp_path / "allow_retry"
    probe = tmp_path / "test_probe.py"
    probe.write_text(
        "from pathlib import Path\n"
        "def test_probe(tmp_path):\n"
        "    (tmp_path / 'instrument.txt').write_text('committed evidence')\n"
        f"    assert Path({str(allow)!r}).exists()\n",
        encoding="utf-8",
    )
    command = [
        sys.executable,
        "-m",
        "pytest",
        str(probe),
        "--basetemp",
        str(tmp_path / "probe_tmp"),
        "-q",
        "-o",
        f"cache_dir={tmp_path / 'probe_cache'}",
    ]
    monkeypatch.setattr(runner, "validation_commands", lambda _stage: [command])
    monkeypatch.setattr(runner, "source_identity", lambda: {"fixture": "unchanged"})
    with pytest.raises(ProtocolViolation, match="validation failed"):
        runner.run_validation(root, "G1")
    failure = runner.read_json(next((root / "validation_attempts").glob("G1_*.json")))
    previous = failure["execution_command"]
    first_temp = Path(previous[previous.index("--basetemp") + 1])
    evidence = next(first_temp.rglob("instrument.txt"))
    before = evidence.read_bytes(), evidence.stat().st_mtime_ns
    allow.touch()
    passed = runner.run_validation(root, "G1")
    actual = passed["results"][0]["execution_command"]
    assert actual[actual.index("--basetemp") + 1] != str(first_temp)
    assert (evidence.read_bytes(), evidence.stat().st_mtime_ns) == before
    assert passed["results"][0]["command"] == command
    assert runner.run_validation(root, "G1") == passed


def test_g5_pause_at_command_boundary_reuses_verified_command_in_new_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = instrument_root(tmp_path / "g5_pause")
    commands = [
        [
            sys.executable,
            "-c",
            "from pathlib import Path; import sys; "
            "from scripts import train_stage_f30r as r; r.request_pause(Path(sys.argv[1]))",
            str(root),
        ],
        [sys.executable, "-c", "print('second complete command')"],
    ]
    monkeypatch.setattr(runner, "validation_commands", lambda _stage: commands)
    with pytest.raises(runner.WindowPause):
        runner.run_validation(root, "G5")
    assert not (root / "validation_g5.json").exists()
    progress = runner.read_json(root / "validation_g5_progress.json")
    log = Path(progress["results"][0]["log_path"])
    before = log.stat().st_mtime_ns
    # This local fixture may publish closure only after actual registered children exit.
    assert all(
        runner.native.identity(row["pid"]) is None for row in runner.registered(root, "0001")
    )
    close_window(root)
    runner.ensure_window(root, time.time() + 3600, True)
    result = runner.run_validation(root, "G5")
    assert result["status"] == "PASS" and log.stat().st_mtime_ns == before
    assert result["results"][0]["window_id"] == "0001"
    assert result["results"][1]["window_id"] == "0002"


def test_verified_exit_requires_real_artifacts_and_matching_process(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "exit_receipt")
    artifact = root / "PREPARATION_READY.json"
    runner.write_once(artifact, {"status": "PASS", "protocol": protocol.PROTOCOL})
    receipt = runner.record_controller_exit(
        root, "preflight", "PASS_STAGE", {"status": "PASS"}, [artifact]
    )
    assert runner.verified_controller_exit(root, receipt["pid"], receipt["created_at"], "0001")
    assert not runner.verified_controller_exit(
        root, receipt["pid"], receipt["created_at"] + 1, "0001"
    )
    artifact.write_bytes(artifact.read_bytes() + b" ")
    assert not runner.verified_controller_exit(root, receipt["pid"], receipt["created_at"], "0001")


def test_watchdog_unknown_exit_sets_handoff_and_forbids_resume(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "unexpected")
    runner.atomic_json(root / "execution_status.json", {"status": "RUNNING", "window_id": "0001"})
    process = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.read(1)"], stdin=subprocess.PIPE
    )
    created = runner.process_start(process.pid)
    runner.register_process(root, process.pid, "controller", owner_pid=process.pid)
    runner.atomic_json(root / "controller.lock", {"pid": process.pid, "created_at": created})
    try:
        process.stdin.write(b"x")
        process.stdin.flush()
        process.wait(timeout=5)
        runner.watchdog(root, process.pid, created, "0001")
        result = runner.read_json(root / "execution_status.json")
        assert (
            result["status"] == "NEEDS_HANDOFF" and result["reason"] == "UNEXPECTED_CONTROLLER_EXIT"
        )
        assert not (root / "controller.lock").exists()
        with pytest.raises(runner.NeedsHandoff):
            runner.ensure_window(root, time.time() + 3600, True)
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=5)


def test_real_normal_controller_handoff_preserves_open_window(tmp_path: Path) -> None:
    root = instrument_root(tmp_path / "handoff")
    runner.atomic_json(
        root / "execution_status.json", {"status": "ENGINEERING", "window_id": "0001"}
    )
    code = (
        "from pathlib import Path; import sys; from scripts import train_stage_f30r as r; "
        "root=Path(sys.argv[1]); r.start_watchdog(root); "
        "p=root/'command_result.json'; value={'exit_code':0,'survivors':[]}; "
        "r.write_once(p,value); "
        "r.record_controller_exit(root,'engineering_command','PASS_STAGE',value,[p])"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code, str(root)],
        cwd=runner.ROOT,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert completed.returncode == 0, completed.stderr
    runner.wait_previous_controller_cleanup(root)
    assert runner.read_json(root / "execution_status.json")["status"] == "ENGINEERING"
    assert not (root / "windows/0001/closure.json").exists()


def test_complete_main_reentry_never_creates_window_or_starts_watchdog(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "complete"
    runner.write_once(root / "final.json", {"status": "COMPLETE"})
    monkeypatch.setattr(sys, "argv", ["f28", "--mode", "all", "--root", str(root)])
    monkeypatch.setattr(runner, "verify_complete_delivery", lambda _root: {"status": "COMPLETE"})
    monkeypatch.setattr(runner, "ensure_window", lambda *_args: pytest.fail("new window created"))
    monkeypatch.setattr(runner, "start_watchdog", lambda *_args: pytest.fail("watchdog started"))
    assert runner.main() == 0
    assert not (root / "windows").exists()


def test_old_publication_fixture_refuses_f30_scope(
    tmp_path: Path,
) -> None:
    from tests.training.f27_legacy_web_compat import legacy_publication_race

    # Original F27/F28 tests retain the actual race in full pytest.
    path = runner.ROOT / "runs/f30_legacy_scope_guard" / tmp_path.name / "publication.json"
    with pytest.raises(ValueError, match="F27 pytest-only"):
        legacy_publication_race(path, [{"model": 1}] * 2)
    assert not path.exists()
