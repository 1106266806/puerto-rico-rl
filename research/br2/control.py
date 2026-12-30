# ruff: noqa: E402, I001
import sys
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "br"))
import subprocess

from land_ops import (
    DIRS,
    HARD,
    STOP,
    G,
    datetime,
    get,
    guard,
    json,
    math,
    native,
    now,
    psutil,
    read,
    require,
    save,
    sha,
    time,
)
from unit import exists, fetch, schedule, tasks

GiB = 2**30
tiers = [1, 3, 5, 7, 9]


def base(w):
    return {1: 6, 3: 8, 5: 10, 7: 12, 9: 12}[w]


def floor(w, peak):
    return max(base(w), 4 + math.ceil(peak * 4) / 4)


def avail():
    return psutil.virtual_memory().available / G


def paused():
    return exists("pause") or now() >= STOP


from experiment_ops.core import Refused

RETRY = "train/1/G/013"


def population(query):
    # Process creation/exit may race the Windows assigned-count snapshot.
    end = time.monotonic() + 0.05
    while True:
        try:
            return query()
        except Refused as e:
            if str(e) != "incomplete native Job population" or time.monotonic() >= end:
                raise
            require(avail() >= 4 and now() < HARD, "guard")
            time.sleep(0.001)


class VerifiedJob(native.Job):
    def pids(self):
        return population(super().pids)


def watch(key, argv, timeout=850, code=0):
    guard(True)
    require(not paused(), "paused")
    job = VerifiedJob()
    start = now()
    peak = 0
    low = avail()
    pids = set()
    rc = None
    try:
        p = subprocess.Popen(
            [sys.executable, "-B", "research/br2/unit.py", argv], creationflags=0x08004004
        )
        job.resume(p)
        while True:
            current = job.pids()
            pids.update(current)
            size = psutil.Process().memory_info().rss
            for pid in current:
                try:
                    size += psutil.Process(pid).memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            peak = max(peak, size / G)
            low = min(low, avail())
            require(low >= 4 and now() < HARD, "hard")
            if now() - start >= timeout:
                require(argv == "testjob" and len(current) >= 2, "timeout")
                break
            rc = p.poll()
            if rc is not None and not current:
                break
            time.sleep(0.06)
    finally:
        job.close()
        if "p" in locals():
            p.wait(10)
        record = dict(
            key=key,
            start=start,
            elapsed=now() - start,
            peak=peak,
            low=low,
            pids=sorted(pids),
            rc=rc,
            empty=True,
        )
        save(f"monitor/{key}-{int(start * 1000)}.json", record)
    require(rc == code, f"exit {rc}")
    return record


def run(key, spec, w):
    prior = fetch(key)
    if prior:
        require(prior["spec"] == spec, "resume spec")
        return prior
    n = len(tasks(spec))
    section = key.split("/")[0]
    if section in ["check", "compare", "recover", "fault"]:
        limit = dict(check=160, compare=120, recover=288, fault=192)[section]
        names = {
            p.relative_to(root).as_posix()
            for root in DIRS
            for p in (root / section).rglob("*.reserve")
        }
        used = sum(get(k)["count"] for k in names)
        require(used + (0 if key + ".reserve" in names else n) <= limit, "budget")
    if key == RETRY:
        require(
            get(key + ".sent")["spec"] == spec
            and get(key + ".failed")["reason"] == "incomplete native Job population"
            and not exists(key + ".done")
            and not exists(key + ".retry.sent"),
            "retry",
        )
    else:
        require(not exists(key + ".sent"), "unresolved dispatch")
    save(key + ".reserve", dict(count=n, spec=spec))
    print("dispatch", datetime.now(), key, w, round(avail(), 2), flush=True)
    try:
        m = watch(key, json.dumps([key, spec, w]), code=73 if key == "fault/partial" else 0)
        result = fetch(key)
        require(result and result["spec"] == spec and len(result["games"]) == n, "submitted")
    except Exception as e:
        save(key + (".retry.failed" if key == RETRY else ".failed"), dict(reason=str(e), at=now()))
        raise
    save(key + ".ok", m)
    print(
        "committed",
        key,
        round(m["elapsed"], 2),
        round(m["peak"], 2),
        round(m["low"], 2),
        flush=True,
    )
    return result


def boot():
    from land_review import synthetic

    synthetic()
    save("schedule.json", schedule())
    save(
        "protocol.json",
        dict(
            base="1eff9cc54755dc178138b3bd017cf9ffd77492ce",
            inputs=sha(read("inputs.json")),
            schedule=sha(read("schedule.json")),
            target="Q",
            transfer="C",
            estimand="paired S-G, S-O, G-O, Q minus C",
            bootstrap="numpy PCG64 27201 20000 seed then seat-stratified "
            "paired openings percentile 2.5/97.5",
            bins=[5, 10, 20],
            budgets=[160, 288, 120, 192, 3072, 4608],
        ),
    )
    if not exists("tree.json"):
        save("tree.json", watch("reap", "testjob", 4, None))
    h = get("inputs.json")["C"][0]
    require(avail() >= 6, "one")
    run("fault/partial", ["fault", 1, 0, "G", h], 1)
    run("check/1/G", ["check", 1, 0, "G", h], 1)
    run("check/1/S", ["check", 1, 0, "S", h], 1)


if __name__ == "__main__":
    native.ORIGIN = get("window.json")["origin"]
    with native.exclusive(DIRS[0] / "controller.lock"):
        boot()
