"""Authority, cold inputs and the exact finite-teaching schedules."""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from experiment_ops.core import checked, publish, read, sha
from experiment_ops.native import controller_lock, register, verify_exit

from puerto_rico.rl import generalist_spec as spec
from scripts import e6_coverage_ops as coverage
from scripts import e6_entry_ops as entry
from scripts import generalist_ops as storage
from scripts.critic_binding import adapted, bind

TASK = "E6_LIMITED_TEACHING_01"
MODULE = "scripts.e6_teaching_control"
STARTUP_GIB = 9
ROOT, PYTHON, git = entry.ROOT, entry.PYTHON, entry.git
PRIMARY, BACKUP = entry.PRIMARY.parent / TASK, entry.BACKUP.parent / TASK
CONTROL = ROOT / "runs/engineering_validation/e6_limited_teaching_01"
OWNER = CONTROL.with_name(CONTROL.name + "_owner")
AUTH = "prompts/prompt181_E6_LIMITED_TEACHING_EXECUTION.md"
SPEC = "docs/e6-limited-teaching-protocol.md"
EXPERT_BACKUP = entry.EXPERT_BACKUP
CUTS = {
    at: datetime.fromisoformat(f"2026-11-12T{at}:00+08:00").timestamp()
    for at in ("07:00", "07:30", "08:00", "08:10", "08:20", "08:30")
}
NOON = "E6_GUIDANCE_COVERAGE_VALUE_02_NOON_20261110"
G1 = {
    "control/seal.json": "4e8f3728cc593f83b261c34ed30b1ea10bcb3312302e6558c73b6c53724ecd78",
    "guidance/result.json": "88acbbeee3e09c7e5dacedac22f771c84e68f5418719af5f9bb44dc14e55e7f1",
}
CAPS = dict(collect=400, train=1650, dev=2928, q_collect=8, q_resume=8, q_train=24, q_dev=8)
MODES = ("H_role", "sample", "argmax")
TABLES = {
    m: tuple(f"D{i}" for i in range(1, 9)) if m == "H_role" else ("D1", "D2", "D3", "D7")
    for m in MODES
}
SEAT_BLOCK = 4
EVAL_BLOCK = 4  # Scenarios per native unit, up to 16 terminal games.
_capacity = bind(
    coverage,
    PRIMARY=PRIMARY,
    BACKUP=BACKUP,
    CONTROL=CONTROL,
    CUTS=CUTS,
    _sizes=[],
    _disk_checked=0.0,
)
guard, check_capacity = _capacity.guard, _capacity.check_capacity
_storage = bind(storage, PRIMARY=PRIMARY, BACKUP=BACKUP, CONTROL=CONTROL, guard=guard)
_storage.authority_path.__defaults__ = (PRIMARY,)
_storage.check_capacity = check_capacity
_storage.put = adapted(
    storage.put,
    vars(_storage),
    [
        (
            "    for root in (PRIMARY, BACKUP):",
            "    check_capacity(len(raw))\n    for root in (PRIMARY, BACKUP):",
        )
    ],
)
get, put, save, load = _storage.get, _storage.put, _storage.save, _storage.load
authority_sha = _storage.authority_sha


def seed(*labels: Any) -> int:
    raw = json.dumps([TASK, 11120830, *labels], separators=(",", ":")).encode("utf8")
    return int.from_bytes(hashlib.sha256(raw).digest()[:8], "big") & (2**63 - 1)


def training_scene(domain, parent, round_, index, table=None):
    from scripts.e6_student_data import scene

    original = scene(domain, parent, round_, index, table)
    if original["seed"] < 0 or domain not in {"Q", "train"} or round_ != 0:
        raise ValueError("Unregistered teaching collection")
    original["seed"] = seed("game", domain, parent, index // 4)
    original["stream"] = f"{TASK}/{domain}/{parent}/{round_}"
    return original


def dev_scene(mode, table, index, seat, qualification=False):
    if mode not in MODES or table not in TABLES[mode]:
        raise ValueError("Only the frozen DEV tables are available")
    row = spec.evaluation(table, index, seat, mode)
    phase = "Q-dev" if qualification else "dev"
    row.update(seed=seed("game", phase, table, index), stream=f"{TASK}/{phase}/{table}/{mode}")
    return row


def dev_schedule():
    return [
        (mode, table, i, p, trained)
        for mode in MODES
        for table in TABLES[mode]
        for i in range(0, spec.scenarios(table, mode), EVAL_BLOCK)
        for p in range(3)
        for trained in (0, 1)
    ]


def game_path(p, i):
    return f"collection/P{p}/{i:03}.json"


def dataset_path(p):
    return f"datasets/P{p}.json"


def train_path(p, u):
    return f"learning/P{p}/{u:03}.json"


def dev_path(mode, table, i, p, taught):
    return f"dev/{mode}/{table}/P{p}_{taught}/{i:03}.json"


def exists(name):
    if (PRIMARY / name).exists() != (BACKUP / name).exists():
        raise ValueError(f"Replica membership differs: {name}")
    return (PRIMARY / name).exists()


def provenance():
    proof = {}
    for name, digest in G1.items():
        for root in (PRIMARY.parent, BACKUP.parent):
            checked(root / NOON / name, digest)
        proof[name] = digest
    result = read(BACKUP.parent / NOON / "guidance/result.json")
    if result["status"] != "G1_ADMITTED":
        raise ValueError("G1 did not qualify finite teaching")
    for source in ("qualification/teacher_interface_admission.json",):
        p, f = (root / NOON / source for root in (PRIMARY.parent, BACKUP.parent))
        checked(f, sha(p))
        if read(f)["status"] != "PASS":
            raise ValueError("Teacher interface did not qualify")
        proof[source] = sha(f)
    evidence = entry.inherited_evidence()
    inventory = entry.verify_inputs()
    return dict(g1=proof, teacher=evidence, input_inventory=inventory)


def source_manifest():
    commit = git("rev-parse", "HEAD")
    if git("branch", "--show-current") != "codex/next-generation-ai":
        raise ValueError("Teaching requires the approved development branch")
    # Preserve Unicode workspace filenames and require Git-tracked execution sources.
    files = git(
        "-c",
        "core.quotePath=false",
        "ls-files",
        "src",
        "scripts",
        "experiment_ops",
        "ops_reliability",
        "pyproject.toml",
        AUTH,
        SPEC,
    ).splitlines()
    if not {AUTH, SPEC, "scripts/e6_teaching_control.py"}.issubset(files):
        raise ValueError("Teaching sources must be committed")
    if git(
        "diff",
        "--name-only",
        commit,
        "--",
        *("src", "scripts", "experiment_ops", "ops_reliability", "pyproject.toml", AUTH, SPEC),
    ):
        raise ValueError("Tracked execution sources differ from the local commit")
    return dict(commit=commit, files={f: sha(ROOT / f) for f in files})


def check_sources():
    freeze = get("control/freeze.json")
    for name, digest in freeze["files"].items():
        checked(ROOT / name, digest)


def plan():
    collection = [training_scene("train", p, 0, i) for p in range(3) for i in range(128)]
    dev = dev_schedule()
    q_collection = [training_scene("Q", 0, 0, i) for i in (0, 4, 8, 12)]
    games = {r["seed"] for r in collection + q_collection}
    if len(games) != 100 or len(dev) * EVAL_BLOCK * SEAT_BLOCK != 2880:
        raise ValueError("Scene registration/budget mismatch")
    # Shared mode seeds for the same table and index are deliberate. No other reuse.
    keys = {
        (table, i)
        for mode in MODES
        for table in TABLES[mode]
        for i in range(spec.scenarios(table, mode))
    }
    for domain, table, i in sorted({("dev", t, i) for t, i in keys} | {("Q-dev", "D2", 0)}):
        key = seed("game", domain, table, i)
        if key in games:
            raise ValueError("Scenario seed collision")
        games.add(key)
    scenarios = [
        dev_scene(mode, table, i, seat)
        for mode in MODES
        for table in TABLES[mode]
        for i in range(spec.scenarios(table, mode))
        for seat in range(4)
    ]
    return dict(
        collection=collection,
        q_collection=q_collection,
        dev=dev,
        scenarios=scenarios,
        caps=CAPS,
        stage_logical=dict(collect=384, train=1500, dev=2880),
    )


def prepare():
    from scripts.role_window_control import actual_context

    context = actual_context()
    if time.time() >= CUTS["07:00"]:
        raise TimeoutError("Teaching preparation deadline")
    freeze = source_manifest()
    inputs = provenance()
    schedule = plan()
    with controller_lock(OWNER), controller_lock(CONTROL):
        if PRIMARY.exists() or BACKUP.exists():
            raise ValueError("A prior preparation exists; preserve its identity")
        guard()
        register(CONTROL / "prepare")
        schedule_sha = put("control/plan.json", schedule)
        evidence_sha = put("control/provenance.json", inputs)
        freeze_sha = put("control/freeze.json", freeze)
        manifest = dict(
            task=TASK,
            context=context,
            thread=os.environ["CODEX_THREAD_ID"],
            schedule_sha=schedule_sha,
            provenance_sha=evidence_sha,
            freeze=freeze_sha,
            cuts=CUTS,
            roots=[str(PRIMARY), str(BACKUP)],
            caps=CAPS,
            startup_gib=STARTUP_GIB,
            authorization=AUTH,
        )
        digest = put("control/manifest.json", manifest)
        put("control/status.json", dict(stage="PREPARED", dispatch_allowed=True, at=time.time()))
        print(json.dumps(dict(manifest=digest, commit=freeze["commit"], **manifest)), flush=True)


def revise_waiter():
    """Preserve the previous manifest when revising startup before any science."""
    if time.time() >= CUTS["07:00"]:
        raise TimeoutError("No new engineering revision after the repair cutoff")
    old = get("control/manifest.json")
    old_freeze = get("control/freeze.json")
    old_manifest = authority_sha("manifest")
    proof = read(CONTROL / f"zero_dispatch_retirement_{old_manifest}.json")
    lock_rows = [
        dict(path=str(p), sha256=sha(p))
        for root in (CONTROL, OWNER)
        for p in root.rglob("controller.lock")
    ]
    if proof["status"] != "PASS" or verify_exit([CONTROL, OWNER], lock_rows)["status"] != "PASS":
        raise ValueError("Cannot retire a live native scope")
    with controller_lock(OWNER), controller_lock(CONTROL):
        if (
            get("control/status.json")["stage"] not in {"WAITING_FOR_RAM", "DEPENDENCY_STOP"}
            or any((BACKUP / "budget").glob("**/*.json"))
            or any((BACKUP / "qualification").glob("**/*.json"))
            or exists("control/seal.json")
        ):
            raise ValueError("Startup revision requires zero scientific or qualification work")
        rejected_safety = []
        for ticket_path in (CONTROL / "tickets").glob("*.json"):
            row = read(ticket_path)
            unit = CONTROL / "units" / ticket_path.stem
            if (
                row["stage"] != "safety"
                or row["manifest"] != old_manifest
                or (unit / "claimed").exists()
            ):
                raise ValueError("Startup revision found an already admitted dispatch")
            witness = read(unit / "monitor_result.json")
            result = witness["result"]
            result_dir = Path(result["directory"])
            if (
                witness["status"] != "PASS"
                or result["exit_code"] != 1
                or not result_dir.is_relative_to(unit)
            ):
                raise ValueError("Prior safety worker did not close cleanly")
            checked(result_dir / "closed.json", result["closed_sha256"])
            stderr = checked(result_dir / "stderr.log", result["stderr_sha256"])
            if "ValueError: Teaching authority is closed or inconsistent" not in stderr.read_text(
                encoding="utf8"
            ):
                raise ValueError("Prior safety worker stopped for an unexpected reason")
            rejected_safety.append(ticket_path.stem)
        current = source_manifest()
        allowed = {
            "scripts/e6_teaching_control.py",
            "scripts/e6_teaching_ops.py",
            SPEC,
        }
        if current["files"].keys() != old_freeze["files"].keys() or any(
            digest != old_freeze["files"][name] and name not in allowed
            for name, digest in current["files"].items()
        ):
            raise ValueError("Unrelated dependency changed during zero-dispatch revision")
        if schedule() != json.loads(json.dumps(plan())):
            raise ValueError("Zero-dispatch revision cannot change the registered schedule")
        freeze = put("control/freeze.json", current)
        digest = put(
            "control/manifest.json",
            old | dict(freeze=freeze, parent_manifest=old_manifest, startup_gib=STARTUP_GIB),
        )
        put(
            f"control/waiter_revisions/{digest}.json",
            dict(
                previous_manifest=old_manifest,
                manifest=digest,
                previous_freeze=old["freeze"],
                freeze=freeze,
                old_exit=proof,
                dispatches=0,
                rejected_safety_tickets=rejected_safety,
                previous_startup_gib=old["startup_gib"],
                startup_gib=STARTUP_GIB,
                runtime_ram_floor_gib=6,
            ),
        )
        put("control/status.json", dict(stage="PREPARED", dispatch_allowed=True, at=time.time()))
        print(dict(manifest=digest, commit=current["commit"], dispatches=0), flush=True)


def admit(*, sources=False):
    guard()
    manifest = get("control/manifest.json")
    if (
        (manifest["task"], manifest["cuts"], manifest["caps"], manifest["roots"])
        != (TASK, CUTS, CAPS, [str(PRIMARY), str(BACKUP)])
        or manifest["startup_gib"] != STARTUP_GIB
        or exists("control/seal.json")
        or get("control/status.json")["dispatch_allowed"] is not True
    ):
        raise ValueError("Teaching authority is closed or inconsistent")
    if manifest["freeze"] != authority_sha("freeze"):
        raise ValueError("Teaching freeze pointer mismatch")
    if sources:
        check_sources()


def schedule():
    digest = get("control/manifest.json")["schedule_sha"]
    for root in (PRIMARY, BACKUP):
        checked(root / "control/plan.json", digest)
    return get("control/plan.json")


def budget_used(stage):
    return len(list((BACKUP / "budget" / stage).glob("*.json")))


class BudgetError(RuntimeError):
    """The predefined physical attempt cap would be exceeded."""


def reserve(stage, logical):
    import uuid

    used = budget_used(stage)
    if used >= CAPS[stage]:
        raise BudgetError(f"{stage} has consumed its allowed physical attempts")
    return put(
        f"budget/{stage}/{used:04}_{uuid.uuid4().hex}.json",
        dict(stage=stage, logical=logical, reserved_at=time.time()),
    )


def ticket(name, value):
    publish(CONTROL / "tickets" / (name + ".json"), value)
