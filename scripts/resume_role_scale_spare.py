"""Resume Report294 at idle priority, without modifying its historical registration."""

import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

import psutil

os.environ.update(
    CUDA_VISIBLE_DEVICES="", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"
)
psutil.Process().nice(psutil.IDLE_PRIORITY_CLASS)

import final_noon_scale as job  # noqa: E402

s, tr = job.s, job.tr
CONTROL = Path("spare")
FROZEN = "482e827ab2cfec458990566754908c40422b47721fe15be42ab61d9cd26916f5"
CAP = 7
STOP = s.BACKUP / job.RUN / CONTROL / "stop35"


def check_stop():
    if STOP.exists():
        raise InterruptedError("quota safety landing")


def capacity(cpu, ram, live):
    # Total load includes our active workers. Leave about five CPU equivalents free.
    available = live + int((82 - cpu) * psutil.cpu_count() / 100)
    if cpu > 90 or ram < 7.5:
        return 0
    return max(0, min(CAP, available, live + int((ram - 7.5) / 0.8)))


def initialize(commit, split):
    job.END = float(os.environ["PR_SPARE_END"])
    if psutil.Process().nice() != psutil.IDLE_PRIORITY_CLASS:
        raise RuntimeError("priority")
    if split == "confirm":
        job.confirm_init(commit)
    else:
        job.init(commit, split == "probe")


def unit(spec):
    if spec["split"] == "confirm":
        if not job.confirm_case(spec):
            raise TimeoutError("confirmation admission")
        return 5
    fn = job.probe_root if spec["split"] == "probe" else tr.collect_root
    return fn(spec)[0]


def collect(manifest, split):
    commit = manifest["commit"]
    specs = manifest["specs"][split]
    pending = []
    total = 0
    for spec in specs:
        row = tr.registered_case(spec, commit)
        if row is None:
            pending.append(spec)
        elif split == "train_add":
            tr.targets(row)
            total += 4 * len(row["root"]["legal"])
        elif split == "probe":
            s.rank_rows(row)
            total += 8 * len(row["root"]["legal"])
        else:
            total += len(row["arms"])
    done = len(specs) - len(pending)
    print(split, "restored", done, "of", len(specs), "forks/games", total, flush=True)
    if not pending:
        return
    pending.reverse()
    live = set()
    psutil.cpu_percent(0.5)
    with ProcessPoolExecutor(CAP, initializer=initialize, initargs=(commit, split)) as pool:
        while pending or live:
            check_stop()
            if time.time() + 310 >= job.END:
                raise TimeoutError("new supervision window needed")
            cpu = psutil.cpu_percent(0.25)
            ram = s.resources()["available_ram"] / 2**30
            target = capacity(cpu, ram, len(live))
            while pending and len(live) < target:
                live.add(pool.submit(unit, pending.pop()))
            if not live:
                time.sleep(5)
                continue
            ready, live = wait(live, timeout=4, return_when=FIRST_COMPLETED)
            for task in ready:
                total += task.result()
                done += 1
                if done % 8 == 0 or done == len(specs):
                    print(
                        time.strftime("%H:%M:%S"),
                        split,
                        done,
                        len(specs),
                        total,
                        "cpu",
                        cpu,
                        "ram",
                        round(ram, 1),
                        "limit",
                        target,
                        flush=True,
                    )


def execute():
    if capacity(98, 12, 6) or capacity(25, 7, 2) or capacity(0, 16, 0) != CAP:
        raise ValueError("resource guard test")
    s.RUN = job.RUN
    for root in (s.PRIMARY, s.BACKUP):
        job.checked(root / job.RUN / "control/freeze.json.gz", FROZEN)
    s.RUN = job.depth.PRIOR
    manifest = job.register()
    tr.PATHS += (
        "scripts/resume_role_scale_spare.py",
        "prompts/prompt225_FINAL_PROJECT_SPARE_CAPACITY.md",
    )
    head = tr.frozen_source()
    job.END = float(os.environ["PR_SPARE_END"])
    job.setup()
    s.save(
        CONTROL / f"{int(job.END)}.json.gz",
        dict(
            head=head, base=manifest["commit"], freeze=FROZEN, end=job.END, priority="idle", cap=CAP
        ),
    )
    data = job.depth.dataset()
    proof = job.depth.engineering(data, manifest["commit"])
    proof.pop("resource_snapshot")
    if proof != s.load(job.CONTROL / "qualification.json.gz"):
        raise ValueError("engineering requalification")
    for level in (1, 2):
        ends = s.load(Path(f"level{level}/trained.json.gz"))["ends"]
        if len(ends) != 6:
            raise ValueError("missing historical endpoints")
        for row in ends:
            for root in (s.PRIMARY, s.BACKUP):
                job.checked(root / job.RUN / row["path"], row["sha256"])
            job.model_at(row["arm"], row["replica"], 2048, level)
    print("qualification passed", head, flush=True)
    if "--qualify" in sys.argv:
        return
    collect(manifest, "train_add")
    check_stop()
    original_fit = tr.fit

    def guarded_fit(*args, **kwargs):
        check_stop()
        return original_fit(*args, **kwargs)

    tr.fit = guarded_fit
    if not job.fit(data, 4, manifest):
        raise TimeoutError("training incomplete")
    collect(manifest, "probe")
    check_stop()
    job.evaluate(manifest)
    if s.load(job.CONTROL / "probe.json.gz")["passed"]:
        collect(manifest, "confirm")
        job.confirm(manifest)


if __name__ == "__main__":
    if "--inside-job" in sys.argv:
        try:
            execute()
        except InterruptedError:
            if not STOP.exists():
                raise
            print("quota stop, all active units drained")
    else:
        s.RUN = job.RUN
        end = time.time() + 86400
        os.environ["PR_SPARE_END"] = str(end)
        with job.controller_lock(s.BACKUP / job.RUN):
            tr.supervise(end, entrypoint=__file__, stage=CONTROL, label="scale_idle")
