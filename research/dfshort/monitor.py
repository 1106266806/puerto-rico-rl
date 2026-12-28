"""One-shot same-window readback. Never starts a controller or reads scores."""

import json
import shutil
import subprocess
import sys
from datetime import datetime

import psutil

from land_ops import ARMS, DIRS, END, FIX, STOP, WIN, encode, now, pair, read, require, sha


def inspect(rev: str) -> None:
    d = DIRS[0]
    base = d / "ops" / rev
    log = base / "driver/stdout.log"
    lines = log.read_text().splitlines() if log.exists() else []
    last = lines[-1] if lines else ""
    w = last.split()
    key = ""
    if w and w[0] == "train":
        key = f"train/{w[2]}/{w[3]}/{int(w[4]):03}"
    if w and w[0] in ("FIX", "REP") and len(w) > 2:
        key = f"eval/{w[0]}/{w[1]}/{int(w[2]) - 1:04}/" + (FIX if w[0] == "FIX" else ARMS)[-1]
    if w and w[0] == "equivalent":
        key = f"engineering/qualification/restored/{w[1]}/{w[2]}/002"
    if key:
        ref = json.loads(read(key + ".ref"))
        require(
            ref["window"] == WIN
            and ref["key"] == key
            and sha(read("objects/" + ref["sha"] + ".gz")) == ref["sha"],
            "receipt",
        )
    lease = base / "lease.json"
    procs = []
    for p in psutil.process_iter(["name", "cmdline"]):
        args = p.info["cmdline"] or []
        if p.info["name"].lower() == "python.exe" and any(
            "research/dfshort/control.py" in a.replace(chr(92), "/") for a in args
        ):
            try:
                procs.append((p.pid, p.ppid(), p.create_time()))
            except psutil.NoSuchProcess:
                pass
    status = dict(
        at=now(),
        rev=rev,
        remaining=round((END - now()) / 3600, 2),
        key=key,
        last=last,
        ram=round(psutil.virtual_memory().available / 2**30, 2),
        cpu=psutil.cpu_percent(0.5),
        disk=[int(shutil.disk_usage(x + ":/").free / 2**30) for x in "CDF"],
        processes=procs,
        closed=(base / "observer/closed.json").exists(),
        lease=int(json.loads(lease.read_text())["end"] - now()) if lease.exists() else None,
        errors=sum(p.stat().st_size for p in base.glob("*/stderr.log")),
        pause=(d / f"pause/{rev}/request.json").exists(),
        gpu=subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.free,utilization.gpu", "--format=csv,noheader"],
            timeout=10,
        )
        .decode()
        .strip(),
        stop=STOP,
    )
    pair(f"supervision/{int(now())}.json", encode(status))
    print(
        datetime.now(),
        rev,
        last,
        "RAM",
        status["ram"],
        "cpu",
        status["cpu"],
        "disk",
        status["disk"],
        "gpu",
        status["gpu"],
        "pid",
        len(procs),
        "lease",
        status["lease"],
        "err",
        status["errors"],
        "closed",
        status["closed"],
        "h",
        status["remaining"],
    )


if __name__ == "__main__":
    inspect(sys.argv[1])
