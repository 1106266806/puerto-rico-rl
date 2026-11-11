"""Prospective public-information selection of the first E6 suggestion."""

from __future__ import annotations

import itertools
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import psutil  # type: ignore[import-untyped]  # Existing runtime dependency without stubs.
from experiment_ops.core import Deadline, checked, read, sha
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import e6_coverage_ops as capacity
from scripts import e6_one_intervention as previous
from scripts import e6_teaching_control as baseline
from scripts import e6_teaching_ops as base_ops
from scripts import generalist_monitor, generalist_ops
from scripts.critic_binding import adapted, bind
from scripts.e6_entry_control import seal as prior_seal
from scripts.p2_diag_monitor import Journal as NativeJournal

TASK = "E6_PUBLIC_ADVICE_SELECTION_01"
CONTROL = base_ops.CONTROL.with_name(TASK.lower())
PRIMARY, BACKUP = base_ops.PRIMARY.with_name(TASK), base_ops.BACKUP.with_name(TASK)
AUTH = "prompts/prompt185_E6_PUBLIC_ADVICE_SELECTION_EXECUTION.md"
SPEC = "docs/e6-public-advice-selection-protocol.md"
PREVIOUS_SEAL = "68b42e3ddfb31b5b170e193458a5ca5c9180708a9654dbda202b2568cf1eb688"
TABLES = ("T_E", "T_M", "T_X", "T_S")
TRAIN_BLOCKS, BLOCKS, PARENTS, SEATS, REPEATS = 8, 12, 3, 4, 2
MIN_ROOTS, MIN_PARENT_ROOTS = 128, 32
COLLECTION = len(TABLES) * TRAIN_BLOCKS * PARENTS * SEATS
TRIPLES = len(TABLES) * BLOCKS * PARENTS * SEATS
CAPS = dict(collection=400, continuation=1600, evaluation=1776, qualification=64, fit=2, test=0)
MAXIMA = dict(
    safety=60,
    q_live=420,
    q_cold=600,
    collect=300,
    labels=420,
    fit=420,
    q_gate=120,
    evaluate=600,
    score=420,
)
SCIENCE, RECOVERY = base_ops.CUTS["07:30"], 120
WORKER_LOCK = CONTROL / "worker"
QUAL = "qualification/result.json"
SESSION_ROOT = Path("C:/Users/Lenovo/.codex/sessions")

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
    MODULE="scripts.e6_advice_selection",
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
    """Pair seats and all three parent paths within the same scenario block."""
    from scripts.e6_student_data import pool

    choices = pool(table)
    combo = choices[block % len(choices)]
    permutations = sorted(set(itertools.permutations(combo)))
    opponents = permutations[(block // len(choices)) % len(permutations)]
    return dict(
        table=table,
        episode=4 * block + seat,
        seat=seat,
        opponents=list(opponents),
        seed=ops.seed("game", scope, table, block),
        stream=f"{TASK}/{scope}/{table}",
        focal_seed=ops.seed("focal", scope, table, block, seat),
        teacher_seed=ops.seed("teacher", scope, table, block, seat),
    )


def inherited_games() -> set[int]:
    old = previous.ops.schedule()
    return (
        set(previous.inherited_games())
        | {x["seed"] for block in old["dev"] for x in block}
        | {x["scene"]["seed"] for x in old["qualification"]}
    )


def plan() -> dict[str, Any]:
    collection: list[dict[str, Any]] = [
        dict(scene=scene("train", t, b, s), parent=p)
        for t in TABLES
        for b in range(TRAIN_BLOCKS)
        for p in range(PARENTS)
        for s in range(SEATS)
    ]
    evaluation: list[list[dict[str, Any]]] = [
        [scene("confirmation", t, b, s) for s in range(SEATS)]
        for t in TABLES
        for b in range(BLOCKS)
    ]
    qualification: list[dict[str, Any]] = [
        dict(scene=scene("Q", t, 0, i % SEATS), parent=i % PARENTS) for i, t in enumerate(TABLES)
    ]
    rows: list[dict[str, Any]] = [x["scene"] for x in collection + qualification] + [
        s for b in evaluation for s in b
    ]
    # Scene repetitions across parent paths and seats are deliberate. Every other
    # random unit has a separate registered label; no random domain is generated late.
    labels = {}
    for r in rows:
        scope = r["stream"].split("/")[1]
        block = r["episode"] // 4
        table, seat = r["table"], r["seat"]
        for key in ("game", "focal", "teacher"):
            label = (key, scope, table, block) + (() if key == "game" else (seat,))
            labels[label] = ops.seed(*label)
        for seat_id in ((seat + offset) % 4 for offset in range(1, 4)):
            label = ("opponent", r["stream"], table, r["episode"], seat_id)
            labels[label] = ops.seed(*label)
    for i in range(COLLECTION):
        for repeat in range(REPEATS):
            labels[("continuation", i, repeat)] = ops.seed("continuation", i, repeat)
    for i in range(4):
        labels[("Q-continuation", i)] = ops.seed("Q-continuation", i)
    labels[("bootstrap",)] = ops.seed("bootstrap")
    values = list(labels.values())
    games = {x["scene"]["seed"] for x in collection + qualification} | {
        x["seed"] for b in evaluation for x in b
    }
    if (
        len(values) != len(set(values))
        or games & inherited_games()
        or len(collection) != COLLECTION
        or len(evaluation) * PARENTS * SEATS != TRIPLES
    ):
        raise ValueError("Selection scene/random-domain collision or sample mismatch")
    return dict(
        collection=collection,
        evaluation=evaluation,
        qualification=qualification,
        seed_table=[dict(labels=list(k), seed=v) for k, v in labels.items()],
        bootstrap=ops.seed("bootstrap"),
        collection_games=COLLECTION,
        triples=TRIPLES,
        repeats=REPEATS,
    )


def provenance() -> dict[str, Any]:
    seal_path = "control/seal.json"
    for root in (previous.PRIMARY, previous.BACKUP):
        checked(root / seal_path, PREVIOUS_SEAL)
    seal = read(previous.BACKUP / seal_path)
    if seal["dispatch_allowed"] is not False:
        raise ValueError("Previous one-intervention scope remains dispatchable")
    locks = [
        dict(path=str(p), sha256=sha(p))
        for root in (previous.CONTROL, previous.ops.OWNER)
        for p in root.rglob("controller.lock")
    ]
    closure = verify_exit([previous.CONTROL, previous.ops.OWNER], locks)
    if closure["status"] != "PASS":
        raise ValueError("Previous scope must independently exit before new computation")
    lineage: dict[str, Any] = previous.provenance()
    return lineage | dict(previous_seal=PREVIOUS_SEAL, previous_exit=closure)


def evidence() -> dict[str, Any]:
    digest = ops.get("control/manifest.json")["provenance_sha"]
    for root in (PRIMARY, BACKUP):
        checked(root / "control/provenance.json", digest)
    result: dict[str, Any] = ops.get("control/provenance.json")
    return result


_source_manifest = ops.source_manifest


def source_manifest() -> dict[str, Any]:
    freeze: dict[str, Any] = _source_manifest()
    required = {
        "scripts/e6_advice_selection.py",
        "scripts/e6_advice_selection_work.py",
        "scripts/e6_advice_selection_score.py",
        "scripts/e6_advice_gate.py",
    }
    if not required.issubset(freeze["files"]):
        raise ValueError("Advice selection dependencies must all be committed")
    return freeze


ops.plan, ops.provenance, ops.source_manifest = plan, provenance, source_manifest


def actual_context() -> dict[str, Any]:
    """Bind the user's current Sol/ultra setting without altering legacy checks."""
    thread = os.environ["CODEX_THREAD_ID"]
    latest: tuple[str, dict[str, Any]] | None = None
    for path in SESSION_ROOT.rglob(f"*{thread}*.jsonl"):
        for line in path.open(encoding="utf8"):
            if '"turn_context"' not in line:
                continue
            row = json.loads(line)
            if row.get("type") == "turn_context" and (
                latest is None or row.get("timestamp", "") > latest[0]
            ):
                latest = row.get("timestamp", ""), row["payload"]
    if latest is None or tuple(latest[1].get(k) for k in ("model", "effort")) != (
        "gpt-6.1-sol",
        "ultra",
    ):
        raise ValueError("Actual current Sol/ultra context required for advice selection")
    return {k: latest[1].get(k) for k in ("model", "effort", "turn_id")}


_context_import = [
    (
        "from scripts.role_window_control import actual_context",
        "from scripts.e6_advice_selection import actual_context",
    )
]
ops.prepare = adapted(ops.prepare, vars(ops), _context_import)


class Journal(generalist_monitor.Journal):  # type: ignore[misc]  # Frozen native adapter.
    next_size_check = 0.0

    def append(self, rss: int, free: int) -> None:
        ops.guard()
        now = time.monotonic()
        if now >= self.next_size_check:
            ops.check_capacity(refresh=True)
            self.next_size_check = now + 30
        NativeJournal.append(self, rss, free)
        if rss > 6 * 2**30 or free < 6 * 2**30:
            self.flush()


def validity(stage: str, indices: list[int] | tuple[int, ...]) -> None:
    bounds = dict(
        safety=(),
        q_live=(range(4),),
        q_cold=(range(4),),
        collect=(range(COLLECTION),),
        labels=(range(COLLECTION), range(REPEATS)),
        fit=(),
        q_gate=(),
        evaluate=(range(len(TABLES) * BLOCKS), range(PARENTS)),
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
        raise ValueError("Unregistered public-advice-selection unit")


def eval_path(block: int, parent: int, seat: int) -> str:
    return f"evaluation/{block:02}/P{parent}_{seat}.json"


def gates(stage: str, indices: list[int] | tuple[int, ...]) -> None:
    if stage != "safety" and ops.get("qualification/native.json")["status"] != "PASS":
        raise ValueError("Native safety qualification required")
    if stage == "q_cold" and not ops.exists(f"qualification/{indices[0]}_live.json"):
        raise ValueError("Cold qualification requires the live baseline and root")
    if stage in {"collect", "labels", "fit", "q_gate", "evaluate", "score"}:
        q = ops.get(QUAL)
        if q["status"] != "PASS" or q["manifest"] != ops.authority_sha("manifest"):
            raise ValueError("Four training-table interfaces must qualify")
    if stage in {"labels", "fit", "q_gate", "evaluate", "score"}:
        if ops.get("collection/complete.json")["games"] != COLLECTION:
            raise ValueError("Complete fixed collection required before counterfactual labels")
    if stage in {"fit", "q_gate", "evaluate", "score"}:
        if ops.get("labels/complete.json")["games"] != COLLECTION:
            raise ValueError("Every collected game must have its prescribed labels")
    if stage in {"q_gate", "evaluate", "score"}:
        if ops.get("learning/gate.json")["status"] != "PASS":
            raise ValueError("The unique frozen gate is missing")
    if stage in {"evaluate", "score"}:
        if ops.get("qualification/gate.json")["status"] != "PASS":
            raise ValueError("F-restored actual gate must qualify before confirmation")
    if stage == "score" and ops.get("evaluation/complete.json")["triples"] != TRIPLES:
        raise ValueError("Incomplete confirmation cannot enter inference")


def worker(token: str, stage: str, indices: list[int]) -> None:
    validity(stage, indices)
    if len(token) != 32 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("Invalid selection ticket")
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
        raise ValueError("Selection ticket differs or expired")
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
        for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[variable] = "1"
        import torch

        from puerto_rico.rl.expert_pool_credit_train import Resources
        from scripts import e6_advice_selection_work as work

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
            if stage == "score":
                from scripts.e6_advice_selection_score import score

                score(check)
            else:
                names = dict(
                    q_live="qualify_live",
                    q_cold="qualify_cold",
                    collect="collect",
                    labels="labels",
                    fit="fit",
                    q_gate="qualify_gate",
                    evaluate="evaluate",
                )
                getattr(work, names[stage])(*indices, check)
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
        if not ops.exists(f"qualification/{i}_live.json"):
            control.dispatch("q_live", i)
        if not ops.exists(f"qualification/{i}_cold.json"):
            control.dispatch("q_cold", i)
    proofs = [ops.get(f"qualification/{i}_cold.json") for i in range(4)]
    if any(x["status"] not in {"PASS", "NO_OPPORTUNITY"} for x in proofs):
        raise ValueError("New root/continuation and gate interfaces did not qualify")
    if not any(x["status"] == "PASS" for x in proofs):
        raise ValueError("Qualification did not exercise a real first opportunity")
    ops.put(QUAL, dict(status="PASS", manifest=ops.authority_sha("manifest"), cases=4))


def next_stage() -> str:
    """Use the actual next unfinished unit when testing remaining dispatch time."""
    if not ops.exists(QUAL):
        if not ops.exists("qualification/native.json"):
            return "safety"
        for i in range(4):
            if not ops.exists(f"qualification/{i}_live.json"):
                return "q_live"
            if not ops.exists(f"qualification/{i}_cold.json"):
                return "q_cold"
    if any(not ops.exists(f"collection/{i:03}.json") for i in range(COLLECTION)):
        return "collect"
    if any(
        not ops.exists(f"labels/{i:03}_{r}.json") for i in range(COLLECTION) for r in range(REPEATS)
    ):
        return "labels"
    if not ops.exists("learning/gate.json"):
        return "fit"
    if not ops.exists("qualification/gate.json"):
        return "q_gate"
    if any(
        not ops.exists(eval_path(b, p, s))
        for b in range(len(TABLES) * BLOCKS)
        for p in range(PARENTS)
        for s in range(SEATS)
    ):
        return "evaluate"
    return "score"


def startup() -> None:
    """Wait for the agreed headroom without imposing a whole-experiment estimate."""
    maximum = max(
        (read(p)["maximum_tree_rss"] for p in (CONTROL / "units").glob("*/monitor_result.json")),
        default=0,
    )
    rounded = ((maximum + 2**28 - 1) // 2**28) * 2**28
    required = max(ops.get("control/manifest.json")["startup_gib"] * 2**30, 6 * 2**30 + rounded)
    control.status("WAITING_FOR_RAM", required_gib=required / 2**30)
    readings: list[dict[str, float | int]] = []
    stage = next_stage()
    while time.time() + MAXIMA[stage] + RECOVERY < SCIENCE:
        ops.guard()
        readings.append(dict(at=time.time(), available=psutil.virtual_memory().available))
        if len(readings) >= 2 and all(r["available"] >= required for r in readings[-2:]):
            import uuid

            ops.put(
                f"control/startup/{uuid.uuid4().hex}.json",
                dict(required=required, readings=readings[-2:], next_stage=stage),
            )
            return
        readings = readings[-1:]
        time.sleep(30)
    raise TimeoutError("Next registered unit cannot fit startup plus protected recovery")


def science() -> None:
    qualify()
    control.status("COLLECTION", games=0, target=COLLECTION)
    for i in range(COLLECTION):
        if not ops.exists(f"collection/{i:03}.json"):
            control.dispatch("collect", i)
        if (i + 1) % 12 == 0:
            control.status("COLLECTION", games=i + 1, target=COLLECTION)
    ops.put("collection/complete.json", dict(games=COLLECTION))
    for i in range(COLLECTION):
        for repeat in range(REPEATS):
            if not ops.exists(f"labels/{i:03}_{repeat}.json"):
                control.dispatch("labels", i, repeat)
        if (i + 1) % 12 == 0:
            control.status("COUNTERFACTUAL_LABELS", games=i + 1, target=COLLECTION)
    ops.put("labels/complete.json", dict(games=COLLECTION, repeats=REPEATS))
    if not ops.exists("learning/gate.json"):
        control.dispatch("fit")
    if ops.get("learning/gate.json")["status"] != "PASS":
        control.status("TRAINING_COVERAGE_INSUFFICIENT", False)
        return
    if not ops.exists("qualification/gate.json"):
        control.dispatch("q_gate")
    for b in range(len(TABLES) * BLOCKS):
        for p in range(PARENTS):
            if not all(ops.exists(eval_path(b, p, s)) for s in range(SEATS)):
                control.dispatch("evaluate", b, p)
        if (b + 1) % 4 == 0:
            control.status("CONFIRMATION", triples=(b + 1) * PARENTS * SEATS, target=TRIPLES)
    ops.put("evaluation/complete.json", dict(triples=TRIPLES))
    if not ops.exists("result.json"):
        control.dispatch("score")
    row = ops.get("result.json")
    control.status(row["status"], False, triples=TRIPLES, gates=row["gates"])


control = bind(
    baseline,
    ops=ops,
    MAXIMA=MAXIMA,
    WORKER_LOCK=WORKER_LOCK,
    validity=validity,
    gates=gates,
    science=science,
    startup=startup,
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
control.run = adapted(control.run, vars(control), _context_import)


if __name__ == "__main__":
    sys.modules.setdefault("scripts.e6_advice_selection", sys.modules[__name__])
    mode, *args = sys.argv[1:]
    if mode == "worker" and len(args) >= 2:
        worker(args[0], args[1], [int(i) for i in args[2:]])
    elif mode == "prepare" and not args:
        ops.prepare()
    elif not args and mode in {"run", "supervise", "seal", "witness", "finalize"}:
        getattr(control, mode)()
    else:
        raise SystemExit("Invalid public advice selection command")
