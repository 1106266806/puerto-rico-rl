"""Common identity, deterministic domains, dual receipts and absolute safety cutoff."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

import psutil

import n09_random_evolver as pilot
import scale_full_evolver as prev
from n09_random_evolver import ROOT, require

store = prev.store
RUN = "FULL_POLICY_20261215_2310"
store.RUN = RUN
DOC = "prompts/prompt231_FULL_POLICY_STRENGTH_SPRINT.md"
FILES = list(
    dict.fromkeys(
        prev.train.FILES
        + prev.FILES
        + [DOC, "scripts/sprint_core.py", "scripts/training_process_safety.py"]
    )
)
END = datetime.fromisoformat("2026-12-15T23:07:00+08:00").timestamp()
STOP = END - 120
COUNTS = dict(experts=768, dev=64, blind=256, ppo=256)
B_SHA = "5cd0b8efcbe45483d4367eb6134d7d5cce5a0873a182588c008ced2224567c19"
sys.path.insert(0, str(ROOT))


def setup(gpu: bool = False) -> None:
    os.environ.update(
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        CUBLAS_WORKSPACE_CONFIG=":4096:8",
        PYTHONDONTWRITEBYTECODE="1",
    )
    if not gpu:
        os.environ["CUDA_VISIBLE_DEVICES"] = ""


def guard(gpu: bool = False, seconds: int = 15) -> None:
    waited = False
    while True:
        require(time.time() + seconds < STOP, "safety cutoff")
        for disk, gb in zip("CDF", (15, 30, 15), strict=True):
            require(shutil.disk_usage(disk + ":/").free >= gb * 2**30, "disk reserve " + disk)
        ok = psutil.virtual_memory().available >= 6 * 2**30
        if gpu:
            import torch

            ok = ok and torch.cuda.mem_get_info()[0] >= 1.5 * 2**30
        if ok:
            return
        if not waited:
            print("waiting for memory", flush=True)
            waited = True
        time.sleep(3)


def schedule() -> dict:
    data = prev.Expanded()
    prior = [p for _, _, p in data.sources] + sum(data.plans().values(), [])
    out = {key: [prev.spec(RUN, key, i) for i in range(n)] for key, n in COUNTS.items()}
    for i, p in enumerate(out["ppo"]):
        p["sampling_seed"] = int(store.sha(f"{RUN}/sampling/{i}".encode())[:15], 16)
    all_cases = prior + sum(out.values(), [])
    for field in ("seed", "namespace"):
        require(len({p[field] for p in all_cases}) == len(all_cases), "domain overlap " + field)
    return out


def freeze(unit: str, extra: list[str], info: dict) -> str:
    files = list(dict.fromkeys(FILES + extra))
    code = pilot.source(ROOT, files)
    name = "identity/" + unit
    current = store.record(name)
    if current is not None:
        subprocess.run(
            ["git", "diff", "--exit-code", current["code"], code, "--", *files],
            check=True,
            cwd=ROOT,
            timeout=30,
        )
        code = current["code"]
    store.record(name, dict(code=code, files=files, run=RUN, cutoff=END, info=info))
    print(unit, code[:9], "frozen", flush=True)
    return code


def launch() -> None:
    """Enclose this task's subprocess tree in a private kill-on-close Windows Job."""
    from experiment_ops.native import Job, controller_lock

    names = {"data", "cache", "train", "eval", "ppo", "audit", "analysis", "extra"}
    label = sys.argv[1]
    require(label in names, "unknown stage")
    path = "scripts/sprint_" + label + ".py"
    guard()
    pilot.source(ROOT, FILES + [path])
    setup(label in {"train", "ppo", "extra"})
    root = store.ROOTS[1] / RUN / "control" / label
    with controller_lock(root):
        start = time.time()
        job = Job()
        proc = None
        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", "-u", path, *sys.argv[2:]],
                cwd=ROOT,
                creationflags=0x00000004,
            )
            job.resume(proc)
            stop = time.monotonic() + END - start
            while proc.poll() is None:
                if time.time() >= END or time.monotonic() >= stop:
                    raise TimeoutError("external cutoff")
                time.sleep(0.25)
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
            job.close()
            if proc is not None:
                code = proc.wait(timeout=5)
                store.record(
                    f"control/{label}/{int(start * 1000)}",
                    dict(
                        command=sys.argv[1:],
                        started=start,
                        finished=time.time(),
                        exit_code=code,
                        closed=True,
                    ),
                )
                print(label, "exit", code, "seconds", round(time.time() - start), flush=True)
        raise SystemExit(code)


if __name__ == "__main__":
    launch()
