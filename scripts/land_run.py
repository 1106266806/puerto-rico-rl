"""Guarded dispatch with native process tree supervision."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import psutil

from land_ops import (
    DIRS,
    DRAIN,
    HARD,
    ROOT,
    WIN,
    WINDOW,
    WORKERS,
    commit,
    encode,
    fetch,
    git,
    guard,
    native,
    pair,
    prepare,
    read,
    require,
    sha,
)

SCRIPT = "scripts/land_run.py"


def recovery(rev: str, production: bool) -> dict:
    paths = [
        *Path("scripts").glob("land_*.py"),
        Path("scripts/members_native.py"),
        Path("scripts/full_evolver_policy.py"),
        Path("scripts/sprint_features.py"),
        Path("scripts/sprint_inference.py"),
        Path("scripts/night_ensemble.py"),
        *Path("scripts").glob("r40_*.py"),
        Path("reports/report312_PUBLIC_LAND_MEMORY_DESIGN.md"),
        Path("docs/public-land-memory-astra-light.md"),
    ]
    protected = {p.as_posix(): sha(p.read_bytes()) for p in paths}
    if production:
        require(
            not git("diff", "HEAD", "--name-only")
            and git("branch", "--show-current") == "codex/land-night-1218",
            "git",
        )
        git("cat-file", "-e", "HEAD^{commit}")
        for name in protected:
            require(git("hash-object", name) == git("rev-parse", "HEAD:" + name), name)
    window = "runs/" + WIN + "_window/window.json"
    native.once(Path(window), encode(dict(window=WINDOW, stop_at=HARD, compute_finish_at=DRAIN)))
    protected[window] = sha(Path(window).read_bytes())
    plan = dict(
        workload="TRAINING",
        training_window_file=window,
        schema=2,
        night_id=WIN,
        phase="PRODUCTION" if production else "PREPRODUCTION",
        baseline_commit=git("rev-parse", "HEAD"),
        branch=git("branch", "--show-current"),
        repository=str(Path.cwd()),
        evidence="runs/" + WIN,
        diagnosis_state_roots=["runs/" + WIN + "_window"],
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
        command_seconds=36000,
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


def fault_test(rev: str) -> None:
    folder = DIRS[0] / "ops" / rev

    def test(role: str, limit: int = 40) -> int:
        return native.supervise([sys.executable, SCRIPT, role, rev], folder / role, DRAIN, limit)

    try:
        test("hang", 4)
    except ValueError as e:
        require(str(e) == "native timeout", "timeout")
    else:
        raise RuntimeError("timeout failed")
    require(test("interrupt") == 73, "fault exit")
    for role in ["diagnose", "repair", "validate", "restore"]:
        require(test(role) == 0, role)
    pair(f"engineering/{rev}/faults.json", encode(dict(timeout=True, missing=True, repaired=True)))


def check_exit(rev: str) -> float:
    floor = 9.0
    for layer in ["driver", "observer"]:
        e = json.loads(read(f"ops/{rev}/{layer}/closed.json"))
        require(e["empty"] and e["exit_code"] == 0, "unclean")
        for pid, created in e["population"].items():
            try:
                require(abs(psutil.Process(int(pid)).create_time() - created) > 0.001, "live")
            except psutil.NoSuchProcess:
                pass
        floor = max(floor, e["launch_gib"])
    return floor


def launch(mode: str, rev: str, prior: str) -> None:
    guard(True)
    require(mode in ("pilot", "qualify", "task") and rev.isalnum() and ROOT == Path.cwd(), "mode")
    with native.exclusive(DIRS[0] / "controller.lock"):
        folder = DIRS[0] / "ops" / rev
        require(not folder.exists(), "revision")
        plan = recovery(rev, mode == "task")
        prepare()
        floor = 9.0
        if mode != "pilot":
            floor = check_exit(prior)
            if mode == "qualify":
                require(len(json.loads(read(f"engineering/{prior}/pilot.json"))) == 16, "pilot")
            else:
                require(
                    json.loads(read(f"engineering/{prior}/pass.json"))["training"] == 144
                    and json.loads(read(f"engineering/{prior}/faults.json"))["repaired"],
                    "qualifications",
                )
                frozen = json.loads(read(f"ops/{prior}/plan.json"))
                require(plan["protected_files"] == frozen["protected_files"], "qualified tree")
                require(
                    sha(read(f"engineering/{prior}/identity.json"))
                    == json.loads(read("review.json"))["identity"],
                    "review",
                )
        require(psutil.virtual_memory().available >= floor * 2**30, "entry RAM")
        if mode != "task":
            used = sum(
                json.loads(p.read_bytes())["games"]
                for p in (DIRS[0] / "engineering").glob("*/reserved.json")
            )
            games = 16 if mode == "pilot" else 192
            require(used + games <= 256, "budget")
            pair(f"engineering/{rev}/reserved.json", encode(dict(games=games)))
        pair(
            f"ops/{rev}/freeze.json",
            encode(
                dict(
                    prior=prior,
                    mode=mode,
                    floor=floor,
                    workers=WORKERS,
                    inputs=sha(read("inputs.json")),
                    window=sha(read("window.json")),
                    plan=sha(read(f"ops/{rev}/plan.json")),
                    commit=plan["baseline_commit"],
                )
            ),
        )
        try:
            code = native.supervise(
                [sys.executable, "-u", SCRIPT, "observer", rev, mode],
                folder / "observer",
                HARD,
                36000,
            )
        finally:
            for p in folder.rglob("*"):
                if p.is_file():
                    pair(p.relative_to(DIRS[0]).as_posix(), p.read_bytes())
        sys.exit(code)


def main() -> None:
    role, rev = sys.argv[1:3]
    key = f"engineering/{rev}/partial"
    if role == "launch":
        launch(*sys.argv[2:])
    elif role == "observer":
        mode = sys.argv[3]
        sys.exit(
            native.supervise(
                [sys.executable, "-u", SCRIPT, mode, rev],
                DIRS[0] / "ops" / rev / "driver",
                DRAIN,
                36000,
                True,
            )
        )
    elif role == "hang":
        time.sleep(60)
    elif role == "interrupt":
        commit(key, dict(ok=True), True)
    elif role == "diagnose":
        try:
            fetch(key)
        except FileNotFoundError:
            return
        raise RuntimeError("missing accepted")
    elif role in ("repair", "validate", "restore"):
        require(fetch(key, role == "repair") == dict(ok=True), "partial")
    elif role in ("task", "qualify", "pilot"):
        with native.exclusive(DIRS[0] / "science.lock"):
            from land_train import qualify, study

            if role == "task":
                study(rev)
            else:
                fault_test(rev)
                qualify(rev, role)
    else:
        raise ValueError(role)


if __name__ == "__main__":
    main()
