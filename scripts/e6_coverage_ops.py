"""Frozen authority and dual storage for the bounded E6 coverage run."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time

import psutil
from experiment_ops.core import checked, read, sha
from experiment_ops.native import controller_lock, register

from scripts import e6_entry_ops as prior
from scripts import generalist_ops as store
from scripts.critic_binding import adapted, bind

ROOT, PYTHON = prior.ROOT, prior.PYTHON
TASK = "E6_GUIDANCE_COVERAGE_VALUE_02"
WINDOW = "E6_COVERAGE_20261109_20261110_0830"
PRIMARY, BACKUP = prior.PRIMARY.parent / TASK, prior.BACKUP.parent / TASK
CONTROL = ROOT / "runs/engineering_validation/e6_guidance_coverage_value_02"
AUTH = "prompts/prompt179_E6_COVERAGE_VALUE_IMPLEMENTATION.md"
SPEC = "docs/e6-guidance-coverage-protocol.md"
BLOCK_SIZE, BLOCKS, ROOTS, REPEATS = 384, 4, 96, 4
QUAL_LIMIT = 64
BUDGET = dict(
    blocks=BLOCKS,
    block_size=BLOCK_SIZE,
    roots=ROOTS,
    repeats=REPEATS,
    continuations=ROOTS * REPEATS * 2,
    qualification=QUAL_LIMIT,
    optimizer_updates=0,
)
EXPERTS, EXPERT_BACKUP, PARENT_SHA = prior.EXPERTS, prior.EXPERT_BACKUP, prior.PARENT_SHA
cutoff, git = prior.cutoff, prior.git
CUTS = {key: cutoff(key) for key in ("07:00", "07:30", "08:00", "08:10", "08:20", "08:30")}
CAP = 16 * 2**30
QUAL = "qualification/teacher_interface_admission.json"
SELECTION = "guidance/selection.json"
STAGES = {
    "controller",
    "safety",
    "qual-live",
    "qual-cold",
    "qual-commit",
    "collect",
    "paired",
    "score",
}
_disk_checked = 0.0
_sizes: list[int] = []


def guard():
    global _disk_checked
    if time.time() >= CUTS["08:10"]:
        raise TimeoutError("Coverage writer cutoff")
    if time.monotonic() - _disk_checked < 0.5:
        return
    for drive, minimum in (("C:/", 15), ("D:/", 30), ("F:/", 15)):
        if psutil.disk_usage(drive).free < minimum * 2**30:
            raise OSError(f"Coverage disk reserve: {drive}")
    _disk_checked = time.monotonic()


def check_capacity(size=0, refresh=False):
    if refresh or not _sizes:
        _sizes[:] = [
            sum(p.stat().st_size for root in roots for p in root.rglob("*") if p.is_file())
            for roots in ((PRIMARY, CONTROL), (BACKUP,))
        ]
    if max(_sizes) + size > CAP:
        raise OSError("Coverage task storage cap")
    for drive, minimum in (("D:/", 30), ("F:/", 15)):
        if psutil.disk_usage(drive).free - size < minimum * 2**30:
            raise OSError(f"Coverage projected disk reserve: {drive}")
    for i in range(2):
        _sizes[i] += size


_store = bind(store, CONTROL=CONTROL, PRIMARY=PRIMARY, BACKUP=BACKUP, guard=guard)
_store.authority_path.__defaults__ = (PRIMARY,)
_store.check_capacity = check_capacity
_store.put = adapted(
    store.put,
    _store.__dict__,
    [
        (
            "    for root in (PRIMARY, BACKUP):",
            "    check_capacity(len(raw))\n    for root in (PRIMARY, BACKUP):",
        )
    ],
)
put, get, save, load = _store.put, _store.get, _store.save, _store.load
authority_sha = _store.authority_sha


def seed(*labels):
    raw = json.dumps([TASK, 10800000, *labels], separators=(",", ":"), ensure_ascii=False)
    return int.from_bytes(hashlib.sha256(raw.encode("utf8")).digest()[:4], "big") & 0x7FFFFFFF


def existing(name):
    p, f = PRIMARY / name, BACKUP / name
    if p.exists() != f.exists():
        raise ValueError(f"Dual receipt incomplete: {name}")
    return p.exists()


def previous(name):
    p, f = prior.PRIMARY / name, prior.BACKUP / name
    checked(f, sha(p))
    if os.path.samestat(p.stat(), f.stat()):
        raise ValueError("ENTRY_01 replicas alias")
    return read(f)


def bound_input(name, field):
    digest = get("control/manifest.json")[field]
    checked(PRIMARY / name, digest)
    checked(BACKUP / name, digest)
    return get(name)


def prepare():
    from scripts import e6_coverage_g1 as g1
    from scripts.role_window_control import actual_context

    context = actual_context()
    guard()
    if time.time() >= CUTS["07:00"] or any(p.exists() for p in (PRIMARY, BACKUP, CONTROL)):
        raise ValueError("Coverage identity exists or preparation cutoff")
    if git("branch", "--show-current") != "codex/next-generation-ai":
        raise ValueError("Coverage requires the development branch")
    if git("diff", "--name-only", "HEAD", "--", "src", "scripts", "experiment_ops", AUTH, SPEC):
        raise ValueError("Coverage source or protocol differs from HEAD")
    files = [
        n
        for n in git("ls-files", "src", "scripts", "experiment_ops").splitlines()
        if n.endswith(".py")
    ]
    required = {p.relative_to(ROOT).as_posix() for p in (ROOT / "scripts").glob("e6_coverage_*.py")}
    if not required <= set(files):
        raise ValueError("Uncommitted coverage source")
    inheritance = prior.inherited_evidence()
    inputs = prior.verify_inputs()
    seal = previous("control/seal.json")
    qual = previous(QUAL)
    if seal["dispatch_allowed"] or qual["status"] != "PASS" or qual["next_focal_semantics"] != 16:
        raise ValueError("ENTRY_01 inheritance mismatch")
    freeze_name = f"control/freeze_versions/{qual['freeze_sha256']}.json"
    freeze = previous(freeze_name)
    checked(prior.BACKUP / freeze_name, qual["freeze_sha256"])
    for path, digest in freeze["files"].items():
        checked(ROOT / path, digest)
    fixtures = g1.fixtures()
    scenes, seeds = g1.registered_scenes(fixtures)
    for path in (PRIMARY, BACKUP, CONTROL):
        path.mkdir(parents=True, exist_ok=False)
    register(CONTROL / "prepare")
    with controller_lock(CONTROL):
        commit = git("rev-parse", "HEAD")
        put(
            "control/freeze.json",
            dict(commit=commit, files={n: sha(ROOT / n) for n in [*files, AUTH, SPEC]}),
        )
        put("control/input_inventory.json", inputs)
        put(
            "control/inherited_evidence.json",
            dict(rev02=inheritance, entry=qual, entry_seal=sha(prior.BACKUP / "control/seal.json")),
        )
        scene_sha = put("guidance/scenes.json", dict(task=TASK, scenes=scenes))
        seed_sha = put("guidance/root_seeds.json", seeds)
        fixture_sha = put(
            "qualification/fixtures.json",
            dict(rows=[{k: v for k, v in row.items() if k != "joint"} for row in fixtures]),
        )
        put(
            "control/manifest.json",
            dict(
                task=TASK,
                window=WINDOW,
                thread=os.environ["CODEX_THREAD_ID"],
                context=context,
                primary=str(PRIMARY),
                backup=str(BACKUP),
                control=str(CONTROL),
                commit=commit,
                authorization_sha256=sha(ROOT / AUTH),
                protocol_sha256=sha(ROOT / SPEC),
                freeze_sha256=authority_sha("freeze"),
                scenes=scene_sha,
                seeds=seed_sha,
                fixtures=fixture_sha,
                budget=BUDGET,
                cuts=CUTS,
            ),
        )
        put("control/status.json", dict(stage="PREPARED", dispatch_allowed=True))


def admit(stage, check_sources=True):
    guard()
    if stage not in STAGES or time.time() >= CUTS["07:30"] or existing("control/seal.json"):
        raise ValueError("Coverage dispatch closed or unknown stage")
    if get("control/status.json").get("dispatch_allowed") is not True:
        raise ValueError("Coverage status blocks dispatch")
    row = get("control/manifest.json")
    expected = dict(
        task=TASK,
        window=WINDOW,
        thread=os.environ["CODEX_THREAD_ID"],
        primary=str(PRIMARY),
        backup=str(BACKUP),
        control=str(CONTROL),
        budget=BUDGET,
        cuts=CUTS,
        freeze_sha256=authority_sha("freeze"),
        authorization_sha256=sha(ROOT / AUTH),
        protocol_sha256=sha(ROOT / SPEC),
    )
    if any(row.get(k) != v for k, v in expected.items()):
        raise ValueError("Coverage authority identity mismatch")
    if check_sources:
        freeze = get("control/freeze.json")
        if (
            freeze["commit"] != row["commit"]
            or git("branch", "--show-current") != "codex/next-generation-ai"
        ):
            raise ValueError("Coverage frozen commit mismatch")
        for path, digest in freeze["files"].items():
            checked(ROOT / path, digest)
    if stage in {"collect", "paired", "score"}:
        qual = get(QUAL)
        if (
            qual["status"] != "PASS"
            or qual["manifest"] != authority_sha("manifest")
            or qual["paths"] != 16
        ):
            raise ValueError("Coverage qualification missing")
        if existing(SELECTION) != (stage in {"paired", "score"}):
            raise ValueError("Coverage selection phase mismatch")


def reserved():
    p = sorted((PRIMARY / "budget/qualification").glob("*.json"))
    f = sorted((BACKUP / "budget/qualification").glob("*.json"))
    if [item.name for item in p] != [item.name for item in f]:
        raise ValueError("Qualification budget replicas diverged")
    rows = [get(f"budget/qualification/{item.name}") for item in p]
    if [row["ordinal"] for row in rows] != list(range(1, len(rows) + 1)):
        raise ValueError("Qualification budget gap")
    return rows


def reserve(branch, mode):
    rows = reserved()
    if len(rows) >= QUAL_LIMIT:
        raise ValueError("Qualification path budget exhausted")
    ordinal = len(rows) + 1
    put(
        f"budget/qualification/{ordinal:02}.json",
        dict(ordinal=ordinal, branch=branch, mode=mode, at=time.time()),
    )
    return ordinal


def refreeze_unstarted():
    """Rebind committed entry fixes before any native dispatch."""
    from scripts.role_window_control import actual_context

    actual_context()
    branch = git("branch", "--show-current")
    if time.time() >= CUTS["07:00"] or branch != "codex/next-generation-ai":
        raise ValueError("Coverage refreeze cutoff or branch mismatch")
    with controller_lock(CONTROL):
        with controller_lock(CONTROL / "worker"):
            if (
                get("control/status.json")["stage"] != "PREPARED"
                or existing("control/seal.json")
                or any((CONTROL / "tickets").glob("*.json"))
                or (PRIMARY / "budget").exists()
            ):
                raise ValueError("Coverage refreeze requires a completely unstarted run")
            manifest, freeze = get("control/manifest.json"), get("control/freeze.json")
            old_manifest = authority_sha("manifest")
            old_freeze = authority_sha("freeze")
            commit = git("rev-parse", "HEAD")
            changes = set(git("diff", "--name-only", freeze["commit"], commit).splitlines())
            allowed = {f"scripts/e6_coverage_{name}.py" for name in ("control", "g1", "ops")}
            allowed.add("tests/training/test_e6_coverage.py")
            if not changes or not changes <= allowed or git("diff", "--name-only", "HEAD"):
                raise ValueError("Coverage refreeze includes unapproved or uncommitted paths")
            for path, digest in freeze["files"].items():
                if path not in changes:
                    checked(ROOT / path, digest)
            freeze.update(commit=commit, files={path: sha(ROOT / path) for path in freeze["files"]})
            new_freeze = put("control/freeze.json", freeze)
            manifest.update(commit=commit, freeze_sha256=new_freeze)
            new_manifest = put("control/manifest.json", manifest)
            put(
                f"control/prelaunch_revisions/{new_freeze}.json",
                dict(
                    previous_manifest=old_manifest,
                    previous_freeze=old_freeze,
                    manifest=new_manifest,
                    freeze=new_freeze,
                    commit=commit,
                    changed=sorted(changes),
                    optimizer_updates=0,
                    dispatched_units=0,
                ),
            )


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["refreeze-unstarted"]:
        refreeze_unstarted()
    else:
        raise SystemExit("Expected prepare or refreeze-unstarted")
