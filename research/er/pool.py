import gzip
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import base as b


def init():
    b.psutil.Process().nice(b.psutil.BELOW_NORMAL_PRIORITY_CLASS)
    b.rules()
    b.index()


def run(task):
    name, i, a = task
    b.ck(time.time() < b.DRAIN, "deadline")
    b.once(b.F / (name + "/enter/" + str(i) + a), b"1")
    if name.startswith(("audit/", "drill/independent")):
        from audit import independent

        r = independent(i, a)
    else:
        from extract import extract

        r = extract(i, a)
    b.once(b.F / (name + "/done/" + str(i) + a), b"1")
    return b.enc(r), os.getpid()


def batch(name, u, start, w, n):
    b.guard()
    ids = [(name, i, a) for i in range(start, start + 32) for a in b.GROUPS[u]][:n]
    t = time.time()
    with ProcessPoolExecutor(w, initializer=init) as pool:
        b.guard()
        b.save(name + "/sent.json", dict(count=n, w=w))
        futures = [pool.submit(run, x) for x in ids]
        first = futures[0].result(timeout=300)
        warm = time.time() - t
        results = [first] + [f.result(timeout=300) for f in futures[1:]]
    out = time.time()
    data = gzip.compress(b"\n".join(x for x, _ in results), compresslevel=2, mtime=0)
    h = b.put(name + "/data.gz", data)
    b.ck(b.sha(b.dual(name + "/data.gz")) == h, "cold")
    ref = b.enc(dict(group=u, start=start, count=n, sha=h))
    if name == "repair/partial2":
        b.once(b.F / (name + "/ref"), ref)
        sys.exit(73)
    b.put(name + "/ref", ref)
    b.save(
        name + "/profile",
        dict(first=warm, save=time.time() - out, pids=sorted({p for _, p in results})),
    )


if __name__ == "__main__":
    b.psutil.Process().nice(b.psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if sys.argv[1] == "deadline":
        import subprocess

        subprocess.Popen([sys.executable, "-c", "import time;time.sleep(50)"])
        time.sleep(50)
    elif sys.argv[1] == "analysis_probe":
        import analysis
        from main import data
        from test_er import negative

        negative()
        root = b.D / "scratch" / str(time.time_ns())
        counts = analysis.build(root, (v for u in range(3) for v in data(f"qual/{u}/1")), False)
        b.ck(counts["games"] == 288, "probe")
    elif sys.argv[1] == "stats":
        import analysis

        analysis.main()
    else:
        batch(*json.loads(sys.argv[1]))
