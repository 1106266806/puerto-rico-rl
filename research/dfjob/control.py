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
    read,
    require,
    sha,
)

WINDOW_SHA = "a319694dac0ad21cf9ebc3e98a460ed28daa1e4954fa3cb38c2e49ce05483e10"
SCRIPT = "research/dfjob/control.py"


def recovery(rev: str, production: bool) -> dict:
    paths = [
        *Path("research/dfjob").glob("*.py"),
        *Path("research/dfextra").glob("*.py"),
        *Path("research/dfshort").glob("*.py"),
        *Path("research/dfrep").glob("*.py"),
        *Path("research/dfb").glob("*.py"),
        *Path("research/df85").glob("*.py"),
        *Path("research/df84").glob("*.py"),
        *Path("research/df").glob("*.py"),
        Path("docs/c10-df-replication.md"),
        Path("prompts/prompt268_C10_DF_REPLICATION_HANDOFF.md"),
        *Path("research/economy").glob("*.py"),
        *[Path(f"scripts/scale_{s}.py") for s in ("control", "freeze", "source", "resume")],
        Path("reports/report322_C10_ECONOMY_DESIGN.md"),
        Path("research/economy/columns.md"),
        *Path("scripts").glob("land_*.py"),
        Path("scripts/members_native.py"),
        *Path("src/puerto_rico").rglob("*.py"),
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
            and git("branch", "--show-current") == "codex/df-rep-1227",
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
        command_seconds=int(HARD - native.now()),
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


def verify_manifest(path: Path, plan: dict) -> None:
    from land_ops import WINDOW

    name = path.parent.name
    if name in ("r01", "r02"):
        require(
            plan["phase"] == "PREPRODUCTION"
            and read(f"ops/{name}/plan.json")
            == (DIRS[0].parent / WINDOW["parent"] / f"ops/{name}/plan.json").read_bytes()
            == (DIRS[1].parent / WINDOW["parent"] / f"ops/{name}/plan.json").read_bytes(),
            "historical pilot",
        )
        check_exit(name)
        return
    if name == "xt02":
        require(
            sha(read("ops/xt02/plan.json"))
            == "ca721d02b3a67fac78519e546d64d36fb2d3c0b5a939ecca513945fbffef7127"
            and all(list((d / "ops/xt02").iterdir()) == [d / "ops/xt02/plan.json"] for d in DIRS),
            "unlaunched registration",
        )
    for k, h in plan["protected_files"].items():
        if name == "xt02" and k in ("research/df84/control.py", "research/df84/loop.py"):
            b = subprocess.check_output(["git", "show", plan["baseline_commit"] + ":" + k])
            require(h in (sha(b), sha(b.replace(b"\n", b"\r\n"))), "historical check")
        else:
            require(sha(Path(k).read_bytes()) == h, "frozen " + k)


def launch(mode: str, rev: str, prior: str = "-") -> None:

    guard(True)
    prod = mode == "task"
    require(mode in ("task", "qualify", "pilot") and rev.isalnum() and Path.cwd() == ROOT, "mode")
    import land_ops as o

    require(
        sha(read("window.json")) == WINDOW_SHA
        and WINDOW["parent_sha"]
        == "f644f0ac63eaa18937463dffc08700139b096bf221bd6b932e30ba722f0e2f85",
        "window",
    )
    data = json.loads(read("inputs.json"))
    require(
        data["rules"] == json.loads(encode(o.rules()))
        and data["parents"] == sha(read("parents.json"))
        and data["plan"] == sha(read("schedule.json")),
        "inputs",
    )
    pre = json.loads(read("checks/streams.json"))
    require(
        pre["schedule"] == data["plan"]
        and all(sha(Path(path).read_bytes()) == h for path, h in pre["imports"].items()),
        "dependencies",
    )
    with native.exclusive(DIRS[0] / "controller.lock"):
        root = DIRS[0] / "ops" / rev
        require(not root.exists(), "revision")
        import extra

        require(
            prod
            and prior == "q01"
            and (
                (rev.startswith("rep84") and WORKERS == 1)
                or (rev in extra.RUNS and WORKERS == extra.RUNS[rev][0])
            ),
            "REP",
        )
        check_exit("rep8403")
        require(
            rev.startswith("rep84")
            and json.loads(read("recovery/rep8404.json"))["exit"]
            == sha(read("ops/rep8404/observer/closed.json")),
            "failure evidence",
        )
        require(
            json.loads(read("checks/training.json")) == dict(batches=3072, games=49152), "training"
        )
        require(json.loads(read("checks/FIX.json"))["count"] == 71680, "FIX")
        for previous_plan in (DIRS[0] / "ops").glob("*/plan.json"):
            original = json.loads(read(previous_plan.relative_to(DIRS[0]).as_posix()))
            verify_manifest(previous_plan, original)
        import subprocess as sp

        require(
            int(
                sp.check_output(
                    ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                    timeout=15,
                ).splitlines()[0]
            )
            >= 2048,
            "gpu",
        )
        from memory import startup_bytes

        floor = (
            startup_bytes(
                extra.estimate(WORKERS) if rev in extra.RUNS else 776208384, workers=WORKERS
            )
            / 2**30
        )
        require(json.loads(read("recovery/tiers.json"))["eligible"] == [1, 3, 7], "gate")
        if prod:
            import budget

            require(json.loads(read(f"checks/{prior}.json"))["eval"] == 224, "independent")
            require(read(f"engineering/{prior}/ledger.json") == encode(budget.gate()), "budget")
            check_exit(prior)
            require(
                json.loads(read(f"engineering/{prior}/pass.json"))
                == {"training": 1152, "evaluation": 224}
                and json.loads(read(f"engineering/{prior}/faults.json"))["repaired"],
                "qualification",
            )
        for previous in (DIRS[0] / "ops").glob("*/observer/closed.json"):
            entry = json.loads(read(previous.relative_to(DIRS[0]).as_posix()))
            require(entry["empty"], "tree")

        lows = []
        for _ in range(10):
            lows.append(psutil.virtual_memory().available)
            require(psutil.virtual_memory().available >= floor * 2**30, "memory")
            time.sleep(1)
        require(psutil.virtual_memory().available >= floor * 2**30, "memory")
        for f in (DIRS[0] / "pause").glob("*/released.json"):
            released = json.loads(read(f.relative_to(DIRS[0]).as_posix()))
            require(native.now() >= released["earliest"], "wait")
        require(
            data["protocol"] == sha(Path("docs/c10-df-replication.md").read_bytes()), "protocol"
        )
        plan = recovery(rev, prod)
        if prod:
            require(
                json.loads(read(f"ops/{prior}/plan.json"))["protected_files"]
                == {
                    k: v
                    for k, v in plan["protected_files"].items()
                    if not k.startswith(
                        (
                            "research/df84/",
                            "research/df85/",
                            "research/dfb/",
                            "research/dfrep/",
                            "research/dfjob/",
                            "research/dfextra/",
                            "research/dfshort/",
                            "runs/",
                        )
                    )
                }
                | {
                    "runs/DF_1227_0019_window/window.json": sha(
                        Path("runs/DF_1227_0019_window/window.json").read_bytes()
                    )
                },
                "freeze",
            )
        else:
            import budget

            pair(f"engineering/{rev}/opening.json", encode(budget.report()))
        pair(
            f"ops/{rev}/freeze.json",
            encode(
                dict(
                    mode=mode,
                    commit=git("rev-parse", "HEAD"),
                    floor=floor,
                    workers=WORKERS,
                    prior=prior,
                )
            ),
        )
        require(psutil.virtual_memory().available >= floor * 2**30, "memory")
        try:
            pair(
                f"ops/{rev}/cold.json",
                encode(
                    dict(samples=lows, at=native.now(), instant=psutil.virtual_memory().available)
                ),
            )
            check_exit("rep8402")
            if rev in extra.RUNS:
                extra.register(rev)
            code = native.supervise(
                [sys.executable, "-u", SCRIPT, "observer", rev, mode],
                root / "observer",
                HARD,
                HARD - native.now(),
            )
        finally:
            for p in root.rglob("*"):
                if p.is_file():
                    pair(p.relative_to(DIRS[0]).as_posix(), p.read_bytes())
        if (DIRS[0] / f"pause/{rev}/drained.json").exists():
            check_exit(rev)
            rec = json.loads(read(f"pause/{rev}/drained.json"))
            at = native.now()
            pair(
                f"pause/{rev}/released.json",
                encode(dict(at=at, earliest=at + rec["request"]["wait"], position=rec["position"])),
            )
        if code == 0:
            check_exit(rev)
            if rev in extra.RUNS:
                print(extra.grade(rev), flush=True)
            print("released", rev, flush=True)
        sys.exit(code)


def main() -> None:
    role, rev = sys.argv[1:3]
    key = f"engineering/{rev}/partial"
    if role == "pause":
        require(
            (DIRS[0] / f"ops/{rev}/driver/launch.json").exists()
            and not (DIRS[0] / f"ops/{rev}/driver/closed.json").exists(),
            "active",
        )
        pair(
            f"pause/{rev}/request.json",
            encode(dict(wait=max(0, int(sys.argv[3])), reason="foreground")),
        )
    elif role == "launch":
        launch(*sys.argv[2:])
    elif role == "observer":
        mode = sys.argv[3]
        sys.exit(
            native.supervise(
                [sys.executable, "-u", SCRIPT, mode, rev],
                DIRS[0] / "ops" / rev / "driver",
                DRAIN,
                DRAIN - native.now(),
                True,
            )
        )
    elif role == "cold":
        from loop import start
        from network import restore

        start()
        rec = json.loads(read("recovery/p03-diagnosis.json"))
        v = fetch("train/2/F2/073")
        path, h = v["model"]
        raw = read(path)
        require(
            h == sha(raw) == rec["sha"] and v["parent"] == fetch("train/2/F2/072")["model"][1],
            "checkpoint",
        )
        _, _, c = restore(raw, 2, "F2", 73)
        require(c["cursor"] == 11408 and not fetch("train/2/F2/074"), "cursor")
        pair("recovery/cold73.json", encode(dict(steps=c["steps"], cursor=c["cursor"], model=h)))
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
            from loop import pilot, qualify

            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
            if role in ("qualify", "pilot"):
                fault_test(rev)
                import budget

                try:
                    (qualify if role == "qualify" else pilot)(rev)
                except Exception as exc:
                    pair(
                        f"engineering/{rev}/failure.json",
                        encode(
                            dict(kind=type(exc).__name__, message=str(exc)[:500], at=native.now())
                        ),
                    )
                    raise
                finally:
                    pair(f"engineering/{rev}/closing.json", encode(budget.report()))
            else:
                import extra

                if rev in extra.RUNS:
                    extra.run(rev)
                    return
                from finalrun import run

                run(rev)
    else:
        raise ValueError(role)


if __name__ == "__main__":
    main()
