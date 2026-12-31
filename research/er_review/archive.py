"""Mirror final data into an indexed, independent D and F release, preserving failed attempts."""

import csv
import io
from collections import Counter
from pathlib import Path

from independent import b, rows
from summary import savecsv

OUT = b.ROOT / "reports/evidence/er327"


def record():
    paths = {}
    for filename in [
        "window.json",
        "definition.json",
        "plans.json",
        "source.json",
        "freeze.json",
        "tree.json",
        "admit.json",
        "folds.bin",
        "analysis_probe.json",
        "extracted.json",
        "stats_job.json",
        "tables.json",
    ]:
        paths[filename] = b.sha(b.dual(filename))
    for root in [
        "work",
        "qual",
        "drill",
        "repair",
        "audit",
        "complete",
        "jobs",
        "tables",
        "review",
    ]:
        for p in (b.D / root).rglob("*"):
            if not p.is_file() or p.suffix == ".part":
                continue
            k = p.relative_to(b.D).as_posix()
            if p.suffix == ".log":
                b.once(b.F / k, p.read_bytes())
            paths[k] = b.sha(b.dual(k))
    for p in b.D.glob("review-*.log"):
        b.once(b.F / p.name, p.read_bytes())
        paths[p.name] = b.sha(b.dual(p.name))
    b.ck(all(paths[k] == v for k, v in b.get("tables.json").items()), "tables")
    evidence = {}
    units = []
    for stage, limit in zip(
        ["qual", "drill", "repair", "work", "audit"], [1152, 576, 576, 18432, 1152], strict=True
    ):
        c = Counter()
        c["limit"] = limit
        for x in sorted((b.D / stage).rglob("reserve")):
            key = x.parent.relative_to(b.D).as_posix()

            def get(f, root=key):
                return b.get(root + "/" + f)

            z = get("reserve")
            n = z["count"]
            w = z["w"]
            c["reserved"] += n
            sent = get("sent.json")["count"] if x.with_name("sent.json").exists() else 0
            c["sent"] += sent
            m = get("ok") if x.with_name("ok").exists() else {}
            entered = len(list((b.F / key / "enter").glob("*")))
            done = len(list((b.F / key / "done").glob("*")))
            uid = dict(
                stage=stage,
                key=key,
                group=z["group"],
                start=z["start"],
                workers=w,
                reserved=n,
                sent=sent,
                entered=entered,
                done=done,
                failed=entered - done,
                undispatched=n - sent,
            )
            c.update(entered=entered, done=done, undispatched=n - sent, failed=entered - done)
            if m:
                b.ck(
                    n == done == entered == sent
                    and m["empty"]
                    and m["sha"] == get("ref")["sha"] == paths[key + "/data.gz"],
                    "unit",
                )
                b.ck(min(z["samples"]) / b.G >= 5 + w and len(z["samples"]) == 11, "admission")
                c["verified"] += n
                if stage == "audit":
                    b.ck(get("verified")["n"] == n, "audit")
                profile = get("profile") if x.with_name("profile").exists() else {}
                elapsed = (
                    get("elapsed")["seconds"] if x.with_name("elapsed").exists() else m["wall"]
                )
                if stage == "qual" and w > 1:
                    elapsed = (
                        x.with_name("ok").stat().st_mtime_ns
                        - (x.parent.parent / str(w - 2) / "ok").stat().st_mtime_ns
                    ) * 1e-9
                uid.update(
                    verified=n,
                    seconds=elapsed,
                    peak=m["peak"],
                    minimum=m["low"],
                    first_ready=profile.get("first"),
                    save=profile.get("save"),
                    digest=m["sha"],
                )
            else:
                b.ck(entered == get("failed")["entered"] and not done, "failed")
                uid["verified"] = 0
            units.append(uid)
        b.ck(c["reserved"] <= limit, stage)
        evidence[stage] = dict(c)
    b.ck(sum(v["entered"] for v in evidence.values()) <= 21888, "overall")
    savecsv("units", units)
    paths["review/units.csv"] = b.sha(b.dual("review/units.csv"))
    b.save("archive/manifest.json", paths)
    proof = dict(
        manifest=b.sha(b.dual("archive/manifest.json")),
        files=len(paths),
        budget=evidence,
        entered=sum(v["entered"] for v in evidence.values()),
        independent=b.get("review/independent.json"),
        freeze=b.get("freeze.json"),
        raw_manifest=b.MAN,
        analysis=b.get("stats_job.json"),
    )
    b.save("archive/proof.json", proof)
    print(proof["budget"], proof["entered"], proof["files"])
    OUT.mkdir(parents=True, exist_ok=True)
    for k in [
        "archive/proof.json",
        "tables/results.json",
        "review/units.csv",
        "review/additional_cases.csv",
        "review/independent.json",
    ]:
        b.once(OUT / Path(k).name, b.dual(k))
    for name in ["errors", "calibration", "examples", "folds"]:
        entries = list(rows(name))
        s = io.StringIO()
        w = csv.DictWriter(s, list(entries[0]))
        w.writeheader()
        for r in entries:
            if name == "errors" and r["sufficient"] == "0":
                for c in ("A", "B", "C", "back_A", "back_B", "back_C", "B_C", "A_C", "A_B"):
                    r[c] = ""
            w.writerow(r)
        b.once(OUT / (name + ".csv"), s.getvalue().encode("utf-8-sig"))
    for stage in ["qual", "work", "audit"]:
        for u in range(3):
            subset = [
                x
                for x in units
                if x["stage"] == stage
                and x["group"] == u
                and (stage != "qual" or x["workers"] == 7)
            ]
            t = sum(x["seconds"] for x in subset)
            print(
                stage,
                u,
                len(subset),
                round(t, 3),
                round(96 * 3600 * len(subset) / t),
                round(max(x["peak"] for x in subset), 3),
                round(min(x["minimum"] for x in subset), 3),
            )


if __name__ == "__main__":
    b.psutil.Process().nice(b.psutil.BELOW_NORMAL_PRIORITY_CLASS)
    with b.controller_lock(b.D):
        record()
