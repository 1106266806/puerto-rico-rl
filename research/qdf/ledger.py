"""After exit, reconcile both copies of runtime records and publish a compact ledger."""

from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from contextlib import nullcontext

import psutil
from common import OUT, ROOT, Row, check, disks, dual, exclusive, put, read, save, sha

DEST = ROOT / "runs/qdf_data"
REPORT = ROOT / "reports/report323_QDF_TABLE.md"


def ledger(production: bool) -> Row:
    with exclusive(OUT[1] / "controller.lock") if production else nullcontext():
        sup = [
            read(f.relative_to(OUT[1]).as_posix())
            for f in sorted((OUT[1] / "supervision").glob("*.json"))
        ]
        check(all(v["empty"] and v["lock_reacquired"] and not v["exit"] for v in sup), "jobs")
        if production:
            check(sup[-1]["mode"] == "formal", "exit")
    starts = read("window.json")
    pools = [
        read(f.relative_to(OUT[1]).as_posix())
        for f in sorted((OUT[1] / "pools").glob("*/exit.json"))
    ]
    hist: dict[str, list[Row]] = defaultdict(list)
    seen: dict[str, Counter[str]] = defaultdict(Counter)
    detail: dict[str, Counter[str]] = defaultdict(Counter)
    for p in pools:
        root = p["root"]
        if not production and root in ("formal", "review"):
            continue
        check(p["empty"] and (root == "fault" or not any(p["exit"])), "release")
        hist[root + "/" + str(p["n"])].append(p)
        folder = p["path"]
        lease = read(folder + "/lease.json")
        spec = {v["uid"]: v for v in lease["plans"]}
        check(lease["n"] == p["n"] and len(spec) <= 12, "lease")
        detail[root]["pools"] += 1
        detail[root]["reserved"] += len(spec)
        detail[root]["released_workers"] += p["n"]
        for field in ("sent", "completed", "verified", "failed"):
            paths = [{f.name for f in (d / folder / field).glob("*")} for d in OUT]
            check(paths[0] == paths[1] and paths[0] <= set(spec), "ledger")
            detail[root][field] += len(paths[0])
            if field == "sent":
                check(len(paths[0]) == p["sent"], "sent")
                seen[root].update(paths[0])
            for uid in paths[0]:
                event = read(folder + "/" + field + "/" + uid)
                if field == "sent":
                    check(event["ts"] < lease["until"], "dispatch time")
                if field == "completed":
                    check(
                        event["terminal"] == read(root + "/units/" + uid + ".json")["terminal"],
                        "terminal",
                    )
    for k, c in seen.items():
        check(set(c.values()) == {1}, "duplicate")
        detail[k]["committed"] = len(list((OUT[1] / k / "units").glob("*.json")))
        check(detail[k]["committed"] == len(c), "receipts")
    check(sum(v["sent"] for k, v in detail.items() if k.startswith("qual-play")) <= 60, "qual")
    if production:
        check(seen["formal"] == seen["review"] and len(seen["formal"]) == 3072, "full")
    g = 2**30
    performance = {}
    for k, a in hist.items():
        seconds = sum(p["seconds"] for p in a)
        count = sum(p["sent"] for p in a)
        performance[k] = dict(
            batches=len(a),
            attempts=count,
            seconds=seconds,
            games_s=count / seconds,
            mean_s=seconds / len(a),
            rss=max(p["peak"] for p in a) / g,
            worker=max(p["worker"] for p in a) / g,
            low=min(p["low"] for p in a) / g,
            cold=min(p["cold"] for p in a) / g,
            growth=max(p["growth"] for p in a) / g,
            end=a[-1]["end"],
        )
    return dict(
        window=starts,
        supervision=sup,
        lock_probe=production,
        performance=performance,
        account=detail,
        disks=disks(),
        min_disk={k: min(p["disks"][k] for p in pools) for k in "CDF"},
        time=time.time(),
    )


def archive() -> None:
    files = [
        DEST / name
        for name in [
            "games.csv",
            "seats.csv",
            "roles.csv",
            "production.csv",
            "factories.csv",
            "behavior.json",
            "summary.json",
            "validation.json",
            "tables.md",
            "ledger.json",
        ]
    ]
    files.extend(
        [
            REPORT,
            *sorted((ROOT / "research/qdf").glob("*.py")),
            ROOT / "prompts/prompt271_QDF_TABLE_DISPATCH.md",
        ]
    )
    index = {}
    for f in files:
        raw = f.read_bytes()
        index[f.name] = [len(raw), put("delivery/" + f.name, raw)]
    for name in [
        "schedule",
        "assets",
        "identity",
        "inputs",
        "freeze",
        "window",
        "qualified",
        "formal/seal",
        "review/seal",
    ]:
        raw = dual(name + ".json")
        index["../" + name + ".json"] = [len(raw), sha(raw)]
    print(save("delivery/index.json", index))


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if sys.argv[1] == "publish":
        archive()
    elif sys.argv[1] == "test":
        print(ledger(False)["account"])
    else:
        (DEST / "ledger.json").write_text(json.dumps(ledger(True), indent=2), encoding="utf8")
