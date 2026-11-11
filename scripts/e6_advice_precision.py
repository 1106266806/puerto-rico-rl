"""Prospective fixed-root two-versus-eight label precision experiment."""

from __future__ import annotations

import os
import sys
import time
from typing import Any

from experiment_ops.core import Deadline, checked, read, sha
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import e6_advice_selection as source
from scripts import e6_advice_selection_monitor as monitoring
from scripts import e6_coverage_ops as capacity
from scripts import e6_teaching_control as baseline
from scripts import e6_teaching_ops as base_ops
from scripts import generalist_ops
from scripts.critic_binding import adapted, bind
from scripts.e6_entry_control import seal as prior_seal

TASK = "E6_ADVICE_LABEL_PRECISION_01"
CONTROL = source.CONTROL.with_name(TASK.lower())
PRIMARY, BACKUP = source.PRIMARY.with_name(TASK), source.BACKUP.with_name(TASK)
AUTH = "prompts/prompt188_E6_ADVICE_LABEL_PRECISION_EXECUTION.md"
SPEC = "docs/e6-advice-label-precision-protocol.md"
TABLES = source.TABLES
BLOCKS, PARENTS, SEATS, COLLECTION, REPEATS, TRIPLES = 12, 3, 4, 384, 8, 576
SCIENCE, RECOVERY = source.SCIENCE, 120
WORKER_LOCK = CONTROL / "worker"
QUAL = "qualification/result.json"
CAPS = dict(continuation=4800, evaluation=2368, qualification=64, fit=2, test=0)
MAXIMA = dict(
    safety=60,
    q_live=420,
    q_cold=600,
    q_compact=420,
    labels=180,
    fit=600,
    q_gate=120,
    evaluate=300,
    score=420,
)
SOURCE_SEAL = "14e9328a331dcdd1c7f360bc64e3b30896361c094a3427dd66acf670a9571808"
SOURCE_RESULT = "92c2a55de7471693eff485b0351cbbb542caeb46d36a60d5744d284c83ad4243"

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
    MODULE="scripts.e6_advice_precision",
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


def scene(scope: str, table: str, block: int, seat: int) -> dict[str, Any]:
    result: dict[str, Any] = bind(source, TASK=TASK, ops=ops).scene(scope, table, block, seat)
    return result


def plan() -> dict[str, Any]:
    evaluation: list[list[dict[str, Any]]] = [
        [scene("confirmation", t, b, s) for s in range(4)] for t in TABLES for b in range(BLOCKS)
    ]
    qualification: list[dict[str, Any]] = [
        dict(scene=scene("Q", t, 0, i % 4), parent=i % 3) for i, t in enumerate(TABLES)
    ]
    labels: dict[tuple[Any, ...], int] = {}
    rows: list[dict[str, Any]] = [r for block in evaluation for r in block] + [
        r["scene"] for r in qualification
    ]
    for row in rows:
        scope = row["stream"].split("/")[1]
        table, block, seat = row["table"], row["episode"] // 4, row["seat"]
        for key in ("game", "focal", "teacher"):
            label = (key, scope, table, block) + (() if key == "game" else (seat,))
            labels[label] = ops.seed(*label)
        for other in ((seat + offset) % 4 for offset in range(1, 4)):
            label = ("opponent", row["stream"], table, row["episode"], other)
            labels[label] = ops.seed(*label)
    for index in range(COLLECTION):
        for repeat in range(2, REPEATS):
            label = ("continuation", index, repeat)
            labels[label] = ops.seed(*label)
    for i in range(4):
        labels[("Q-continuation", i)] = ops.seed("Q-continuation", i)
    for key in ("bootstrap", "diagnostic-bootstrap"):
        labels[(key,)] = ops.seed(key)
    old = source.ops.schedule()
    old_seeds = {row["seed"] for row in old["seed_table"]}
    values = list(labels.values())
    new_games = {row["seed"] for row in rows}
    if (
        len(values) != len(set(values))
        or set(values) & old_seeds
        or new_games & source.inherited_games()
    ):
        raise ValueError("Precision random domains collide with source or each other")
    return dict(
        evaluation=evaluation,
        qualification=qualification,
        triples=TRIPLES,
        roots=384,
        repeats=8,
        inherited_repeats=[0, 1],
        new_repeats=list(range(2, 8)),
        seed_table=[dict(labels=list(k), seed=v) for k, v in labels.items()],
        bootstrap=ops.seed("bootstrap"),
        diagnostic_bootstrap=ops.seed("diagnostic-bootstrap"),
        source_manifest=source.ops.authority_sha("manifest"),
    )


def provenance() -> dict[str, Any]:
    for root in (source.PRIMARY, source.BACKUP):
        checked(root / "control/seal.json", SOURCE_SEAL)
        checked(root / "result.json", SOURCE_RESULT)
    if source.ops.get("control/seal.json")["dispatch_allowed"] is not False:
        raise ValueError("Source selection scope must be sealed")
    scopes = [source.CONTROL, source.ops.OWNER]
    locks = [
        dict(path=str(p), sha256=sha(p)) for root in scopes for p in root.rglob("controller.lock")
    ]
    closed = verify_exit(scopes, locks)
    if closed["status"] != "PASS":
        raise ValueError("Source selection scope remains live")
    proofs = {}
    for suffix in ("statistics_audit", "seal_audit"):
        path = ops.ROOT / f"runs/engineering_validation/e6_public_advice_selection_01_{suffix}.json"
        value = read(path)
        if value.get("status", value.get("mathematical_status")) != "PASS":
            raise ValueError("Independent source acceptance is missing")
        proofs[suffix] = dict(path=str(path), sha256=sha(path))
    return source.evidence() | dict(
        source_task=source.TASK,
        source_seal=SOURCE_SEAL,
        source_result=SOURCE_RESULT,
        source_manifest=source.ops.authority_sha("manifest"),
        source_exit=closed,
        source_audits=proofs,
    )


def evidence() -> dict[str, Any]:
    digest = ops.get("control/manifest.json")["provenance_sha"]
    for root in (PRIMARY, BACKUP):
        checked(root / "control/provenance.json", digest)
    result: dict[str, Any] = ops.get("control/provenance.json")
    return result


def source_manifest() -> dict[str, Any]:
    freeze: dict[str, Any] = bind(base_ops, AUTH=AUTH, SPEC=SPEC).source_manifest()
    required = {f"scripts/e6_advice_precision{suffix}.py" for suffix in ("", "_work", "_score")}
    if not required.issubset(freeze["files"]):
        raise ValueError("All precision sources must be locally committed")
    return freeze


ops.plan, ops.provenance, ops.source_manifest = plan, provenance, source_manifest
actual_context = adapted(
    source.actual_context,
    {**vars(source)},
    [
        ('"ultra",', '"xhigh",'),
        ("Actual current Sol/ultra", "Actual current Sol/xhigh"),
    ],
)
_context_import = [
    (
        "from scripts.role_window_control import actual_context",
        "from scripts.e6_advice_precision import actual_context",
    )
]
ops.prepare = adapted(ops.prepare, vars(ops), _context_import)


def make_work() -> Any:
    from scripts.e6_advice_precision_work import Work

    return Work(sys.modules[__name__])


def qualification_work(work: Any) -> Any:
    from scripts import e6_advice_selection_work as original

    return bind(
        original,
        ops=ops,
        runner=sys.modules[__name__],
        SelectionLane=work.lane_type,
        run=work.run,
        restore_lane=work.restore_lane,
        parent_model=work.parent_model,
        checkpoint=work.checkpoint,
        loaded=work.loaded,
        GATE_PATH="learning/gate8.json",
    )


def eval_path(block: int, parent: int, seat: int) -> str:
    return f"evaluation/{block:02}/P{parent}_{seat}.json"


def validity(stage: str, indices: list[int] | tuple[int, ...]) -> None:
    bounds = dict(
        safety=(),
        q_live=(range(4),),
        q_cold=(range(4),),
        q_compact=(range(4),),
        labels=(range(384), range(2, 8)),
        fit=(),
        q_gate=(),
        evaluate=(range(48), range(3), range(4)),
        score=(),
    )
    if (
        stage not in bounds
        or len(indices) != len(bounds[stage])
        or any(
            type(i) is not int or i not in bound
            for i, bound in zip(indices, bounds[stage], strict=True)
        )
    ):
        raise ValueError("Unregistered precision work unit")


def gates(stage: str, indices: list[int] | tuple[int, ...]) -> None:
    if stage != "safety" and ops.get("qualification/native.json")["status"] != "PASS":
        raise ValueError("Native entrance must qualify")
    if stage in {"q_cold", "q_compact"} and not ops.exists(f"qualification/{indices[0]}_live.json"):
        raise ValueError("Live full-VM qualification must precede cold/compact qualification")
    if stage == "q_compact" and not ops.exists(f"qualification/{indices[0]}_cold.json"):
        raise ValueError("Full-VM F cold comparison must precede compact qualification")
    if stage in {"labels", "fit", "q_gate", "evaluate", "score"}:
        q = ops.get(QUAL)
        if q["status"] != "PASS" or q["manifest"] != ops.authority_sha("manifest"):
            raise ValueError("Full-VM and real compact entrance must qualify")
    if stage in {"fit", "q_gate", "evaluate", "score"}:
        if ops.get("labels/complete.json") != dict(roots=384, repeats=8, new_pairs=2304):
            raise ValueError("Every fixed eight-label row must complete before fitting")
    if stage in {"q_gate", "evaluate", "score"}:
        if ops.get("learning/gate8.json")["status"] != "PASS":
            raise ValueError("Unique frozen gate8 endpoint required")
    if stage in {"evaluate", "score"} and ops.get("qualification/gate.json")["status"] != "PASS":
        raise ValueError("F-restored gate predictions must qualify")
    if stage == "score" and ops.get("evaluation/complete.json")["triples"] != 576:
        raise ValueError("Incomplete quads cannot be scored")


def worker(token: str, stage: str, indices: list[int]) -> None:
    validity(stage, indices)
    if len(token) != 32 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("Invalid precision worker token")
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
        raise ValueError("Precision ticket differs or expired")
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
        for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
            os.environ[key] = "1"
        import torch

        from puerto_rico.rl.expert_pool_credit_train import Resources

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        lease, resource = Deadline(SCIENCE - RECOVERY, MAXIMA[stage] - 30), Resources("cpu")
        next_check = 0.0

        def check() -> None:
            nonlocal next_check
            lease.check()
            now = time.monotonic()
            if now >= next_check:
                resource.check()
                ops.guard()
                next_check = now + 0.25

        try:
            check()
            work = make_work()
            if stage in {"q_live", "q_cold"}:
                q = qualification_work(work)
                getattr(q, "qualify_live" if stage == "q_live" else "qualify_cold")(*indices, check)
            elif stage == "q_compact":
                work.qualify_compact(*indices, check)
            elif stage == "labels":
                work.labels(*indices, check)
            elif stage == "fit":
                work.fit8(check)
            elif stage == "q_gate":
                qualification_work(work).qualify_gate(check)
                work.source.gate2()
            elif stage == "evaluate":
                work.evaluate(*indices, check)
            else:
                from scripts.e6_advice_precision_score import score

                score(check)
        except Exception as error:
            ops.put(
                f"control/faults/{token}.json",
                dict(phase=stage, indices=indices, type=type(error).__name__, error=repr(error)),
            )
            raise


def qualify() -> None:
    if ops.exists(QUAL):
        return
    control.status("QUALIFICATION")
    if not ops.exists("qualification/native.json"):
        control.dispatch("safety")
    for i in range(4):
        for stage, suffix in (("q_live", "live"), ("q_cold", "cold"), ("q_compact", "compact")):
            if not ops.exists(f"qualification/{i}_{suffix}.json"):
                control.dispatch(stage, i)
    proofs = [ops.get(f"qualification/{i}_compact.json") for i in range(4)]
    if any(row["status"] not in {"PASS", "NO_OPPORTUNITY"} for row in proofs) or not any(
        row["status"] == "PASS" for row in proofs
    ):
        raise ValueError("All four compact/live/F interfaces must qualify")
    ops.put(QUAL, dict(status="PASS", manifest=ops.authority_sha("manifest"), cases=4))


def next_stage() -> str:
    if not ops.exists(QUAL):
        if not ops.exists("qualification/native.json"):
            return "safety"
        for i in range(4):
            for stage, suffix in (("q_live", "live"), ("q_cold", "cold"), ("q_compact", "compact")):
                if not ops.exists(f"qualification/{i}_{suffix}.json"):
                    return stage
    if not ops.exists("labels/complete.json"):
        return "labels"
    if not ops.exists("learning/gate8.json"):
        return "fit"
    if not ops.exists("qualification/gate.json"):
        return "q_gate"
    if not ops.exists("evaluation/complete.json"):
        return "evaluate"
    return "score"


def science() -> None:
    qualify()
    for i in range(384):
        for repeat in range(2, 8):
            if not ops.exists(f"labels/{i:03}_{repeat}.json"):
                control.dispatch("labels", i, repeat)
        if (i + 1) % 12 == 0:
            control.status("PRECISION_LABELS", roots=i + 1, target=384)
    ops.put("labels/complete.json", dict(roots=384, repeats=8, new_pairs=2304))
    for stage, path in (("fit", "learning/gate8.json"), ("q_gate", "qualification/gate.json")):
        if not ops.exists(path):
            control.dispatch(stage)
    for b in range(48):
        for p in range(3):
            for s in range(4):
                if not ops.exists(eval_path(b, p, s)):
                    control.dispatch("evaluate", b, p, s)
        control.status("CONFIRMATION", quads=(b + 1) * 12, target=576)
    ops.put("evaluation/complete.json", dict(triples=576))
    if not ops.exists("result.json"):
        control.dispatch("score")
    result = ops.get("result.json")
    control.status(result["status"], False, quads=576, gates=result["gates"])


startup = bind(source, ops=ops, CONTROL=CONTROL, MAXIMA=MAXIMA, next_stage=next_stage).startup
control = bind(
    baseline,
    ops=ops,
    MAXIMA=MAXIMA,
    SCIENCE=SCIENCE,
    RECOVERY=RECOVERY,
    WORKER_LOCK=WORKER_LOCK,
    validity=validity,
    gates=gates,
    science=science,
    startup=startup,
    worker=worker,
    monitor=monitoring.make_monitor(ops),
)
startup.__globals__["control"] = control
control.run = adapted(control.run, vars(control), _context_import)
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
    sys.modules.setdefault("scripts.e6_advice_precision", sys.modules[__name__])
    mode, *args = sys.argv[1:]
    if mode == "worker" and len(args) >= 2:
        worker(args[0], args[1], [int(i) for i in args[2:]])
    elif mode == "prepare" and not args:
        ops.prepare()
    elif mode in {"run", "supervise", "seal", "witness", "finalize"} and not args:
        getattr(control, mode)()
    else:
        raise SystemExit("Invalid precision command")
