"""Real native failure rehearsals for the new credit entry; no production updates."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import Refused, read

from scripts.credit_ops import CONTROL, manifest, put
from scripts.p2_diag_monitor import audit, run
from scripts.training_process_safety import identity


def population_exited(root):
    for path in root.glob("**/native/*.json"):
        row = read(path)
        if "role" in row:
            continue  # Live rehearsal owner/parent is outside the child Job population.
        current = identity(row["pid"])
        if current is not None and current.created_ticks == int(row["created_ticks"]):
            raise AssertionError("native worker survived failure")


def native():
    import psutil

    base = CONTROL / "faults/native01"
    base.mkdir(parents=True, exist_ok=False)
    cutoff = manifest()["window"]["compute_end"]
    results = {}
    result = run([sys.executable, "-c", "raise SystemExit(7)"], base / "exit", cutoff, 10)
    assert result["exit_code"] == 7
    population_exited(base / "exit")
    results["exit"] = result
    try:
        run(
            [sys.executable, "-c", "import time;time.sleep(30)"],
            base / "cutoff",
            time.time() + 1,
            1,
        )
    except Refused:
        results["cutoff"] = read(next((base / "cutoff").glob("native_scope/command_*/closed.json")))
        assert "TimeoutError" in results["cutoff"]["error"]
        population_exited(base / "cutoff")
    else:
        raise AssertionError("cutoff did not fire")
    (base / "monitor_fail").mkdir()
    (base / "monitor_fail/monitor").write_text("injected durable journal failure")
    try:
        run([sys.executable, "-c", "import time;time.sleep(30)"], base / "monitor_fail", cutoff, 10)
    except Exception:
        result = read(base / "monitor_fail/monitor_result.json")
        assert result["status"] == "FAIL" and result["errors"]
        population_exited(base / "monitor_fail")
        results["monitor_failure"] = result
    else:
        raise AssertionError("journal failure did not stop Job")
    owner_root = base / "owner"
    with (base / "owner.out").open("xb") as out, (base / "owner.err").open("xb") as err:
        process = subprocess.Popen(
            [sys.executable, str(Path(__file__)), "owner", str(owner_root)],
            cwd=ROOT,
            stdout=out,
            stderr=err,
            creationflags=0x08000000,
        )
        until = time.monotonic() + 15
        while not list((owner_root / "monitor").glob("*.json")):
            if process.poll() is not None or time.monotonic() > until:
                raise AssertionError("owner fixture did not start")
            time.sleep(0.1)
        own = read(owner_root / "identity.json")
        current = identity(own["pid"])
        assert current and current.created_ticks == int(own["created_ticks"])
        psutil.Process(own["pid"]).terminate()
        process.wait(timeout=10)
    time.sleep(0.3)
    population_exited(owner_root)
    evidence = audit(owner_root)
    gap = time.monotonic() - evidence["last_monotonic"]
    assert gap < 5
    results["owner_death"] = dict(identity=own, durable=evidence, tail_seconds=gap)
    put("qualification/native_faults01.json", dict(status="PASS", results=results))


def worker_fault(case):
    import psutil

    from puerto_rico.rl import expert_pool_credit_train as runtime
    from puerto_rico.rl.expert_pool_credit import seed

    workers = runtime.Workers(Path(manifest()["experts"]), seed("fault", "workers"), group="C1M")
    try:
        workers.exchange("frame")
        if case == "exit":
            workers.processes[0].terminate()
            workers.processes[0].join(timeout=3)
        else:
            psutil.Process(workers.processes[0].pid).suspend()
        try:
            workers.exchange("frame", timeout=0.5)
        except RuntimeError:
            pass
        else:
            raise AssertionError("broken worker not rejected")
    finally:
        workers.close()
    assert not any(p.is_alive() for p in workers.processes)
    put(
        f"qualification/worker_{case}.json",
        dict(status="PASS", pids=[p.pid for p in workers.processes]),
    )


def transaction():
    from scripts import credit_ops as ops
    from scripts import credit_work as work

    state = work.load(work.receipt("qualification/full03/C0S", 0), backup=True)
    target = "qualification/transaction01/C0S"
    real_copy = work.copy_verified

    def fail_copy(*args):
        raise OSError("injected copy interruption after primary checkpoint")

    work.copy_verified = fail_copy
    try:
        try:
            work.save(target, state, dict(fixture=True))
        except OSError:
            pass
        else:
            raise AssertionError("copy failure not injected")
        assert work.latest(target) is None
    finally:
        work.copy_verified = real_copy
    row = work.save(target, state, dict(fixture=True))
    assert work.save(target, state, dict(fixture=True)) == row
    conflict = dict(state, group="C0M")
    try:
        work.save(target, conflict, {})
    except ValueError:
        pass
    else:
        raise AssertionError("conflicting duplicate committed")
    real_publish = ops.publish_bytes
    calls = []

    def interrupt(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("injected receipt duplicate interruption")
        return real_publish(path, data)

    ops.publish_bytes = interrupt
    try:
        try:
            ops.put("qualification/partial_metadata01.json", dict(fixture=True))
        except OSError:
            pass
        try:
            ops.get("qualification/partial_metadata01.json")
        except Refused:
            pass
        else:
            raise AssertionError("split metadata silently accepted")
    finally:
        ops.publish_bytes = real_publish
    # Explicitly recover the registered canonical source, preserving failure evidence.
    ops.put(
        "qualification/metadata_repair01.json",
        dict(status="EXPLICIT_CANONICAL_COPY", copies=[str(p) for p in calls]),
    )
    ops.put("qualification/partial_metadata01.json", dict(fixture=True))
    put(
        "qualification/transaction_faults01.json",
        dict(
            status="PASS",
            committed_checkpoint=row["checkpoint_sha256"],
            orphan_primary_retained=True,
            conflict_rejected=True,
            split_read_rejected=True,
        ),
    )


def models():
    from scripts.credit_work import load, receipt
    from scripts.p2_transactions import fingerprint
    from scripts.qualify_expert_pool_p2 import equal

    reference = None
    hashes = {}
    for group in ("C0S", "C1M", "C1S", "C0M"):
        state = load(receipt(f"qualification/full03/{group}", 0), backup=True)
        if reference is not None:
            equal(reference, state["model"])
        reference = state["model"]
        hashes[group] = fingerprint(reference)
        assert not state["optimizer"]["state"]
    put(
        "qualification/common_initialization.json",
        dict(status="PASS", hashes=hashes, empty_adam=True),
    )


def evaluation():
    import numpy as np

    from puerto_rico.rl.expert_pool_credit import evaluation_episode, seed
    from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
    from scripts.credit_evaluation import EvaluationLane
    from scripts.expert_pool_admission import fixture
    from scripts.qualify_expert_pool_p2 import equal

    m = manifest()
    cases = []
    for seat in range(4):
        for scenario in ("mayor", "storage"):
            lane = EvaluationLane.__new__(EvaluationLane)
            lane.assets = Path(m["experts"])
            lane.spec = evaluation_episode("T2", 0, seat)
            lane.spec.update(
                episode=seed("qualification-micro", scenario, seat),
                stream="credit/qualification-micro",
            )
            lane.seat, lane.env = seat, fixture(scenario, seat)
            lane.actions, lane.micro_actions, lane.expert_actions = [], 0, 0
            lane.decision_sequence, lane.last_semantic_commit = 0, False
            lane._make_bots()
            lane.focal = FrozenExpert(
                lane.assets, "E6", seed=seed("qualification-focal", scenario, seat), seat=seat
            )
            State.compact(lane.focal)
            before = lane.frame()
            lane.env.state.plantation_deck.reverse()
            lane.env.state.players[(seat + 1) % 4].secret_vp += 19
            hidden = lane.frame()
            np.testing.assert_array_equal(before["entities"], hidden["entities"])
            np.testing.assert_array_equal(before["mask"], hidden["mask"])
            lane.env.state.plantation_deck.reverse()
            lane.env.state.players[(seat + 1) % 4].secret_vp -= 19
            lane.transition(lane.focal.act_env(lane.env))
            assert lane.env._micro is not None
            restored = EvaluationLane.restore(Path(m["expert_backup"]), lane.snapshot())
            equal(lane.snapshot(), restored.snapshot())
            for _ in range(3):
                left, right = lane.frame(), restored.frame()
                np.testing.assert_array_equal(left["entities"], right["entities"])
                np.testing.assert_array_equal(left["mask"], right["mask"])
                a, b = lane.focal.act_env(lane.env), restored.focal.act_env(restored.env)
                assert a == b
                assert lane.transition(a) == restored.transition(b)
            equal(lane.snapshot(), restored.snapshot())
            cases.append(dict(seat=seat, scenario=scenario, exact_expert_micro_restoration=True))
    put(
        "qualification/evaluation_micro_hidden.json",
        dict(
            status="PASS",
            cases=cases,
            seed_domain=(
                "credit root9400000; isolated frozen constructor globals; no vendor mutation"
            ),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "case",
        choices=[
            "native",
            "owner",
            "worker-exit",
            "worker-ipc",
            "transaction",
            "models",
            "evaluation",
        ],
    )
    parser.add_argument("root", nargs="?")
    a = parser.parse_args()
    if a.case == "owner":
        run(
            [sys.executable, "-c", "import time;time.sleep(40)"],
            Path(a.root),
            manifest()["window"]["compute_end"],
            50,
        )
    elif a.case.startswith("worker-"):
        worker_fault(a.case.split("-")[1])
    else:
        globals()[a.case]()
