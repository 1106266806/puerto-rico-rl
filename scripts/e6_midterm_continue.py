"""Continue the fixed E6 precision comparison in the authorized midterm window."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psutil
from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha, within
from experiment_ops.native import controller_lock, lock_check, register, snapshot, verify_exit

from scripts import e6_advice_precision as precision
from scripts import e6_advice_selection as selection
from scripts import e6_advice_selection_work as selection_work
from scripts import generalist_ops, p2_native
from scripts.critic_binding import adapted, bind

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = Path("F:/puertorico")
PYTHON = WORKSPACE / ".venv/gpu/Scripts/python.exe"
MODULE = "scripts.e6_midterm_continue"
RUN = "E6_ADVICE_LABEL_PRECISION_01_MIDTERM_CONT01"
PRIMARY = Path("D:/PuertoRicoArtifacts") / RUN
BACKUP = WORKSPACE / "PuertoRicoArtifactBackup" / RUN
CONTROL = ROOT / "runs/engineering_validation" / RUN.lower()
OLD_PRIMARY = PRIMARY.with_name(precision.TASK)
OLD_BACKUP = BACKUP.with_name(precision.TASK)
OLD_CONTROL = WORKSPACE / "runs/engineering_validation" / precision.TASK.lower()
PROOF = WORKSPACE / "migration-20261112/precision-salvage.json"
INVENTORY = PROOF.with_name("precision-assets-sha256.json")
PROOF_SHA = "a464d9d51b130b32e2f476d2143da8339c78745fa1ee019d67fef6adfb3e288c"
MANIFEST = "c52b8b3e1770449602cfa09f06e7e7cd20c7bb6fd29ad8028a4bbd6b927fbf58"
FREEZE = "be763485e49aa7ba896917074fe643f9ae06354c1f74c5ba85a1a5208f9eb6d5"
SCIENCE = datetime.fromisoformat("2026-11-26T19:20:00+08:00").timestamp()
WRITES = datetime.fromisoformat("2026-11-26T19:45:00+08:00").timestamp()
RECOVERY = precision.RECOVERY
MAXIMA = precision.MAXIMA | {"q_recovery": 180}
FROZEN_FILES = (
    "scripts/e6_midterm_continue.py",
    "docs/midterm-e6-continuation.md",
    "tests/training/test_e6_midterm_continue.py",
)
PREPARED_EXECUTION = "control/midterm_execution.json"
EXECUTION = "control/midterm_execution_owner_rev01.json"
Q = "qualification/midterm_cold_recovery.json"
Q_MONITOR = "qualification/midterm_monitor.json"

_capacity = bind(
    precision._capacity,
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    CONTROL=CONTROL,
    CUTS={"08:10": WRITES},
    _sizes=[],
    _disk_checked=0.0,
)
_store = bind(
    generalist_ops,
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    CONTROL=CONTROL,
    guard=_capacity.guard,
    check_capacity=_capacity.check_capacity,
)
_store.authority_path.__defaults__ = (PRIMARY,)
_store.put = adapted(
    generalist_ops.put,
    vars(_store),
    [
        (
            "    for root in (PRIMARY, BACKUP):",
            "    check_capacity(len(raw))\n    for root in (PRIMARY, BACKUP):",
        )
    ],
)
ops = bind(
    precision.ops,
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    CONTROL=CONTROL,
    OWNER=CONTROL / "owner",
    ROOT=ROOT,
    PYTHON=PYTHON,
    MODULE=MODULE,
    guard=_capacity.guard,
    check_capacity=_capacity.check_capacity,
    put=_store.put,
    get=_store.get,
    save=_store.save,
    load=_store.load,
    authority_sha=_store.authority_sha,
)

# The legacy selection solver is read-only here. Its authority pointers live in
# the original workspace beside the original selection controller.
_SELECTION_CONTROL = OLD_CONTROL.with_name(selection.TASK.lower())
selection._storage.CONTROL = _SELECTION_CONTROL
selection.ops.CONTROL = _SELECTION_CONTROL
selection.ops.OWNER = _SELECTION_CONTROL.with_name(_SELECTION_CONTROL.name + "_owner")


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-c", "core.autocrlf=false", *args], cwd=ROOT)


def current_context() -> dict[str, Any]:
    thread = os.environ["CODEX_THREAD_ID"]
    latest: tuple[str, dict[str, Any]] | None = None
    for path in selection.SESSION_ROOT.rglob(f"*{thread}*.jsonl"):
        for line in path.open(encoding="utf-8"):
            if '"turn_context"' not in line:
                continue
            row = json.loads(line)
            if row.get("type") == "turn_context":
                entry = row["payload"]
                timestamp = row["timestamp"]
                if latest is None or timestamp > latest[0]:
                    latest = timestamp, entry
    if (
        latest is None
        or latest[1].get("model") != "gpt-6.2-sol"
        or latest[1].get("effort") not in {"xhigh", "ultra"}
    ):
        raise ValueError("Verified current Sol xhigh/ultra context is required")
    return {k: latest[1][k] for k in ("model", "effort", "turn_id")} | {"thread": thread}


def inherited_tickets(proof: dict[str, Any]) -> set[tuple[int, int]]:
    if (
        proof["status"] != "PASS_SALVAGED_PREFIX"
        or proof["scientific_status"] != "INCOMPLETE_STOPPED_UNSEALED"
        or proof["manifest"] != MANIFEST
        or proof["freeze"] != FREEZE
        or proof["dispatch_allowed"] is not False
        or proof["exit_proof"]["status"] != "PASS"
        or proof["exit_proof"]["survivors"]
    ):
        raise ValueError("The historical shutdown and salvage proof do not match")
    tickets = {tuple(pair) for pair in proof["qualified_pair_indices"]}
    if tickets != set(list(label_schedule())[:86]) or proof["counts"] != dict(
        continuation=172, evaluation=0, qualification=60, fit=0, test=0
    ):
        raise ValueError("Cannot change the accepted prefix or inherit a different attempt ledger")
    return tickets


def label_schedule():
    return ((index, repeat) for index in range(384) for repeat in range(2, 8))


def historical() -> tuple[dict[str, Any], dict[str, Any]]:
    proof = read(checked(PROOF, PROOF_SHA))
    inherited_tickets(proof)
    for root in (OLD_PRIMARY, OLD_BACKUP):
        checked(root / f"control/manifest_versions/{MANIFEST}.json", MANIFEST)
        checked(root / f"control/freeze_versions/{FREEZE}.json", FREEZE)
    manifest = read(OLD_BACKUP / f"control/manifest_versions/{MANIFEST}.json")
    if manifest["task"] != precision.TASK or manifest["caps"] != precision.CAPS:
        raise ValueError("Source science manifest changed")
    return proof, read(OLD_BACKUP / f"control/freeze_versions/{FREEZE}.json")


def sources(historical_files: dict[str, str], expected: dict[str, str] | None = None):
    for name, digest in historical_files.items():
        checked(within(ROOT, name), digest)
    actual = {}
    for name in FROZEN_FILES:
        path = within(ROOT, name)
        if git("show", f"HEAD:{name}") != path.read_bytes():
            raise ValueError(f"Midterm execution source differs from the local commit: {name}")
        actual[name] = sha(path)
    if expected is not None and actual != expected:
        raise ValueError("Midterm source identity shifted")
    return actual


def prepare() -> None:
    _capacity.guard()
    proof, old_freeze = historical()
    context = current_context()
    frozen = sources(old_freeze["files"])
    inventory = read(INVENTORY)
    if len(inventory) != proof["dual_files"] or len(inventory) != 797:
        raise ValueError("Saved inventory has the wrong size")
    for path, digest in inventory.items():
        if (
            checked(within(OLD_PRIMARY, path), digest).stat().st_size
            != checked(within(OLD_BACKUP, path), digest).stat().st_size
        ):
            raise ValueError("Inherited file size changed")
    # Verify the original active scope is still absent before allocating a new one.
    locks = [
        dict(path=str(p), sha256=sha(p))
        for root in (OLD_CONTROL, OLD_CONTROL.with_name(OLD_CONTROL.name + "_owner"))
        for p in root.rglob("controller.lock")
    ]
    if (
        verify_exit([OLD_CONTROL, OLD_CONTROL.with_name(OLD_CONTROL.name + "_owner")], locks)[
            "status"
        ]
        != "PASS"
    ):
        raise ValueError("Original scope did not independently exit")
    with controller_lock(CONTROL):
        if ops.exists(EXECUTION) or ops.exists(PREPARED_EXECUTION):
            raise ValueError("The execution receipt already exists")
        for path, digest in inventory.items():
            for old, new in ((OLD_PRIMARY, PRIMARY), (OLD_BACKUP, BACKUP)):
                _capacity.guard()
                checked(within(old, path), digest)
                if copy_verified(within(old, path), within(new, path)) != digest:
                    raise ValueError("Inherited copy changed bytes")
            if os.path.samestat(within(PRIMARY, path).stat(), within(BACKUP, path).stat()):
                raise ValueError("The two independent continuation roots alias")
        for label, digest in (("manifest", MANIFEST), ("freeze", FREEZE)):
            publish(
                CONTROL / f"authority_{label}.json",
                dict(path=f"control/{label}_versions/{digest}.json", sha256=digest),
            )
        ops.put(
            EXECUTION,
            dict(
                run=RUN,
                scope=precision.TASK,
                historical_manifest=MANIFEST,
                historical_freeze=FREEZE,
                context=context,
                commit=git("rev-parse", "HEAD").decode().strip(),
                sources=frozen,
                deadline=SCIENCE,
                writer_deadline=WRITES,
                proof_sha256=PROOF_SHA,
                inventory_sha256=sha(INVENTORY),
                inherited_pairs=86,
                inherited_attempts=proof["counts"],
                roots=[str(PRIMARY), str(BACKUP)],
            ),
        )
        status("PREPARED", labels=86)


def revise_owner() -> None:
    """Rebind a pre-dispatch owner failure while retaining the original receipt."""
    _capacity.guard()
    if time.time() + 180 + RECOVERY >= SCIENCE:
        raise TimeoutError("No time for the next bounded native unit")
    old = ops.get(PREPARED_EXECUTION)
    old_sha = sha(PRIMARY / PREPARED_EXECUTION)
    if (
        not set(git("diff", "--name-only", old["commit"], "HEAD").decode().splitlines())
        <= set(FROZEN_FILES)
        or ops.get("control/status.json")["stage"] != "PREPARED"
        or any((CONTROL / "tickets").glob("*.json"))
        or ops.exists(Q)
        or ops.exists(Q_MONITOR)
        or any(ops.budget_used(kind) != value for kind, value in old["inherited_attempts"].items())
    ):
        raise ValueError("Cannot revise an owner after any scientific unit dispatch")
    locks = [dict(path=str(path), sha256=sha(path)) for path in CONTROL.rglob("controller.lock")]
    # The previous Deadline raised before register() or process creation.
    # Empty inventories must never be reported as a successful process exit proof.
    owner = CONTROL / "owner"
    if any(CONTROL.rglob("launch.json")) or any(owner.glob("native/*.json")):
        raise ValueError("A registered prior owner requires a real exit proof")
    for entry in locks:
        lock_check(Path(entry["path"]), entry["sha256"])
    reports = [snapshot()[1] for _ in range(2)]
    if any(CONTROL.rglob("launch.json")) or any(owner.glob("native/*.json")):
        raise ValueError("Native dispatch appeared during the owner check")
    proof = dict(status="NO_NATIVE_UNIT_STARTED", locks_verified=len(locks), snapshots=reports)
    frozen = sources(ops.get("control/freeze.json")["files"])
    with controller_lock(CONTROL):
        ops.put(
            EXECUTION,
            old
            | dict(
                commit=git("rev-parse", "HEAD").decode().strip(),
                context=current_context(),
                sources=frozen,
                previous_execution_sha256=old_sha,
                owner_failure="Engineering Deadline rejects a window above 900 seconds",
                pre_dispatch_owner_proof=proof,
                dispatched_units_before_revision=0,
            ),
        )
    print(json.dumps({"stage": "OWNER_REBOUND", "labels": old["inherited_pairs"]}), flush=True)


def execution(*, verify_sources: bool = False) -> dict[str, Any]:
    row = ops.get(EXECUTION)
    if (
        row["run"] != RUN
        or row["scope"] != precision.TASK
        or row["historical_manifest"] != MANIFEST
        or row["historical_freeze"] != FREEZE
        or row["deadline"] != SCIENCE
        or row["writer_deadline"] != WRITES
        or row["roots"] != [str(PRIMARY), str(BACKUP)]
        or row["proof_sha256"] != PROOF_SHA
        or row["inventory_sha256"] != sha(INVENTORY)
        or ops.authority_sha("manifest") != MANIFEST
        or ops.authority_sha("freeze") != FREEZE
        or row["commit"] != git("rev-parse", "HEAD").decode().strip()
    ):
        raise ValueError("Continuation execution receipt or science identity changed")
    if verify_sources:
        sources(ops.get("control/freeze.json")["files"], row["sources"])
    return row


def evidence() -> dict[str, Any]:
    manifest = ops.get("control/manifest.json")
    for root in (PRIMARY, BACKUP):
        checked(root / "control/provenance.json", manifest["provenance_sha"])
    return ops.get("control/provenance.json")


def make_work():
    from scripts.e6_advice_precision_work import SourceAdapter, Work

    return Work(runner, SourceAdapter(selection, selection_work))


runner = SimpleNamespace(
    TASK=precision.TASK,
    ops=ops,
    TABLES=precision.TABLES,
    source=selection,
    evidence=evidence,
    make_work=make_work,
    scene=precision.scene,
    eval_path=precision.eval_path,
    CAPS=precision.CAPS,
)


def qualify_cold(work, check) -> None:
    """Re-run both certified arms with unchanged root, weights, seed and terminal evidence."""
    from scripts.e6_advice_precision_work import _image, fingerprint, verified_terminal

    index, repeat = 0, 2
    receipt, value = work.source.collection(index)
    archived = ops.get(f"labels/{index:03}_{repeat}.json")
    work.verified_label(index, repeat, receipt, value, archived)
    model, model_sha = work.parent_model(value["root"]["parent"])
    finished = {}
    for side in ("P", "E"):
        check()
        saved, outcome = work.loaded(f"labels/{index:03}_{repeat}_{side}.json")
        ops.reserve("qualification", [index, repeat, side, "midterm-cold"])
        fresh = work.continue_compact(
            value["root"], model, side, archived["seed"], check, saved["identity"]
        )
        verified_terminal(fresh, receipt["identity"]["scene"])

        # Core frames have already been checked against their fully decoded
        # environment fingerprints. Pickle memo layout is not a state identity.
        def logical(image):
            fields = dict(image)
            fields["terminal_core"] = {
                k: v for k, v in fields["terminal_core"].items() if k != "env"
            }
            if fields["first"] is not None:
                fields["first"] = dict(fields["first"])
                fields["first"]["core"] = {
                    k: v for k, v in fields["first"]["core"].items() if k != "env"
                }
            return fingerprint(_image(fields))

        if logical(fresh) != logical(outcome):
            raise ValueError(f"Fresh continuation differs from the verified F archive: {side}")
        finished[side] = fresh["terminal_core"]["state_hash"]
    ops.put(
        Q,
        dict(
            status="PASS",
            case=[index, repeat],
            model=model_sha,
            manifest=MANIFEST,
            execution_sha=sha(PRIMARY / EXECUTION),
            terminal_hashes=finished,
        ),
    )


def status(stage: str, **fields: Any) -> None:
    row = dict(
        stage=stage,
        at=time.time(),
        dispatch_allowed=stage
        in {
            "PREPARED",
            "WAITING_FOR_RAM",
            "QUALIFICATION",
            "PRECISION_LABELS",
            "CONFIRMATION",
        },
        **fields,
    )
    ops.put("control/status.json", row)
    print(json.dumps(row), flush=True)


def gates(stage: str, indices: list[int]) -> None:
    if stage == "q_recovery":
        if indices:
            raise ValueError("Cold recovery unit has one fixed identity")
    else:
        precision.validity(stage, indices)
        q = ops.get(Q_MONITOR)
        if q["status"] != "PASS" or q["execution_sha"] != sha(PRIMARY / EXECUTION):
            raise ValueError("The new physical entrance has not passed cold recovery")
        if stage in {"fit", "q_gate", "evaluate", "score"} and ops.get(
            "labels/complete.json"
        ) != dict(roots=384, repeats=8, new_pairs=2304):
            raise ValueError("All 2,304 new labels are required before fitting")
        if (
            stage in {"evaluate", "score"}
            and ops.get("qualification/gate.json")["status"] != "PASS"
        ):
            raise ValueError("Gate predictions must qualify")
        if stage == "score" and ops.get("evaluation/complete.json")["triples"] != 576:
            raise ValueError("All 576 quads are required before scoring")


def worker(token: str, stage: str, indices: list[int]) -> None:
    if len(token) != 32 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("Invalid native unit token")
    directory = CONTROL / "units" / token
    expected = dict(
        token=token,
        stage=stage,
        indices=indices,
        execution_sha=sha(PRIMARY / EXECUTION),
        expires=SCIENCE - RECOVERY,
    )
    if (
        read(CONTROL / "tickets" / f"{token}.json") != expected
        or time.time() >= expected["expires"]
    ):
        raise ValueError("Mismatched or expired midterm work ticket")
    register(directory / "worker")
    with controller_lock(CONTROL / "worker"):
        execution(verify_sources=True)
        gates(stage, indices)
        with (directory / "claimed").open("xb") as marker:
            marker.write(token.encode("ascii"))
        for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
            os.environ[key] = "1"
        import torch

        from puerto_rico.rl.expert_pool_credit_train import Resources

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        lease = Deadline(SCIENCE - RECOVERY, MAXIMA[stage] - 30)
        resource = Resources("cpu")
        next_check = 0.0

        def check() -> None:
            nonlocal next_check
            lease.check()
            now = time.monotonic()
            if now >= next_check:
                resource.check()
                _capacity.guard()
                next_check = now + 0.25

        check()
        work = make_work()
        if stage == "q_recovery":
            qualify_cold(work, check)
        elif stage == "labels":
            work.labels(*indices, check)
        elif stage == "fit":
            work.fit8(check)
        elif stage == "q_gate":
            qualify = bind(
                selection_work,
                ops=ops,
                runner=runner,
                loaded=work.loaded,
                checkpoint=work.checkpoint,
                GATE_PATH="learning/gate8.json",
            )
            qualify.qualify_gate(check)
            work.source.gate2()
        elif stage == "evaluate":
            work.evaluate(*indices, check)
        elif stage == "score":
            from scripts.e6_advice_precision_score import score_archive

            ops.put("result.json", score_archive(runner, check))
        else:
            raise ValueError("Stage unavailable in the midterm continuation")


def dispatch(stage: str, *indices: int) -> dict[str, Any]:
    maximum = MAXIMA[stage]
    if time.time() + maximum + RECOVERY >= SCIENCE:
        raise TimeoutError("Next unit and recovery reserve do not fit")
    gates(stage, list(indices))
    token = uuid.uuid4().hex
    directory = CONTROL / "units" / token
    publish(
        CONTROL / "tickets" / f"{token}.json",
        dict(
            token=token,
            stage=stage,
            indices=list(indices),
            execution_sha=sha(PRIMARY / EXECUTION),
            expires=SCIENCE - RECOVERY,
        ),
    )
    monitor = precision.monitoring.make_monitor(ops)
    command = [str(PYTHON), "-m", MODULE, "worker", token, stage, *(str(i) for i in indices)]
    result = monitor.run(command, directory, SCIENCE - RECOVERY, maximum)
    native = read(directory / "monitor_result.json")
    checked(Path(result["directory"]) / "closed.json", result["closed_sha256"])
    if result["exit_code"] != 0 or native["status"] != "PASS" or not native["samples"]:
        raise RuntimeError(f"Native unit failed or did not close cleanly: {directory}")
    audit = monitor.audit(directory)
    proof = dict(
        status="PASS",
        token=token,
        stage=stage,
        indices=list(indices),
        execution_sha=sha(PRIMARY / EXECUTION),
        evidence=audit,
    )
    ops.put(f"control/accepted_units/{stage}_{'_'.join(map(str, indices))}.json", proof)
    return proof


def has_proof(stage: str, *indices: int) -> bool:
    path = f"control/accepted_units/{stage}_{'_'.join(map(str, indices))}.json"
    if not ops.exists(path):
        return False
    row = ops.get(path)
    if row["execution_sha"] != sha(PRIMARY / EXECUTION) or row["status"] != "PASS":
        raise ValueError("Unit receipt differs from the current execution")
    return True


def ready() -> None:
    two = []
    while time.time() + 180 + RECOVERY < SCIENCE:
        _capacity.guard()
        two.append(psutil.virtual_memory().available)
        if len(two) == 2 and min(two) >= 9 * 2**30:
            return
        two = two[-1:]
        time.sleep(30)
    raise TimeoutError("Warm-start headroom or protected time unavailable")


def science() -> None:
    inherited = inherited_tickets(read(checked(PROOF, PROOF_SHA)))
    if not ops.exists(Q_MONITOR):
        if ops.exists(Q) and not has_proof("q_recovery"):
            raise ValueError("Interrupted recovery output needs independent monitor diagnosis")
        status("QUALIFICATION", labels=len(inherited))
        proof = (
            dispatch("q_recovery")
            if not has_proof("q_recovery")
            else ops.get("control/accepted_units/q_recovery_.json")
        )
        if ops.get(Q)["status"] != "PASS":
            raise ValueError("Cold recovery did not confirm both archived continuations")
        ops.put(Q_MONITOR, proof)
    status("PRECISION_LABELS", labels=len(inherited))
    for count, (i, repeat) in enumerate(label_schedule(), 1):
        if (i, repeat) in inherited:
            continue
        pair = f"labels/{i:03}_{repeat}.json"
        if has_proof("labels", i, repeat):
            if not ops.exists(pair):
                raise ValueError("Previously admitted label receipt missing")
        else:
            if ops.exists(pair) or any(
                ops.exists(pair[:-5] + f"_{side}.json") for side in ("P", "E")
            ):
                raise ValueError("Partial or unadmitted label requires engineering diagnosis")
            dispatch("labels", i, repeat)
        if count <= 90 or count % 12 == 0:
            status("PRECISION_LABELS", labels=count, target=2304)
    ops.put("labels/complete.json", dict(roots=384, repeats=8, new_pairs=2304))
    for phase in ("fit", "q_gate"):
        if not has_proof(phase):
            dispatch(phase)
    for block in range(48):
        for parent in range(3):
            for seat in range(4):
                if not has_proof("evaluate", block, parent, seat):
                    dispatch("evaluate", block, parent, seat)
        status("CONFIRMATION", quads=(block + 1) * 12, target=576)
    ops.put("evaluation/complete.json", dict(triples=576))
    if not has_proof("score"):
        dispatch("score")
    status(ops.get("result.json")["status"], labels=2304, quads=576)


def run() -> None:
    current = current_context()
    expected = execution(verify_sources=True)["context"]
    if current["thread"] != expected["thread"] or current["model"] != expected["model"]:
        raise ValueError("Current owner does not match the prepared midterm task")
    register(CONTROL / "runner")
    with controller_lock(CONTROL):
        status("WAITING_FOR_RAM")
        try:
            ready()
            science()
        except (TimeoutError, ops.BudgetError) as error:
            status(
                "PARTIAL_DEADLINE" if isinstance(error, TimeoutError) else "PARTIAL_BUDGET",
                reason=str(error),
            )
        except Exception as error:
            status("DEPENDENCY_STOP", reason=repr(error))
            raise


def supervise() -> None:
    execution()
    with controller_lock(CONTROL / "owner"):
        bound = SCIENCE - time.time()
        if bound <= 0:
            raise TimeoutError("Scientific cutoff already passed")
        result = p2_native.run(
            [str(PYTHON), "-m", MODULE, "run"], ROOT, CONTROL / "owner", SCIENCE, bound
        )
        if result["exit_code"] != 0:
            raise RuntimeError(f"Control process exited with failure: {result['directory']}")
        ops.put(
            "control/continuation_finished.json",
            dict(
                execution_sha=sha(PRIMARY / EXECUTION),
                result=result,
                state=ops.get("control/status.json"),
                dispatch_allowed=False,
            ),
        )


def main(args: list[str]) -> None:
    if args == ["preflight"]:
        proof, frozen = historical()
        for name, digest in frozen["files"].items():
            checked(within(ROOT, name), digest)
        for root in (selection.PRIMARY, selection.BACKUP):
            checked(root / "control/seal.json", precision.SOURCE_SEAL)
            checked(root / "result.json", precision.SOURCE_RESULT)
        case = make_work().source.collection(0)[0]
        print(
            json.dumps(
                dict(
                    scope=RUN,
                    sources=len(frozen["files"]),
                    inherited=proof["qualified_pairs"],
                    source_opened=True,
                    scene=case["identity"]["scene"]["table"],
                )
            )
        )
    elif args == ["prepare"]:
        prepare()
    elif args == ["revise-owner"]:
        revise_owner()
    elif args == ["supervise"]:
        supervise()
    elif args == ["run"]:
        run()
    elif args == ["status"]:
        print(json.dumps(ops.get("control/status.json")))
    elif args[:1] == ["worker"] and len(args) >= 3:
        worker(args[1], args[2], [int(i) for i in args[3:]])
    else:
        raise SystemExit("Expected prepare, supervise, status or registered worker")


if __name__ == "__main__":
    main(sys.argv[1:])
