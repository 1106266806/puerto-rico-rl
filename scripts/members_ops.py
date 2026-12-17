"""Independent read-only evaluation window. No old launch or writes."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

import psutil

import members_native as base
from n09_random_evolver import UX
from r40_plan import ASSETS, ROOTS, profiles, require, sha


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True, timeout=60).strip()


ID = "PR_EVOLVER_R40_MEMBERS_01"
WIN = "MEMBERS_20261217T171400_CN"
OLD = [r / "PR_EVOLVER_R40_01" for r in ROOTS]
DIRS = [r / ID for r in ROOTS]
base.DIRS = DIRS
base.ORIGIN = max(1797424134.259346, time.time() - time.monotonic())
now, encode, pair, read, supervise = base.now, base.encode, base.pair, base.read, base.supervise
START = base.boundary("17:14")
STOP, DRAIN, HARD, SEAL = [START + 60 * m for m in [320, 330, 335, 350]]
MAIN = ["L1", "L2", "L3", "N"]
DUO = ["P12", "P13", "P23"]
BATCH = "ABCDEFGHIJKL"
STAGES = [(list(BATCH), MAIN), (list("ABCD"), DUO), (["E6"], MAIN)]
ZIP = "6174618c025e7d0f2daf47443b81ac4d9a26e916aa995c2907202b39f6df5ba0"
SCRIPT = "scripts/members_run.py"
os.environ.update(
    OMP_NUM_THREADS="1",
    MKL_NUM_THREADS="1",
    OPENBLAS_NUM_THREADS="1",
    NUMEXPR_NUM_THREADS="1",
    CUDA_VISIBLE_DEVICES="",
    PYTHONUTF8="1",
    PYTHONDONTWRITEBYTECODE="1",
)


def guard(dispatch: bool = False) -> None:
    require(now() < (STOP if dispatch else DRAIN), "deadline")
    require(psutil.virtual_memory().available >= 6 * 2**30, "RAM")
    for drive, g in zip("CDF", [15, 30, 15], strict=True):
        require(shutil.disk_usage(drive + ":/").free >= g * 2**30, drive)


def case(b: str, i: int) -> dict:
    def h(k: str) -> str:
        return sha(f"{ID}/{b}/{i}/{i % 4}/{k}".encode())

    return dict(
        index=i,
        seat=i % 4,
        seed=int(h("game")[:15], 16),
        sampling_seed=int(h("policy")[:15], 16),
        namespace=h("opponents"),
        lineup=[6] * 3 if b.endswith("E6") else None,
    )


def old(name: str) -> bytes:
    a, b = [r / name for r in OLD]
    raw = a.read_bytes()
    require(raw == b.read_bytes() and not a.samefile(b), name)
    return raw


def prepare() -> None:
    guard(True)
    require(json.loads(read("window.json"))["window"] == WIN, "window")
    require(
        not git(
            "diff",
            "8d338a3",
            "--name-only",
            "--",
            "src",
            "scripts/sprint_features.py",
            "scripts/full_evolver_policy.py",
            "scripts/sprint_inference.py",
        ),
        "engine",
    )
    bundle = old("N_research.zip")
    require(len(bundle) == 2107369 and sha(bundle) == ZIP, "package")
    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        hashes = json.loads(z.read("sha256.json"))
        members = json.loads(z.read("N.json"))["members"]
        for name, digest in hashes.items():
            raw = z.read(name)
            require(sha(raw) == digest and Path(name).name == name, name)
            if name.endswith(".py"):
                require(raw == (Path("scripts") / name).read_bytes(), name)
            pair("cold/" + name, raw)
        encoder = (
            z.read("full_evolver_policy.py")
            .decode("utf-8-sig")
            .split("class Policy(nn.Module):")[0]
        )
        pair(
            "cold/visible_encoder.py",
            encoder.replace("import torch", "").replace("from torch import nn", "").encode(),
        )
        for j, (path, digest) in enumerate(members, 1):
            raw = old(path)
            require(
                path == f"FCT/study/L{j}/inference.pt"
                and len(raw) == 767395
                and sha(raw) == digest == hashes[f"L{j}.pt"],
                path,
            )
    raw = old("inputs/manifest.json")
    require(
        sha(raw) == "bcdf0650f888bbac60441534c2da3b5b3574c8d80b115688fdb00a3bc80a255e", "manifest"
    )
    files = json.loads(raw)["files"]
    for name, digest in files.items():
        path = (
            ASSETS / name
            if "/" in name
            else UX / "src/puerto_rico/server" / name
            if name.startswith("battle_")
            else Path("src/puerto_rico/bots/expert_pool/assets.py")
            if name == "assets.py"
            else Path("scripts") / name
            if name.endswith(".py")
            else Path("docs" if name.startswith("evolver") else "reports") / name
        )
        data = old(("inputs/assets/" if "/" in name else "inputs/") + name)
        require(sha(data) == digest and data == path.read_bytes(), name)
    require(len(profiles()["hashes"]) == 2000, "profiles")
    plans = {b: [case(b, i) for i in range(512)] for b in [*BATCH, "E6"]}
    plans.update({b: [case(b, i) for i in range(4)] for b in ["PROBE", "PROBEE6"]})
    used = set()

    def collect(x: Any) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("seed", "sampling_seed", "namespace"):
                    used.add(v)
                else:
                    collect(v)
        elif isinstance(x, list):
            for y in x:
                collect(y)

    ledger = json.loads(old("night_manifest.json"))
    previous = {}
    for name in ledger:
        if name == "inputs/schedule.json" or "/plan" in name and name.endswith(".json"):
            data = old(name)
            require(sha(data) == ledger[name], name)
            previous[name] = ledger[name]
            collect(json.loads(data))
    require(
        {"inputs/schedule.json", "Rep/plan.json", "Rep/plan02.json", "FCT/plan.json"}
        <= previous.keys(),
        "old domains",
    )
    for group in plans.values():
        for p in group:
            for k in ("seed", "sampling_seed", "namespace"):
                require(p[k] not in used, "collision")
                used.add(p[k])
    pair(
        "inputs.json",
        encode(
            dict(
                files=files,
                weights=hashes,
                previous=previous,
                package=ZIP,
                schedule=pair("schedule.json", encode(plans)),
            )
        ),
    )
    print("inputs OK", previous.keys(), flush=True)


def recovery(rev: str, production: bool) -> dict:
    paths = [
        *Path("scripts").glob("members_*.py"),
        Path("tests/test_members_window.py"),
        *Path("scripts").glob("r40_*.py"),
        Path("reports/report311_R40_MEMBER_ABLATION_DESIGN.md"),
        Path("docs/evolver-r40-members-handoff.md"),
        Path("prompts/prompt255_R40_MEMBERS_EXECUTION.md"),
    ]
    protected = {p.as_posix(): sha(p.read_bytes()) for p in paths}
    if production:
        require(
            not git("diff", "HEAD", "--name-only")
            and git("branch", "--show-current") == "codex/next-generation-ai",
            "git",
        )
        git("cat-file", "-e", "HEAD^{commit}")
        for name in protected:
            require(git("hash-object", name) == git("rev-parse", "HEAD:" + name), name)
    plan = dict(
        schema=2,
        night_id=WIN,
        phase="PRODUCTION" if production else "PREPRODUCTION",
        baseline_commit=git("rev-parse", "HEAD"),
        branch=git("branch", "--show-current"),
        repository=str(Path.cwd()),
        evidence="runs/" + WIN,
        diagnosis_state_roots=["PuertoRicoArtifactBackup/" + ID],
        repair_files=[],
        protected_files=protected,
        max_attempts_per_issue=10,
        issues={
            "receipt": dict(
                impact="ENGINEERING",
                repair_kind="TRANSIENT",
                definition="interrupted publication with one verified receipt",
            )
        },
        commands={
            k: [sys.executable, SCRIPT, k, rev]
            for k in ("task", "diagnose", "repair", "validate", "restore")
        },
        work_deadline=DRAIN,
        hard_deadline=HARD,
        command_seconds=20000,
    )
    name = "ops/" + rev + "/plan.json"
    pair(name, encode(plan))
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from scripts.night_recovery import load_plan;"
            "from pathlib import Path;import sys;load_plan(Path(sys.argv[1]))",
            str(DIRS[0] / name),
        ],
        timeout=40,
        check=True,
    )
    return plan
