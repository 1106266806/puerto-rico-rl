"""Isolated E6 student-query experiment identity and immutable dual storage."""

# ruff: noqa: E402 -- explicit repository bootstrap before project imports.

from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import checked, copy_verified, sha

from scripts import generalist_ops as old
from scripts.critic_binding import bind

TASK = "EXPERT_POOL_E6_STUDENT_IMITATION_01"
WINDOW = "E6_IMITATION_20261108_20261109_0830"
CONTROL = ROOT / "runs/engineering_validation/e6_student_imitation_01"
PRIMARY = Path("D:/PuertoRicoArtifacts") / TASK
BACKUP = Path("F:/PuertoRicoArtifactBackup") / TASK
EXPERTS = Path("D:/PuertoRicoArtifacts/EXPERT_POOL_P0P1_01")
EXPERT_BACKUP = Path("F:/PuertoRicoArtifactBackup/EXPERT_POOL_P0P1_01")
PYTHON = ROOT / ".venv/gpu/Scripts/python.exe"


def cutoff(clock):
    return datetime.fromisoformat(f"2026-11-09T{clock}:00+08:00").timestamp()


def guard():
    import psutil

    if time.time() >= cutoff("08:10"):
        raise TimeoutError("E6 writer cutoff")
    for drive, minimum in [("C:/", 15), ("D:/", 30), ("F:/", 15)]:
        if psutil.disk_usage(drive).free < minimum * 2**30:
            raise OSError("E6 disk reserve: " + drive)


_store = bind(old, CONTROL=CONTROL, PRIMARY=PRIMARY, BACKUP=BACKUP, guard=guard)
_store.authority_path.__defaults__ = (PRIMARY,)
put, get = _store.put, _store.get
save, load = _store.save, _store.load
authority_sha, authority_path = _store.authority_sha, _store.authority_path


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, encoding="utf8").strip()


def prepare():
    from scripts import critic_ops
    from scripts.role_window_control import actual_context

    context = actual_context()
    guard()
    if time.time() >= cutoff("07:00") or any(p.exists() for p in [PRIMARY, BACKUP, CONTROL]):
        raise ValueError("E6 identity already used or repair cutoff")
    if git("branch", "--show-current") != "codex/next-generation-ai":
        raise ValueError("unexpected development branch")
    for p in [PRIMARY, BACKUP, CONTROL / "requests"]:
        p.mkdir(parents=True, exist_ok=False)
    inputs = []
    parents = critic_ops.registry()["parents"]
    for name, row in parents.items():
        source = critic_ops.PRIMARY / "inputs" / f"{name}.pkl.gz"
        checked(source, row["sha256"])
        checked(Path(row["path"]), row["sha256"])
        for target in [PRIMARY / "inputs" / source.name, BACKUP / "inputs" / source.name]:
            copy_verified(source, target)
        inputs.append(dict(name=name, sha256=row["sha256"]))
    from puerto_rico.bots.expert_pool.assets import verify

    verify(EXPERTS)
    verify(EXPERT_BACKUP)
    files = [
        p
        for p in EXPERTS.rglob("*")
        if p.is_file()
        and ("inputs" in p.parts or p.name == "expert_manifest.json")
        and "__pycache__" not in p.parts
        and p.suffix != ".pyc"
    ]
    for p in files:
        checked(EXPERT_BACKUP / p.relative_to(EXPERTS), sha(p))
        if os.path.samestat(p.stat(), (EXPERT_BACKUP / p.relative_to(EXPERTS)).stat()):
            raise ValueError("expert input replicas alias")
    put(
        "control/input_inventory.json",
        dict(
            parents=inputs,
            experts=[dict(path=p.relative_to(EXPERTS).as_posix(), sha256=sha(p)) for p in files],
        ),
    )
    put(
        "control/manifest.json",
        dict(
            task=TASK,
            window=WINDOW,
            context=context,
            thread=os.environ["CODEX_THREAD_ID"],
            primary=str(PRIMARY),
            backup=str(BACKUP),
            control=str(CONTROL),
            pending=str(CONTROL / "requests"),
            source_commit=git("rev-parse", "HEAD"),
            authorization="prompts/prompt171_E6_STUDENT_IMITATION_IMPLEMENTATION.md",
            authorization_sha256=sha(
                ROOT / "prompts/prompt171_E6_STUDENT_IMITATION_IMPLEMENTATION.md"
            ),
            protocol="docs/e6-student-guidance-imitation-protocol.md",
            protocol_sha256=sha(ROOT / "docs/e6-student-guidance-imitation-protocol.md"),
            cuts={
                k: cutoff(v)
                for k, v in dict(
                    repair="07:00",
                    science="07:30",
                    report="08:00",
                    writer="08:10",
                    witness="08:20",
                    hard="08:30",
                ).items()
            },
            created=time.time(),
        ),
    )
    freeze()
    put(
        "control/status.json",
        dict(
            stage="G0_ENGINEERING",
            formal_games=0,
            formal_updates=0,
            ppo_updates=0,
            teacher_queries=0,
        ),
    )


def freeze():
    if git("diff", "--name-only", "HEAD", "--", "src", "scripts", "experiment_ops"):
        raise ValueError("execution sources contain uncommitted modifications")
    names = git("ls-files", "src", "scripts", "experiment_ops").splitlines()
    names = [n for n in names if n.endswith(".py")]
    names += [
        "prompts/prompt171_E6_STUDENT_IMITATION_IMPLEMENTATION.md",
        "docs/e6-student-guidance-imitation-protocol.md",
    ]
    inventory = []
    for name in names:
        inventory.append(dict(path=name, sha256=sha(ROOT / name)))
    put("control/freeze.json", dict(commit=git("rev-parse", "HEAD"), files=inventory))


def freeze_check():
    guard()
    for row in get("control/freeze.json")["files"]:
        checked(ROOT / row["path"], row["sha256"])


if __name__ == "__main__":
    if sys.argv[1:] != ["prepare"]:
        raise ValueError("only explicit prepare is implemented at G0")
    prepare()
    print("PREPARED", authority_sha("manifest"), flush=True)
