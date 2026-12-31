"""No new actions. Post-run checks over F tables with a separate Job and controller lock."""

import math
import subprocess
import sys
import time

from independent import b, check

import driver as d  # isort: skip


def verify():
    from summary import summarize

    check()
    summarize()
    print("summarized", flush=True)


def execute():
    b.psutil.Process().nice(b.psutil.BELOW_NORMAL_PRIORITY_CLASS)
    with b.controller_lock(b.D):
        b.ck(b.get("stats_job.json")["empty"], "original")
        need = max(6, 4 + math.ceil(b.get("stats_job.json")["peak"] * 4) / 4)
        while min(d.cold()) / b.G < need:
            time.sleep(20)
        d.guard()
        job = d.CheckedJob()
        rc = None
        start = d.now()
        peak = 0
        low = d.avail()
        try:
            with (b.D / ("review-" + str(time.time_ns()) + ".log")).open("xb") as log:
                child = subprocess.Popen(
                    [sys.executable, "-B", __file__, "child", *sys.argv[1:]],
                    creationflags=0x08004004,
                    stdout=log,
                    stderr=log,
                )
                job.resume(child)
                while True:
                    pids = job.pids()
                    rss = b.psutil.Process().memory_info().rss
                    for pid in pids:
                        try:
                            rss += b.psutil.Process(pid).memory_info().rss
                        except b.psutil.NoSuchProcess:
                            pass
                    peak = max(peak, rss / b.G)
                    low = min(low, d.avail())
                    b.ck(d.now() < min(b.KILL, start + 2400) and low >= 4, "protect")
                    rc = child.poll()
                    if rc is not None and not pids:
                        break
                    time.sleep(0.085)
        finally:
            job.close()
            b.save(
                "jobs/review-" + str(int(start)) + ".json",
                dict(rc=rc, start=start, end=d.now(), peak=peak, low=low, empty=True),
            )
        b.ck(rc == 0, "review failed")
        print(b.get("review/independent.json"))


if __name__ == "__main__":
    if "child" in sys.argv:
        b.psutil.Process().nice(b.psutil.BELOW_NORMAL_PRIORITY_CLASS)
        if "detail" in sys.argv:
            from detail import more

            more()
        else:
            verify()
    else:
        execute()
