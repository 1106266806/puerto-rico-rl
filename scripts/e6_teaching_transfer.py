"""Run the fixed 3x2 transfer diagnostic through the native teaching supervisor."""

from __future__ import annotations

import json
import os
import sys
import time

from experiment_ops.core import Deadline, checked, read, sha, within
from experiment_ops.native import controller_lock, register

from scripts import e6_coverage_ops as capacity
from scripts import e6_teaching_control as baseline
from scripts import e6_teaching_ops as base_ops
from scripts import generalist_monitor, generalist_ops
from scripts.critic_binding import adapted, bind
from scripts.e6_entry_control import seal as prior_seal
from scripts.p2_diag_monitor import Journal as NativeJournal

TASK = "E6_TEACHING_TRANSFER_01"
CONTROL = base_ops.CONTROL.with_name(TASK.lower())
PRIMARY, BACKUP = base_ops.PRIMARY.with_name(TASK), base_ops.BACKUP.with_name(TASK)
AUTH = "prompts/prompt183_E6_TEACHING_TRANSFER_BRIDGE_EXECUTION.md"
SPEC = "docs/e6-teaching-transfer-bridge.md"
G1 = "E6_GUIDANCE_COVERAGE_VALUE_02_NOON_20261110"
TEACH = "E6_LIMITED_TEACHING_02"
SEALS = {
    G1: "4e8f3728cc593f83b261c34ed30b1ea10bcb3312302e6558c73b6c53724ecd78",
    TEACH: "f5c151a61bfef07eac8654abebd9934c2696d4d7056e580419138b3c82b209d7",
}
SELECT = "guidance/selection.json"
HISTORY = "control/repairs/root_history_prefix.json"
QUAL = "qualification/transfer.json"
FROZEN = "roots/complete.json"
CAPS = dict(root_probe=108, continuation=1584, qualification=16, train=0, collect=0, test=0)
MAXIMA = dict(safety=60, root=420, qual=900, paired=420, score=420)
SCIENCE, RECOVERY = base_ops.CUTS["07:30"], 120
WORKER_LOCK = CONTROL / "worker"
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
    MODULE="scripts.e6_teaching_transfer",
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


def source_file(task, name, digest):
    p, f = (checked(within(root.parent / task, name), digest) for root in (PRIMARY, BACKUP))
    if os.path.samestat(p.stat(), f.stat()):
        raise ValueError("Inherited storage replicas alias")
    return f


def inventory(task):
    seal = read(source_file(task, "control/seal.json", SEALS[task]))
    if seal["dispatch_allowed"] is not False:
        raise ValueError("Transfer input is not a sealed experiment")
    rows = json.loads(
        source_file(task, "control/inventory.json", seal["inventory_sha256"]).read_bytes()
    )
    catalog = {r["path"]: r["sha256"] for r in rows}
    if len(rows) != len(catalog):
        raise ValueError("Duplicate source inventory entry")
    return catalog


def inherited_plan():
    g1 = inventory(G1)
    teach = inventory(TEACH)
    selection = read(source_file(G1, SELECT, g1[SELECT]))
    result = read(source_file(G1, "guidance/result.json", g1["guidance/result.json"]))
    if result["status"] != "G1_ADMITTED" or len(selection["roots"]) != 96:
        raise ValueError("The complete 96-root G1 result is required")
    outcome = read(source_file(TEACH, "dev/result.json", teach["dev/result.json"]))
    if outcome["status"] != "TEACHING_NOT_ADMITTED" or outcome["games"] != 2880:
        raise ValueError("The exact independent teaching result is required")
    trained = read(source_file(TEACH, "control/plan.json", teach["control/plan.json"]))
    seen_seeds = {s["seed"] for s in trained["collection"] + trained["q_collection"]}
    roots = selection["roots"]
    if len({x["uid"] for x in roots}) != 96 or selection["outcome_fields_read"] is not False:
        raise ValueError("Duplicate or outcome-dependent G1 root selection")
    g1_scenes = read(source_file(G1, "guidance/scenes.json", g1["guidance/scenes.json"]))["scenes"]
    if any(g1_scenes[r["game"]]["seed"] in seen_seeds for r in roots):
        raise ValueError("G1 diagnostic roots overlap teaching episodes")
    qualification = [
        dict(
            root=next(i for i, x in enumerate(roots) if x["kind"] == kind),
            arm=arm,
            seed=ops.seed("Q", kind, arm),
        )
        for kind in ("choose_role", "colonist_allocation")
        for arm in ("SP", "ES")
    ]
    seeds = [r["seed"] for r in selection["pair_seeds"]]
    if len(set(seeds)) != 384 or set(seeds) & {q["seed"] for q in qualification}:
        raise ValueError("Invalid continuation random streams")
    return dict(
        roots=roots, seeds=seeds, qualification=qualification, bootstrap=ops.seed("bootstrap")
    )


def inherited_evidence():
    prior = base_ops.provenance()
    g1, teach = inventory(G1), inventory(TEACH)
    sel = read(source_file(G1, SELECT, g1[SELECT]))
    used = {SELECT, HISTORY, "guidance/result.json"}
    for r in sel["roots"]:
        payload = r["payload"]
        if g1[payload] != r["sha256"]:
            raise ValueError("Selected root no longer matches the sealed payload")
        used.add(payload)
        used.add(f"guidance/collection/attempt00/{r['game']:04}.json")
    for i in range(96):
        for rep in range(4):
            prefix = f"guidance/paired/{i:02}_{rep}"
            used.add(prefix + ".json")
            for arm in ("P", "E"):
                name = f"{prefix}_{arm}.json"
                row = read(source_file(G1, name, g1[name]))
                if g1[row["payload"]] != row["sha256"]:
                    raise ValueError("Inherited G1 continuation payload mismatch")
                used.update((name, row["payload"]))
    endpoints = {"control/plan.json", "dev/result.json", "learning/complete.json"}
    for p in range(3):
        name = ops.train_path(p, 500)
        receipt = read(source_file(TEACH, name, teach[name]))
        if receipt["update"] != 500 or receipt["status"] != "PASS":
            raise ValueError("Unqualified teaching endpoint")
        if teach[receipt["payload"]] != receipt["sha256"]:
            raise ValueError("Teaching weights differ from sealed membership")
        endpoints.update((name, receipt["payload"]))
    catalog = {
        G1: {name: g1[name] for name in sorted(used)},
        TEACH: {name: teach[name] for name in sorted(endpoints)},
    }
    for task, rows in catalog.items():
        for name, digest in rows.items():
            source_file(task, name, digest)
    return dict(catalog=catalog, source_seals=SEALS, input_lineage=prior)


def evidence():
    digest = ops.get("control/manifest.json")["provenance_sha"]
    for root in (PRIMARY, BACKUP):
        checked(root / "control/provenance.json", digest)
    return ops.get("control/provenance.json")["catalog"]


_source_manifest = ops.source_manifest


def source_manifest():
    freeze = _source_manifest()
    if not {
        "scripts/e6_teaching_transfer.py",
        "scripts/e6_teaching_transfer_work.py",
        "scripts/e6_teaching_transfer_score.py",
    }.issubset(freeze["files"]):
        raise ValueError("Transfer execution sources are not committed")
    return freeze


ops.plan, ops.provenance, ops.source_manifest = inherited_plan, inherited_evidence, source_manifest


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
    bounds = dict(
        safety=(), root=(range(0, 96, 4),), qual=(), paired=(range(96), range(4)), score=()
    )
    if (
        stage not in bounds
        or len(indices) != len(bounds[stage])
        or any(
            type(i) is not int or i not in bound
            for i, bound in zip(indices, bounds[stage], strict=True)
        )
    ):
        raise ValueError("Unregistered transfer unit")


def gates(stage, _indices):
    if stage != "safety" and ops.get("qualification/native.json")["status"] != "PASS":
        raise ValueError("Native safety qualification required")
    if stage in {"qual", "paired", "score"}:
        if ops.get(FROZEN)["roots"] != 96:
            raise ValueError("All 96 focal root actions must be frozen")
    if stage in {"paired", "score"}:
        q = ops.get(QUAL)
        if q["status"] != "PASS" or q["manifest"] != ops.authority_sha("manifest"):
            raise ValueError("Real F cold recovery qualification required")
    if stage == "score" and ops.get("pairs/complete.json")["pairs"] != 384:
        raise ValueError("Transfer scoring requires all matched root/repeat cells")


def worker(token, stage, indices):
    validity(stage, indices)
    if len(token) != 32 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("Invalid transfer ticket")
    root = CONTROL / "units" / token
    ticket = dict(
        token=token,
        stage=stage,
        indices=indices,
        directory=str(root),
        manifest=ops.authority_sha("manifest"),
        expires=SCIENCE - RECOVERY,
    )
    if read(CONTROL / "tickets" / f"{token}.json") != ticket or time.time() >= ticket["expires"]:
        raise ValueError("Transfer ticket differs or expired")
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
        from scripts import e6_teaching_transfer_work as work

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
            if stage == "root":
                work.roots(indices[0], check)
            elif stage == "qual":
                work.qualify(check)
            elif stage == "paired":
                work.paired(indices[0], indices[1], check)
            elif stage == "score":
                from scripts.e6_teaching_transfer_score import score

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


def root_name(i):
    return f"roots/{i:02}.json"


def pair_name(i, rep):
    return f"pairs/{i:02}_{rep}.json"


def science():
    if not ops.exists("qualification/native.json"):
        control.dispatch("safety")
    control.status("ROOT_ACTIONS", target=96)
    for i in range(0, 96, 4):
        if not all(ops.exists(root_name(j)) for j in range(i, i + 4)):
            control.dispatch("root", i)
    root_sha = [sha(ops.BACKUP / root_name(i)) for i in range(96)]
    ops.put(FROZEN, dict(roots=96, receipts=root_sha))
    control.status("QUALIFICATION", roots=96)
    if not ops.exists(QUAL):
        control.dispatch("qual")
    for i in range(96):
        for rep in range(4):
            if not ops.exists(pair_name(i, rep)):
                control.dispatch("paired", i, rep)
        if (i + 1) % 4 == 0:
            control.status("PAIRED_CONTINUATIONS", pairs=(i + 1) * 4, target=384)
    ops.put("pairs/complete.json", dict(pairs=384))
    if not ops.exists("result.json"):
        control.dispatch("score")
    result = ops.get("result.json")
    control.status(result["status"], False, pairs=384, primary=result["primary"])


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
    sys.modules.setdefault("scripts.e6_teaching_transfer", sys.modules[__name__])
    mode, *args = sys.argv[1:]
    if mode == "worker" and len(args) >= 2:
        worker(args[0], args[1], [int(i) for i in args[2:]])
    elif mode == "prepare" and not args:
        ops.prepare()
    elif not args and mode in {"run", "supervise", "seal", "witness", "finalize"}:
        getattr(control, mode)()
    else:
        raise SystemExit("Invalid transfer command")
