"""Continue the sealed E6 experiment through its frozen runner in a new window."""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime

import psutil
from experiment_ops.core import checked, copy_verified, read, sha, within
from experiment_ops.native import controller_lock, register, verify_exit

from scripts import e6_coverage_ops as ops
from scripts import e6_entry_ops as entry_ops
from scripts import generalist_ops as store
from scripts.critic_binding import adapted, bind

OLD_PRIMARY, OLD_BACKUP, OLD_CONTROL = ops.PRIMARY, ops.BACKUP, ops.CONTROL
WINDOW = "E6_COVERAGE_20261110_NOON"
SUFFIX = "_NOON_20261110"
AUTH = "prompts/prompt180_E6_GUIDANCE_NOON_CONTINUATION.md"
SEAL = "cf7292c4fb85fc31efa97ac40d56314b896232324a181afb288d078c10ea0df8"
SELECTION = "46c8e3c7a8d6dfdbdde4be801381fd4771077e5c6f09bc7d7fe783b335fa4e7e"
MANIFEST = "eea62739b889dcfada8ab39d91bc228793479ffb7b6dd99c0ca68251babb0d33"
PREFIX = 167
STARTUP_GIB = 9
LIMITS = {
    "07:00": "11:35",
    "07:30": "11:48",
    "08:00": "11:53",
    "08:10": "11:56",
    "08:20": "11:58",
    "08:30": "12:00",
}


def bind_window():
    """Rebind only runner time, authority and storage in this dedicated process."""
    ops.WINDOW = WINDOW
    ops.PRIMARY = OLD_PRIMARY.with_name(OLD_PRIMARY.name + SUFFIX)
    ops.BACKUP = OLD_BACKUP.with_name(OLD_BACKUP.name + SUFFIX)
    ops.CONTROL = OLD_CONTROL.with_name(OLD_CONTROL.name + "_noon_20261110")
    ops.AUTH = AUTH
    ops.CUTS = {
        old: datetime.fromisoformat(f"2026-11-10T{new}:00+08:00").timestamp()
        for old, new in LIMITS.items()
    }
    ops.STAGES = {"controller", "safety", "paired", "score"}
    rebound = bind(
        store, CONTROL=ops.CONTROL, PRIMARY=ops.PRIMARY, BACKUP=ops.BACKUP, guard=ops.guard
    )
    rebound.authority_path.__defaults__ = (ops.PRIMARY,)
    rebound.check_capacity = ops.check_capacity
    rebound.put = adapted(
        store.put,
        rebound.__dict__,
        [
            (
                "    for root in (PRIMARY, BACKUP):",
                "    check_capacity(len(raw))\n    for root in (PRIMARY, BACKUP):",
            )
        ],
    )
    ops._store = rebound
    ops.put, ops.get, ops.save, ops.authority_sha = (
        rebound.put,
        rebound.get,
        rebound.save,
        rebound.authority_sha,
    )
    from scripts import e6_coverage_control as control
    from scripts import e6_entry_control as entry_control

    control.MODULE = "scripts.e6_coverage_noon"
    control.startup = adapted(
        entry_control.startup,
        {**control.startup.__globals__, "startup_gib": STARTUP_GIB},
        [("max(11.25 * 2**30,", "max(startup_gib * 2**30,")],
    )
    return control


def old_path(name, digest):
    a = checked(within(OLD_PRIMARY, name), digest)
    b = checked(within(OLD_BACKUP, name), digest)
    if os.path.samestat(a.stat(), b.stat()):
        raise ValueError(f"Sealed replicas alias: {name}")
    return b


def pair_prefix(selection, names):
    """Find an exact two-arm prefix in the sealed inventory."""
    expected = set()
    for index in range(PREFIX):
        root, repeat = divmod(index, 4)
        prefix = f"guidance/paired/{root:02}_{repeat}"
        expected.add(prefix + ".json")
        for side in ("P", "E"):
            expected.update(
                prefix + "_" + side + suffix
                for suffix in (
                    ".json",
                    ".pkl.gz",
                    "_intent.json",
                )
            )
    if {name for name in names if name.startswith("guidance/paired/")} != expected:
        raise ValueError("Sealed paired inventory differs from the authorized cursor")
    if len(selection["roots"]) != 96 or len(selection["pair_seeds"]) != 384:
        raise ValueError("Sealed root/seed counts differ")
    return expected


def prepare():
    from scripts.role_window_control import actual_context

    ctx = actual_context()
    if time.time() >= ops.CUTS["07:00"] or any(
        path.exists() for path in (ops.PRIMARY, ops.BACKUP, ops.CONTROL)
    ):
        raise ValueError("Noon identity exists or preparation cutoff")
    if ops.git("branch", "--show-current") != "codex/next-generation-ai" or ops.git(
        "diff", "--name-only", "HEAD", "--", "scripts", "experiment_ops", "src", AUTH, ops.SPEC
    ):
        raise ValueError("Noon work requires committed sources on the development branch")

    seal = read(old_path("control/seal.json", SEAL))
    if seal["status"] != "PARTIAL_DEADLINE" or seal["dispatch_allowed"] is not False:
        raise ValueError("Parent coverage window is not sealed at the authorized state")
    inventory = json.loads(
        old_path("control/inventory.json", seal["inventory_sha256"]).read_bytes()
    )
    files = {r["path"]: r for r in inventory}
    if len(files) != len(inventory):
        raise ValueError("Duplicate source inventory path")

    manifest = read(old_path(f"control/manifest_versions/{MANIFEST}.json", MANIFEST))
    selection = read(old_path(ops.SELECTION, SELECTION))
    pair_files = pair_prefix(selection, files)
    source_freeze = manifest["freeze_sha256"]
    freeze = read(old_path(f"control/freeze_versions/{source_freeze}.json", source_freeze))
    for path, digest in freeze["files"].items():
        checked(ops.ROOT / path, digest)
    entry_ops.verify_inputs()

    roots = [OLD_CONTROL, OLD_CONTROL.with_name(OLD_CONTROL.name + "_owner")]
    locks = [
        dict(path=str(path), sha256=sha(path))
        for root in roots
        for path in root.rglob("controller.lock")
    ]
    external = verify_exit(roots, locks)
    if external["status"] != "PASS":
        raise ValueError("Parent coverage still owns live processes")

    take = pair_files | {
        "control/input_inventory.json",
        ops.REPLAY_REPAIR,
        ops.QUAL,
        ops.SELECTION,
        "guidance/coverage/0.json",
        "guidance/coverage/1.json",
        "guidance/scenes.json",
        "guidance/root_seeds.json",
        "qualification/fixtures.json",
    }
    take.update(name for name in files if name.startswith("budget/"))
    for r in selection["roots"]:
        take.add(r["payload"])
        take.add(f"guidance/collection/attempt00/{r['game']:04}.json")
    total = sum(files[name]["size"] for name in take)
    ops.guard()
    for drive, keep in (("D:/", 30), ("F:/", 15)):
        if psutil.disk_usage(drive).free - total < keep * 2**30:
            raise OSError(f"Noon copy would cross disk reserve: {drive}")
    if total >= ops.CAP:
        raise OSError("Noon input exceeds storage cap")

    for root in (ops.PRIMARY, ops.BACKUP, ops.CONTROL):
        root.mkdir(parents=True, exist_ok=False)
    register(ops.CONTROL / "prepare")
    with controller_lock(ops.CONTROL):
        for name in sorted(take):
            ops.guard()
            digest = files[name]["sha256"]
            old_path(name, digest)
            for source, target in ((OLD_PRIMARY, ops.PRIMARY), (OLD_BACKUP, ops.BACKUP)):
                if copy_verified(within(source, name), within(target, name)) != digest:
                    raise ValueError(f"Noon source changed during copy: {name}")
        prepared = dict(
            parent_manifest=MANIFEST,
            parent_seal=SEAL,
            parent_inventory=seal["inventory_sha256"],
            selection=SELECTION,
            inherited_pairs=PREFIX,
            inherited_files=len(take),
            inherited_bytes=total,
            parent_external_exit=external,
        )
        lineage = ops.put("control/noon_lineage.json", prepared)
        commit = ops.git("rev-parse", "HEAD")
        extra = (AUTH, "scripts/e6_coverage_noon.py")
        for path in extra:
            checked(ops.ROOT / path, sha(ops.ROOT / path))
            ops.git("ls-files", "--error-unmatch", path)
        freeze_sha = ops.put(
            "control/freeze.json",
            dict(
                commit=commit,
                files=freeze["files"] | {name: sha(ops.ROOT / name) for name in extra},
            ),
        )
        new_manifest = manifest | dict(
            window=WINDOW,
            thread=os.environ["CODEX_THREAD_ID"],
            context=ctx,
            primary=str(ops.PRIMARY),
            backup=str(ops.BACKUP),
            control=str(ops.CONTROL),
            commit=commit,
            authorization_sha256=sha(ops.ROOT / AUTH),
            cuts=ops.CUTS,
            freeze_sha256=freeze_sha,
            parent_manifest=MANIFEST,
            lineage_sha256=lineage,
            startup_available_gib=STARTUP_GIB,
        )
        digest = ops.put("control/manifest.json", new_manifest)
        ops.put("control/status.json", dict(stage="NOON_PREPARED", dispatch_allowed=True))
        ops.admit("controller")
        print(json.dumps({"manifest": digest, **prepared}, ensure_ascii=False), flush=True)


def update_startup():
    """Accept the user's revised headroom only before any noon dispatch."""
    from scripts.role_window_control import actual_context

    actual_context()
    if time.time() >= ops.CUTS["07:00"]:
        raise TimeoutError("Noon engineering cutoff")
    owner = ops.CONTROL.with_name(ops.CONTROL.name + "_owner")
    scopes = [ops.CONTROL, owner]
    locks = [
        dict(path=str(path), sha256=sha(path))
        for scope in scopes
        for path in scope.rglob("controller.lock")
    ]
    external = verify_exit(scopes, locks)
    if external["status"] != "PASS":
        raise ValueError("First noon controller still owns live processes")
    with controller_lock(owner), controller_lock(ops.CONTROL):
        manifest = ops.get("control/manifest.json")
        freeze = ops.get("control/freeze.json")
        state = ops.get("control/status.json")
        if (
            manifest["startup_available_gib"] != 10
            or state["stage"] != "NOON_PREPARED"
            or ops.existing("control/seal.json")
            or any((ops.CONTROL / "tickets").glob("*.json"))
            or any((ops.BACKUP / "control/headroom").glob("*.json"))
        ):
            raise ValueError("Noon headroom revision requires zero dispatches")
        allowed = {AUTH, "scripts/e6_coverage_noon.py"}
        commit = ops.git("rev-parse", "HEAD")
        changes = set(ops.git("diff", "--name-only", freeze["commit"], commit).splitlines())
        if changes != allowed or ops.git("diff", "--name-only", "HEAD"):
            raise ValueError("Noon headroom revision has unexpected changes")
        for path, digest in freeze["files"].items():
            if path not in allowed:
                checked(ops.ROOT / path, digest)
        previous_manifest = ops.authority_sha("manifest")
        previous_freeze = ops.authority_sha("freeze")
        register(ops.CONTROL / "startup_revision")
        updated = ops.put(
            "control/freeze.json",
            dict(commit=commit, files=freeze["files"] | {p: sha(ops.ROOT / p) for p in allowed}),
        )
        digest = ops.put(
            "control/manifest.json",
            manifest
            | dict(
                commit=commit,
                authorization_sha256=sha(ops.ROOT / AUTH),
                freeze_sha256=updated,
                startup_available_gib=STARTUP_GIB,
            ),
        )
        ops.put(
            "control/noon_startup_revision.json",
            dict(
                previous_manifest=previous_manifest,
                previous_freeze=previous_freeze,
                new_manifest=digest,
                previous_gib=10,
                current_gib=STARTUP_GIB,
                prior_exit=external,
                new_dispatched_units=0,
                commit=commit,
            ),
        )
        ops.admit("controller")


if __name__ == "__main__":
    controller = bind_window()
    mode, *args = sys.argv[1:]
    if mode == "worker":
        controller.worker(args[0], args[1], list(map(int, args[2:])))
    elif not args and mode in {"prepare", "update-startup", "run", "seal", "witness", "supervise"}:
        commands = dict(
            prepare=prepare,
            run=controller.run,
            seal=controller.seal,
            witness=controller.witness_exit,
            supervise=controller.supervise,
        )
        commands["update-startup"] = update_startup
        commands[mode]()
    else:
        raise SystemExit("Expected prepare, supervise or an internal coverage command")
