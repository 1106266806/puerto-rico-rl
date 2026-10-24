"""ENGINEERING ONLY: real subprocess clock faults and actual F55 worker transactions."""

from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import pickle
import sys
import time
import uuid

import numpy as np
import pytest
from scripts import f55_lease_clock as clocks
from scripts import f55_training as training
from scripts.f55_context import ENGINEERING, RUN_ROOT, TABLES, read
from scripts.f55_protocol import publish, sha
from scripts.f55_replay import RoleReplay
from scripts.train_stage_f20 import _digest

BACKSTEP = 1.1682799


class EngineeringClock:
    """Child-local clock source only; never changes global/OS time."""

    def __init__(self, rollback_on_dispatch=False):
        self.wall_offset = 0.0
        self.ns_offset = 0
        self.rollback_on_dispatch = rollback_on_dispatch
        self.dispatched = False
        self.fault = False
        self.fault_at_validation = False

    def time(self):
        if self.fault_at_validation:
            frame = sys._getframe(1)
            while frame is not None:
                if frame.f_code.co_name == "validate_lease":
                    self.fault = True
                    break
                frame = frame.f_back
        if self.fault:
            raise OSError("ENGINEERING clock unavailable")
        if self.rollback_on_dispatch and not self.dispatched:
            frame = sys._getframe(1)
            while frame is not None:
                if frame.f_code.co_name == "make_lease":
                    self.dispatched = True
                    self.wall_offset = -BACKSTEP
                    return time.time()
                frame = frame.f_back
        return time.time() + self.wall_offset

    def monotonic_ns(self):
        return time.monotonic_ns() + self.ns_offset

    def __getattr__(self, name):
        return getattr(time, name)


def clock_cases():
    proxy = EngineeringClock()
    clocks.time = proxy
    tested = []

    def create():
        clocks._clock = None
        proxy.wall_offset = 0
        proxy.ns_offset = 0
        proxy.fault = False
        c = clocks.clock()
        end = time.time() + 2000
        lease = dict(kind="INSTRUMENT", phase_finish_at=end, **c.issue(end))
        return c, lease, end

    c, value, end = create()
    proxy.wall_offset = -BACKSTEP
    c.validate(value, end)
    tested.append("rollback_accepted_without_extension")
    proxy.ns_offset = 901_000_000_000
    try:
        c.validate(value, end)
    except clocks.LeaseTimingError as error:
        assert error.reason == "elapsed_unit_budget_expired"
    else:
        raise AssertionError("rollback granted elapsed time")
    tested.append("elapsed_expiry_despite_rollback")
    c, value, end = create()
    proxy.wall_offset = 400
    peak = c.sample()
    proxy.wall_offset = -400
    proxy.ns_offset = 200_000_000_000
    assert c.sample()["at"] >= peak["at"] + 199.99
    tested.append("forward_then_rollback_no_refund")
    proxy.wall_offset = 3000
    try:
        c.validate(value, end)
    except clocks.LeaseTimingError:
        pass
    else:
        raise AssertionError("absolute forward cutoff accepted")
    tested.append("forward_absolute_cutoff")
    for case in ("oversized", "foreign_owner", "missing", "nonfinite", "future", "phase", "hard"):
        c, value, end = create()
        if case == "oversized":
            value["lease_clock"]["deadline_monotonic_ns"] += 1_000_000_000
        if case == "foreign_owner":
            value["lease_clock"]["owner_created_ticks"] += 1
        if case == "missing":
            del value["lease_clock"]
        if case == "nonfinite":
            value["deadline_at"] = float("nan")
        if case == "future":
            value["lease_clock"]["dispatched_monotonic_ns"] += 100_000_000_000
        if case == "phase":
            value["phase_finish_at"] = value["deadline_at"] - 1
        if case == "hard":
            end = value["phase_finish_at"] - 1
        try:
            c.validate(value, end)
        except clocks.LeaseTimingError:
            pass
        else:
            raise AssertionError(case + " accepted")
        tested.append(case + "_rejected")
    c, value, end = create()
    proxy.fault = True
    assert c.diagnostic()["status"] == "UNKNOWN"
    tested.append("unknown_diagnostic_retained")
    proxy.fault = False
    clocks._clock = None
    identity = clocks.native.identity
    try:
        clocks.native.identity = lambda pid: None
        assert clocks.clock_diagnostic()["status"] == "UNKNOWN"
    finally:
        clocks.native.identity = identity
    tested.append("native_clock_initialization_unknown_retained")
    proxy.wall_offset = float("nan")
    clocks._clock = None
    assert clocks.clock_diagnostic()["status"] == "UNKNOWN"
    tested.append("nonfinite_clock_initialization_unknown_retained")
    return dict(status="PASS", engineering_fixture_only=True, cases=tested)


def setup_runtime(monkeypatch, tmp_path):
    from scripts.f46_trace import play_recorded_game
    from scripts.f55_evaluation import policies
    from scripts.stage_f20 import balanced_assignments
    from scripts.stage_f30 import legal_log_probs
    from scripts.stage_f39_f41 import TABLE_TEMPLATES

    torch = training.require_torch()
    torch.set_num_threads(1)
    common, models = policies("BANK")
    base = read(ENGINEERING / "engineering_eval_scope/seed_manifest.json")["namespaces"][
        "TARGETED_EVAL"
    ]["base"]
    row = play_recorded_game(
        seed=base + 1,
        focal=0,
        labels=balanced_assignments(TABLE_TEMPLATES["X01"], 1)[0],
        policies={**common, "E": models["H"]},
        deadline_at=time.time() + 120,
        record_trace=True,
    )
    samples = [s for s in row["trace"]["samples"] if s["decision_kind"] == "choose_role"]
    obs = np.asarray([s["observation"] for s in samples], dtype=np.float32)
    mask = np.asarray([s["legal_mask"] for s in samples], dtype=np.bool_)
    with torch.inference_mode():
        logits, _ = models["H"].model(torch.as_tensor(obs))
        logp = legal_log_probs(logits, torch.as_tensor(mask)).numpy()

    # These small repeated arrays are an engineering fixture, never a 512-game science bank.
    def fixture_loader(path, seed):
        assert path == RUN_ROOT / "bank/bank_manifest.json"
        return RoleReplay(
            {
                t: [dict(observations=obs.copy(), legal_mask=mask.copy(), teacher_logp=logp.copy())]
                for t in TABLES
            },
            "A" * 64,
            seed,
        )

    monkeypatch.setattr(RoleReplay, "load", fixture_loader)
    monkeypatch.setattr(training, "verify_source", lambda root: "B" * 64)
    monkeypatch.setattr(training, "check_source", lambda: None)
    assert tmp_path.resolve().is_relative_to(
        ENGINEERING.resolve()
    ) or tmp_path.resolve().is_relative_to((training.ROOT / "runs").resolve())
    # Explicit temporary test root is redirected under the permitted engineering subtree.
    root = ENGINEERING / "runtime_body_fixtures" / (tmp_path.name + "_" + str(time.time_ns()))
    root.mkdir(parents=True)
    inputs, parent, updates = training.runtime_inputs(root)
    space = read(RUN_ROOT / "seed_manifest.json")["namespaces"]["TARGETED_INSTRUMENT_s0"]
    publish(root / "seed_manifest.json", dict(namespaces={"INSTRUMENT_s0": space}))
    publish(
        root / "manifest.json",
        dict(protocol=training.PROTOCOL, run_kind="INSTRUMENT", started_at=time.time()),
    )

    def identity(where, run, kind):
        assert kind == "INSTRUMENT" and run in {"s0U", "s0R"}
        spec = training.RUN_SPEC[run]
        item = training.RecoveryIdentity(
            protocol=training.PROTOCOL,
            run_kind=kind,
            run_id=run,
            arm=spec["arm"],
            replicate=0,
            parent_checkpoint_sha256=training.PARENT_SHA256,
            parent_global_steps=training.PARENT_GLOBAL_STEPS,
            parent_update_count=updates,
            target_samples=4096,
            training_seed=space["base"],
            curriculum_hash=training.sha256_json(training.curriculum_identity(spec["arm"])),
            started_at=read(root / "manifest.json")["started_at"],
            manifest_hash=sha(root / "manifest.json"),
            source_hash="B" * 64,
            input_hash=sha(RUN_ROOT / "input_manifest.json"),
            seed_hash=sha(root / "seed_manifest.json"),
            plan_hash="C" * 64,
            learning_rate=training.LEARNING_RATE,
            effective_config_hash=training.sha256_json(
                training.config_for_model(run, parent).to_dict()
            ),
            optimizer_transition=training.OPTIMIZER_TRANSITION,
            objective_config_hash=training.sha256_json(training.objective(spec["arm"])),
            reference_checkpoint_sha256=training.PARENT_SHA256,
            reference_config_hash=training.sha256_json(parent.to_dict()),
            uniform_anchor_beta=0.10,
            numpy_version=np.__version__,
            bank_sha256="A" * 64,
            replay_seed=base,
        )
        item.validate()
        return item

    monkeypatch.setattr(training, "recovery_identity", identity)
    return root


class Channel:
    def __init__(self):
        self.messages = []

    def send(self, value):
        self.messages.append(value)

    def close(self):
        pass


def runtime_case(case):
    global training
    monkeypatch = pytest.MonkeyPatch()
    if case == "original":
        source = ENGINEERING / "development/original_f55r_failure/raw/scripts/f55_training.py"
        if not source.exists():
            raise RuntimeError("original preserved source unavailable")
        assert sha(source) == "02275D01BA6D99A5B1473EB7A1DB1E5FCB944C3E200002DA49EA346A866FF01F"
        spec = importlib.util.spec_from_file_location(
            "engineering_f55_original_clock_regression", source
        )
        legacy = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = legacy
        spec.loader.exec_module(legacy)
        training = legacy
    root = setup_runtime(monkeypatch, ENGINEERING / "runtime_body_fixtures" / uuid.uuid4().hex)
    finish = time.time() + 2000
    if case == "original":
        training.RUN_ROOT = root
        publish(
            root / "implementation_window.json",
            dict(window_id="0002", engineering_fixture_only=True),
        )
        training.time = EngineeringClock(rollback_on_dispatch=True)
        lease = training.make_lease(root, "s0U", "INSTRUMENT", 0, finish)
        publish(root / "original_issued_lease.json", lease)
        try:
            training.validate_lease(root, lease)
        except ValueError as error:
            assert str(error) == "expired or oversized update lease"
            assert training.time.time() < lease["dispatched_at"]
            publish(
                root / "result.json",
                dict(
                    status="REPRODUCED",
                    error=str(error),
                    original_source_sha256=sha(source),
                    lease=lease,
                    observed=training.time.time(),
                    engineering_fixture_only=True,
                ),
            )
            return read(root / "result.json")
        raise AssertionError("original rollback failure did not reproduce")
    proxy = EngineeringClock(rollback_on_dispatch=case in {"U", "R"})
    training.time = proxy
    clocks.time = proxy
    clocks._clock = None
    run = "s0R" if case == "R" else "s0U"
    if case in {"U", "R"}:
        for target in (2048, 4096):
            channel = Channel()
            training.worker(channel, str(root), run, "INSTRUMENT", target, finish)
            assert channel.messages[-1] == dict(status="COMPLETE", run_id=run, added=target)
            restored = training.build_runtime(root, run, "INSTRUMENT")
            assert restored["added"] == target
            payload = training.require_torch().load(
                restored["store"].committed_checkpoint(), map_location="cpu", weights_only=False
            )
            assert _digest(restored["model"].state_dict()) == _digest(payload["model_state"])
            assert _digest(restored["optimizer"].state_dict()) == _digest(
                payload["optimizer_state"]
            )
            saved = payload["stage_f24_state"]
            current = restored["collector"].state_snapshot()
            for field in (
                "rng_state",
                "distribution",
                "health",
                "episode_cursor",
                "sample_weighted_scheduler",
            ):
                assert _digest(current[field]) == _digest(saved["collector_state"][field])

            def decoded_lanes(state):
                return [
                    {**lane, "environment": pickle.loads(base64.b64decode(lane["environment"]))}
                    for lane in state["lanes"]
                ]

            assert _digest(decoded_lanes(current)) == _digest(
                decoded_lanes(saved["collector_state"])
            )
            if run.endswith("R"):
                assert _digest(restored["role_replay"].snapshot()) == _digest(saved["role_replay"])
                assert restored["role_replay"].exposures == (target // 2048) * 8192
            else:
                assert restored["role_replay"] is None
        return dict(
            status="PASS",
            case=case,
            root=str(root),
            samples=4096,
            updates=2,
            rollback_seconds=BACKSTEP,
            engineering_fixture_only=True,
        )
    if case == "worker_unknown":
        proxy.fault_at_validation = True
        channel = Channel()
        try:
            training.worker(channel, str(root), run, "INSTRUMENT", 2048, finish)
        except OSError:
            pass
        else:
            raise AssertionError("unknown worker clock accepted")
        value = channel.messages[-1]
        assert value["status"] == "ERROR_OR_UNKNOWN"
        assert value["clock_observation"]["status"] == "UNKNOWN"
        assert value["issued_lease"] is not None
        assert not (root / "instrument" / run / "latest.json").exists()
        return dict(
            status="PASS", case=case, unknown_evidence_retained=True, engineering_fixture_only=True
        )
    live = training.build_runtime(root, run, "INSTRUMENT")
    lease = training.make_lease(root, run, "INSTRUMENT", 0, finish)
    if case == "late_commit":
        # Fault the engineering clock when the actual flushed proposed pointer exists.
        pending = live["store"].run_dir / "latest.json.lease_pending"
        original_ns = proxy.monotonic_ns

        def ns():
            return original_ns() + (
                901_000_000_000
                if pending.exists() and sys._getframe(1).f_code.co_name == "sample"
                else 0
            )

        proxy.monotonic_ns = ns
        try:
            training.execute_one_update(live, lease)
        except clocks.LeaseTimingError as error:
            assert error.reason == "elapsed_unit_budget_expired"
        else:
            raise AssertionError("late pointer committed")
        assert pending.exists()
    else:
        if case == "wrong_window":
            lease["window_id"] = "0002"
        elif case == "wrong_source":
            lease["source_hash"] = "D" * 64
        elif case == "record_mismatch":
            lease["input_hash"] = "D" * 64
        elif case == "expired":
            proxy.ns_offset = 901_000_000_000
        elif case == "clock_unknown":
            proxy.fault = True
        else:
            raise ValueError(case)
        try:
            training.execute_one_update(live, lease)
        except (ValueError, RuntimeError, OSError):
            pass
        else:
            raise AssertionError("invalid lease accepted")
    assert live["store"].pointer() is None
    return dict(
        status="PASS",
        case=case,
        no_committed_checkpoint=True,
        root=str(root),
        engineering_fixture_only=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True)
    args = parser.parse_args()
    if args.case == "clock":
        value = clock_cases()
    elif args.case in {"native_deadline", "native_unknown"}:
        clocks.time = EngineeringClock()
        clocks.time.wall_offset = -10000
        if args.case == "native_unknown":
            clocks.time.fault = True
        with clocks.UnitDeadline(time.time() + 1000, time.monotonic_ns() + 250_000_000):
            time.sleep(5)
        raise AssertionError("native deadline did not terminate")
    else:
        value = runtime_case(args.case)
    print(json.dumps(value, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
