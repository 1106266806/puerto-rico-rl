"""Frozen native runner for a paired, at-most-one E6 intervention."""

from __future__ import annotations

import itertools
import os
import sys
import time
from typing import Any

from experiment_ops.core import Deadline, checked, read
from experiment_ops.native import controller_lock, register

from puerto_rico.rl import generalist_spec as spec
from scripts import e6_coverage_ops as capacity
from scripts import e6_teaching_control as baseline
from scripts import e6_teaching_ops as base_ops
from scripts import e6_teaching_transfer as transfer
from scripts import generalist_monitor, generalist_ops
from scripts.critic_binding import adapted, bind
from scripts.e6_entry_control import seal as prior_seal
from scripts.p2_diag_monitor import Journal as NativeJournal

TASK = "E6_ONE_INTERVENTION_DEV_01"
CONTROL = base_ops.CONTROL.with_name(TASK.lower())
PRIMARY, BACKUP = base_ops.PRIMARY.with_name(TASK), base_ops.BACKUP.with_name(TASK)
AUTH = "prompts/prompt184_E6_ONE_INTERVENTION_DEV_EXECUTION.md"
SPEC = "docs/e6-one-intervention-protocol.md"
BRIDGE_SEAL = "f6e946d30d1f7e963acb7b48e4133e94ffcf7f3749f4ab94f13160d1f8d78992"
TABLES = ("D2", "D8")
BLOCKS, PARENTS, SEATS = 36, 3, 4
PAIRS = len(TABLES) * BLOCKS * PARENTS * SEATS
CAPS = dict(dev=1792, qualification=16, train=0, test=0)
MAXIMA = dict(safety=60, q_base=300, q_pair=420, paired=600, score=420)
SCIENCE, RECOVERY = base_ops.CUTS["07:30"], 120
WORKER_LOCK = CONTROL / "worker"
QUAL = "qualification/result.json"

_capacity = bind(
    capacity,
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    CONTROL=CONTROL,
    CUTS=base_ops.CUTS,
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
    base_ops,
    TASK=TASK,
    MODULE="scripts.e6_one_intervention",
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
)


def scene(table, i, seat, scope="dev"):
    choices = spec.combinations(table)
    index = i % len(choices)
    permutation = sorted(set(itertools.permutations(choices[index])))
    cycle = i // len(choices)
    # Each D8 combination gets two opposed rotations. The D2 singleton rotates evenly.
    j = (index + cycle * (3 if table == "D8" else 1)) % len(permutation)
    return dict(
        table=table,
        episode=4 * i + seat,
        seat=seat,
        opponents=list(permutation[j]),
        seed=ops.seed("game", scope, table, i),
        stream=f"{TASK}/{scope}/{table}",
        focal_seed=ops.seed("focal", scope, table, i, seat),
        teacher_seed=ops.seed("teacher", scope, table, i, seat),
    )


def inherited_games():
    rows: list[int] = []
    for task, name, keys in (
        (transfer.G1, "guidance/scenes.json", ("scenes",)),
        (transfer.TEACH, "control/plan.json", ("collection", "q_collection", "scenarios")),
    ):
        catalog = transfer.inventory(task)
        old = read(transfer.source_file(task, name, catalog[name]))
        for key in keys:
            rows.extend(x["seed"] for x in old[key])
    return set(rows)


def plan():
    dev = [[scene(table, i, s) for s in range(SEATS)] for table in TABLES for i in range(BLOCKS)]
    qualification = [
        dict(scene=scene(table, block, seat, "Q"), parent=p)
        for table, block, seat, p in (
            ("D2", 0, 0, 0),
            ("D8", 0, 1, 1),
            ("D2", 1, 2, 2),
            ("D8", 1, 3, 2),
        )
    ]
    rows = [r for block in dev for r in block] + [x["scene"] for x in qualification]
    game = {r["seed"] for r in rows}
    focal = {r["focal_seed"] for r in rows}
    teacher = {r["teacher_seed"] for r in rows}
    if (
        len(game) != 2 * BLOCKS + 4
        or len(focal) != len(rows)
        or len(teacher) != len(rows)
        or len(game | focal | teacher) != len(game) + len(focal) + len(teacher)
        or game & inherited_games()
        or min(game) <= 2**31
    ):
        raise ValueError("Fresh scene or action random stream collision")
    return dict(dev=dev, qualification=qualification, bootstrap=ops.seed("bootstrap"), pairs=PAIRS)


def provenance():
    seal = read(transfer.source_file(transfer.TASK, "control/seal.json", BRIDGE_SEAL))
    if seal["status"] != "TRANSFER_DIAGNOSTIC_COMPLETE" or seal["dispatch_allowed"] is not False:
        raise ValueError("Parent diagnostic is not the expected sealed result")
    lineage = base_ops.provenance()
    from scripts import e6_student_rev02_ops as assets

    refs = {}
    for row in lineage["input_inventory"]["parents"]:
        path = f"inputs/{row['name']}.pkl.gz"
        refs[row["name"]] = dict(path=str(assets.BACKUP / path), sha256=row["sha256"], kind="A")
    return dict(inherited=lineage, bridge=BRIDGE_SEAL, parents=refs)


def evidence():
    name = "control/provenance.json"
    digest = ops.get("control/manifest.json")["provenance_sha"]
    for root in (PRIMARY, BACKUP):
        checked(root / name, digest)
    return ops.get(name)


_source_manifest = ops.source_manifest


def source_manifest():
    freeze = _source_manifest()
    if not {
        "scripts/e6_one_intervention.py",
        "scripts/e6_one_intervention_work.py",
        "scripts/e6_one_intervention_score.py",
    }.issubset(freeze["files"]):
        raise ValueError("Intervention runner is not fully committed")
    return freeze


ops.plan, ops.provenance, ops.source_manifest = plan, provenance, source_manifest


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
    bounds = {
        "safety": (),
        "q_base": (range(4),),
        "q_pair": (range(4),),
        "paired": (range(2 * BLOCKS), range(PARENTS)),
        "score": (),
    }
    if (
        stage not in bounds
        or len(indices) != len(bounds[stage])
        or any(
            type(i) is not int or i not in bound
            for i, bound in zip(indices, bounds[stage], strict=True)
        )
    ):
        raise ValueError("Unregistered one-intervention unit")


def pair_path(block, p, seat):
    return f"pairs/{block:02}/P{p}_{seat}.json"


def gates(stage, indices):
    if stage != "safety" and ops.get("qualification/native.json")["status"] != "PASS":
        raise ValueError("Native safety qualification required")
    if stage == "q_pair" and not ops.exists(f"qualification/{indices[0]}_P.json"):
        raise ValueError("Cold qualification requires a committed baseline")
    if stage in {"paired", "score"}:
        q = ops.get(QUAL)
        if q["status"] != "PASS" or q["manifest"] != ops.authority_sha("manifest"):
            raise ValueError("Both table interfaces must qualify")
    if stage == "score" and ops.get("pairs/complete.json")["pairs"] != PAIRS:
        raise ValueError("Whole-game inference requires every registered seat")


def worker(token, stage, indices):
    validity(stage, indices)
    if len(token) != 32 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("Invalid intervention ticket")
    root = CONTROL / "units" / token
    expected = dict(
        token=token,
        stage=stage,
        indices=indices,
        directory=str(root),
        manifest=ops.authority_sha("manifest"),
        expires=SCIENCE - RECOVERY,
    )
    if (
        read(CONTROL / "tickets" / f"{token}.json") != expected
        or time.time() >= expected["expires"]
    ):
        raise ValueError("Intervention ticket differs or expired")
    register(root / "worker")
    with controller_lock(WORKER_LOCK):
        ops.admit(sources=True)
        gates(stage, indices)
        with (root / "claimed").open("xb") as marker:
            marker.write(token.encode("ascii"))
            marker.flush()
            os.fsync(marker.fileno())
        if stage == "safety":
            ops.put("qualification/native.json", dict(status="PASS", token=token))
            return
        import torch

        from puerto_rico.rl.expert_pool_credit_train import Resources
        from scripts import e6_one_intervention_work as work

        torch.set_num_threads(1)
        lease, resource = Deadline(SCIENCE - RECOVERY, MAXIMA[stage] - 30), Resources("cpu")
        next_check = 0.0

        def check():
            nonlocal next_check
            lease.check()
            now = time.monotonic()
            if now >= next_check:
                resource.check()
                ops.guard()
                next_check = now + 0.25

        try:
            check()
            if stage in {"q_base", "q_pair"}:
                work.qualify(indices[0], stage, check)
            elif stage == "paired":
                work.paired(indices[0], indices[1], check)
            else:
                from scripts.e6_one_intervention_score import score

                score(check)
        except Exception as error:
            ops.put(
                f"control/faults/{token}.json",
                dict(
                    phase=stage,
                    indices=indices,
                    type=type(error).__name__,
                    error=repr(error),
                ),
            )
            raise


def qualify():
    if ops.exists(QUAL):
        return
    control.status("QUALIFICATION")
    if not ops.exists("qualification/native.json"):
        control.dispatch("safety")
    proofs: list[dict[str, Any]] = []
    for i in range(4):
        if i >= 2 and any(x["triggered"] for x in proofs):
            break
        if not ops.exists(f"qualification/{i}_P.json"):
            control.dispatch("q_base", i)
        name = f"qualification/{i}_paired.json"
        if not ops.exists(name):
            control.dispatch("q_pair", i)
        proofs.append(ops.get(name))
    if (
        {q["scene"]["table"] for q in proofs} != set(TABLES)
        or not any(q["triggered"] for q in proofs)
        or any(q["observer_exact"] is not True for q in proofs)
    ):
        raise ValueError("Qualification did not exercise the intervention and both tables")
    ops.put(
        QUAL,
        dict(
            status="PASS",
            manifest=ops.authority_sha("manifest"),
            cases=len(proofs),
            cases_triggered=sum(x["triggered"] for x in proofs),
        ),
    )


def science():
    qualify()
    control.status("WHOLE_GAMES", pairs=0, target=PAIRS)
    for b in range(2 * BLOCKS):
        for p in range(PARENTS):
            if not all(ops.exists(pair_path(b, p, s)) for s in range(SEATS)):
                control.dispatch("paired", b, p)
        if (b + 1) % 4 == 0:
            control.status("WHOLE_GAMES", pairs=(b + 1) * PARENTS * SEATS, target=PAIRS)
    ops.put("pairs/complete.json", dict(pairs=PAIRS))
    if not ops.exists("result.json"):
        control.dispatch("score")
    row = ops.get("result.json")
    control.status(row["status"], False, pairs=PAIRS, gates=row["gates"])


control = bind(
    baseline,
    ops=ops,
    MAXIMA=MAXIMA,
    WORKER_LOCK=WORKER_LOCK,
    validity=validity,
    gates=gates,
    science=science,
    worker=worker,
    monitor=bind(generalist_monitor, ops=ops, Journal=Journal),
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
    sys.modules.setdefault("scripts.e6_one_intervention", sys.modules[__name__])
    mode, *args = sys.argv[1:]
    if mode == "worker" and len(args) >= 2:
        worker(args[0], args[1], [int(i) for i in args[2:]])
    elif mode == "prepare" and not args:
        ops.prepare()
    elif not args and mode in {"run", "supervise", "seal", "witness", "finalize"}:
        getattr(control, mode)()
    else:
        raise SystemExit("Invalid one-intervention command")
