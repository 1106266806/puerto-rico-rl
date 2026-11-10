"""Native controller for the finite-teaching revision using sealed trajectories."""

from __future__ import annotations

import json
import os
import sys
import time

from experiment_ops.core import checked, sha
from experiment_ops.native import verify_exit

from scripts import e6_coverage_ops as capacity
from scripts import e6_teaching_control as original_control
from scripts import e6_teaching_ops as parent
from scripts import generalist_monitor, generalist_ops
from scripts.critic_binding import adapted, bind
from scripts.e6_entry_control import seal as prior_seal
from scripts.p2_diag_monitor import Journal as NativeJournal

TASK = "E6_LIMITED_TEACHING_02"
CONTROL = parent.CONTROL.with_name(TASK.lower())
PRIMARY, BACKUP = parent.PRIMARY.with_name(TASK), parent.BACKUP.with_name(TASK)
AUTH = "prompts/prompt182_E6_LIMITED_TEACHING_COVERAGE_REVISION.md"
SPEC = "docs/e6-limited-teaching-coverage-revision-proposal.md"
PARENT_SEAL = "b8fc38c5022b4a54575f7498a6dbf29347efd4956b8d540384aa96c8ec171345"
PARENT_QUAL = "1697b716574958c88289ebeccef438a54f8496baca7b7cfb442272de0d551ca2"
CAPS = dict(collect=0, train=1650, dev=2928, q_collect=0, q_resume=0, q_train=24, q_dev=0)
MAXIMA = {
    k: original_control.MAXIMA[k] for k in ("safety", "select", "q-learn", "train", "dev", "score")
}
QUAL = "qualification/result.json"
WORKER_LOCK = CONTROL / "worker"

_capacity = bind(
    capacity,
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    CONTROL=CONTROL,
    CUTS=parent.CUTS,
    _sizes=[],
    _disk_checked=0.0,
)
_storage = bind(
    generalist_ops,
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    CONTROL=CONTROL,
    guard=_capacity.guard,
    check_capacity=_capacity.check_capacity,
)
_storage.authority_path.__defaults__ = (PRIMARY,)
_storage.put = adapted(
    generalist_ops.put,
    vars(_storage),
    [
        (
            "    for root in (PRIMARY, BACKUP):",
            "    check_capacity(len(raw))\n    for root in (PRIMARY, BACKUP):",
        )
    ],
)
ops = bind(
    parent,
    TASK=TASK,
    MODULE="scripts.e6_teaching_revision",
    CONTROL=CONTROL,
    OWNER=CONTROL.with_name(CONTROL.name + "_owner"),
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    AUTH=AUTH,
    SPEC=SPEC,
    CAPS=CAPS,
    guard=_capacity.guard,
    check_capacity=_capacity.check_capacity,
    get=_storage.get,
    put=_storage.put,
    save=_storage.save,
    load=_storage.load,
    authority_sha=_storage.authority_sha,
    dev_scene=parent.dev_scene,
)


def inherited_plan():
    schedule = parent.schedule()
    if (
        len(schedule["collection"]) != 384
        or len(schedule["scenarios"]) != 480
        or len(schedule["dev"]) != 180
        or parent.budget_used("dev")
        or parent.budget_used("train")
    ):
        raise ValueError("Reused scenario schedule differs or has exposed formal outcomes")
    return schedule | dict(
        caps=CAPS, stage_logical=dict(collect=0, reused=384, train=1500, dev=2880)
    )


def inherited_evidence():
    for root in (parent.PRIMARY, parent.BACKUP):
        checked(root / "control/seal.json", PARENT_SEAL)
        checked(root / "qualification/result.json", PARENT_QUAL)
    sealed = parent.get("control/seal.json")
    if sealed["status"] != "DATA_COVERAGE_INSUFFICIENT" or sealed["dispatch_allowed"] is not False:
        raise ValueError("Parent teaching experiment is not the expected closed task")
    rows = json.loads(
        checked(parent.BACKUP / "control/inventory.json", sealed["inventory_sha256"]).read_bytes()
    )
    checked(parent.PRIMARY / "control/inventory.json", sealed["inventory_sha256"])
    membership = {}
    for row in rows:
        name, digest = row["path"], row["sha256"]
        p, f = (checked(root / name, digest) for root in (parent.PRIMARY, parent.BACKUP))
        if name in membership or os.path.samestat(p.stat(), f.stat()):
            raise ValueError("Parent inventory is not unique and independently backed up")
        membership[name] = digest
    parent.check_sources()
    locks = [
        dict(path=str(p), sha256=sha(p))
        for root in (parent.CONTROL, parent.OWNER)
        for p in root.rglob("controller.lock")
    ]
    exit_proof = verify_exit([parent.CONTROL, parent.OWNER], locks)
    if (
        exit_proof["status"] != "PASS"
        or parent.get("qualification/result.json")["status"] != "PASS"
    ):
        raise ValueError("Parent completion evidence failed")
    return dict(
        parent_task=parent.TASK,
        seal=PARENT_SEAL,
        inventory=sealed["inventory_sha256"],
        inherited_inputs=parent.provenance(),
        qualification=PARENT_QUAL,
        parent_exit=exit_proof,
        membership=membership,
        inherited_attempts={k: parent.budget_used(k) for k in parent.CAPS},
    )


def read_evidence():
    expected = ops.get("control/manifest.json")["provenance_sha"]
    for root in (PRIMARY, BACKUP):
        checked(root / "control/provenance.json", expected)
    return ops.get("control/provenance.json")


_source_manifest = ops.source_manifest


def source_manifest():
    freeze = _source_manifest()
    for name in ("scripts/e6_teaching_revision.py", "scripts/e6_teaching_revision_work.py"):
        if name not in freeze["files"]:
            raise ValueError(f"Uncommitted revision source: {name}")
    return freeze


ops.plan = inherited_plan
ops.provenance = inherited_evidence
ops.source_manifest = source_manifest


class Journal(generalist_monitor.Journal):
    next_size_check = 0.0

    def append(self, rss, free):
        ops.guard()
        now = time.monotonic()
        if now >= self.next_size_check:
            ops.check_capacity(refresh=True)
            self.next_size_check = now + 30
        NativeJournal.append(self, rss, free)
        if rss > 6 * 2**30 or free < 6 * 2**30:
            self.flush()


def validity(stage, indices):
    if stage not in MAXIMA:
        raise ValueError("Unregistered revision stage")
    original_control.validity(stage, indices)


def gates(stage, _indices):
    if stage == "safety":
        return
    if ops.get("qualification/native.json")["status"] != "PASS":
        raise ValueError("Native safety qualification required")
    if stage in {"select", "q-learn"}:
        if stage == "q-learn" and any(
            ops.get(ops.dataset_path(p))["status"] != "PASS" for p in range(3)
        ):
            raise ValueError("Qualification requires three admitted datasets")
        return
    q = ops.get(QUAL)
    if q["status"] != "PASS" or q["manifest"] != ops.authority_sha("manifest"):
        raise ValueError("Sampler recovery qualification required")
    if ops.get("datasets/complete.json")["status"] != "PASS":
        raise ValueError("All teacher datasets must qualify")
    if stage == "train" and ops.CAPS["train"] - ops.budget_used("train") < 50:
        raise ops.BudgetError("The next learner block cannot fit the remaining attempts")
    if stage in {"dev", "score"} and ops.get("learning/complete.json")["updates"] != 1500:
        raise ValueError("Three exact 500-update checkpoints required")
    if stage == "score" and ops.get("dev/complete.json")["games"] != 2880:
        raise ValueError("Complete DEV required for scoring")


def worker_api():
    from scripts import e6_teaching_revision_work as work

    return work


def score(check):
    from scripts import e6_teaching_score

    # Preserve the preregistered bootstrap stream along with DEV scenario seeds.
    inference = bind(e6_teaching_score, ops=bind(ops, seed=parent.seed))
    inference.score(check)


def science():
    control.status("DERIVING_DATASETS", reused_games=384)
    if not ops.exists("qualification/native.json"):
        control.dispatch("safety")
    for p in range(3):
        if not ops.exists(ops.dataset_path(p)):
            control.dispatch("select", p)
    data = [ops.get(ops.dataset_path(p)) for p in range(3)]
    if any(row["status"] != "PASS" for row in data):
        control.status("DATA_COVERAGE_INSUFFICIENT", False, games=384, updates=0, parents=data)
        return
    ops.put(
        "datasets/complete.json",
        dict(status="PASS", labels=12288, parents=[row["sha256"] for row in data]),
    )
    control.status("QUALIFICATION", labels=12288)
    if not ops.exists(QUAL):
        control.dispatch("q-learn")
    for start in range(0, 500, 50):
        for p in range(3):
            if not ops.exists(ops.train_path(p, start + 50)):
                control.dispatch("train", p, start)
        control.status("LEARNING", updates=3 * (start + 50), target=1500)
    ops.put("learning/complete.json", dict(updates=1500, semantic_draws=96000))
    for index, key in enumerate(ops.dev_schedule()):
        mode, table, start, p, taught = key
        if not all(
            ops.exists(ops.dev_path(mode, table, i, p, taught))
            for i in range(start, start + ops.EVAL_BLOCK)
        ):
            control.dispatch("dev", index)
        if (index + 1) % 6 == 0:
            control.status("DEV", games=(index + 1) * 16, target=2880)
    ops.put("dev/complete.json", dict(games=2880))
    if not ops.exists("dev/result.json"):
        control.dispatch("score")
    result = ops.get("dev/result.json")
    control.status(result["status"], False, games=2880, updates=1500, gates=result["gates"])


control = bind(
    original_control,
    ops=ops,
    MAXIMA=MAXIMA,
    WORKER_LOCK=WORKER_LOCK,
    validity=validity,
    gates=gates,
    science=science,
    worker_api=worker_api,
    score=score,
    monitor=bind(generalist_monitor, ops=ops, Journal=Journal),
)
control.worker = adapted(
    original_control.worker,
    vars(control),
    [
        ("from scripts import e6_teaching_work as work", "work = worker_api()"),
        ("                from scripts.e6_teaching_score import score\n\n", ""),
    ],
)
control.seal = adapted(
    prior_seal,
    {**prior_seal.__globals__, "ops": ops, "WORKER_LOCK": WORKER_LOCK},
    [
        ("for path in p_paths:", "for path in p_paths:\n            ops.guard()"),
        (
            'if path.is_file() and path.name != "controller.lock":',
            'if path.is_file() and path.name != "controller.lock":'
            "\n                    ops.guard()",
        ),
    ],
)


if __name__ == "__main__":
    sys.modules.setdefault("scripts.e6_teaching_revision", sys.modules[__name__])
    mode, *args = sys.argv[1:]
    if mode == "worker" and len(args) >= 2:
        control.worker(args[0], args[1], [int(i) for i in args[2:]])
    elif not args and mode in {"prepare", "run", "supervise", "seal", "witness", "finalize"}:
        commands = {
            key: getattr(control, key)
            for key in ("run", "supervise", "seal", "witness", "finalize")
        }
        commands["prepare"] = ops.prepare
        commands[mode]()
    else:
        raise SystemExit("Invalid teaching revision command")
