"""Resume exactly the frozen N09 blocks in a separately supervised noon window."""

import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

RUN = "FINAL_PROJECT_20261214_N09_SETTLER_CAPACITY"
END = datetime.fromisoformat("2026-12-14T11:55:00+08:00").timestamp()
ARCHIVE = Path("F:/CodexWorktrees/puertorico-final-n09-settler-capacity/puertorico/scripts").parent
BASE = "4895c03f26d00c6574e6c45e71c7542ce082ed6b"
FILES = {
    "execution-manifest.json": "92a4d9d75d67832bd180b391f67d4619815214c8dfa559c7721d8dd131770882",
    "native-exit.json": "92a907686dd5c40cc8746d46ccb422092f0f04ee59630607ffcb94d41403550e",
    "verified-partial-replays.json": (
        "f5f5d91912ecd51d3d5c0da98f7b0ef60caac499db71e18c07f4dac8c9562433"
    ),
    "operator/dev-result-20261202-072715-775203.json": (
        "3fda3ed2a5e4a9ce0884900b492f1f6c3b3a1819d1c1b35d4b02a05ad2723436"
    ),
}


def archive():
    sys.path[:0] = [str(ARCHIVE / "scripts"), str(ARCHIVE), str(ARCHIVE / "src")]
    import n09_settler_games as g

    if g.ROOT != ARCHIVE or g.RUN_NAME != RUN:
        raise ValueError("archive path")
    return g


def prepare():
    g = archive()
    original = g.n03.preflight

    def checked_source():
        head, inputs = original()
        # The archive commit adds only Report282. Bind verified executable bytes to BASE.
        changed = subprocess.check_output(
            ["git", "diff", "--name-only", BASE, head], cwd=ARCHIVE, text=True
        ).splitlines()
        if changed != ["reports/report282_N09_SETTLER_CAPACITY_RESULT.md"]:
            raise ValueError("archive drift")
        return BASE, inputs

    g.n03.preflight = checked_source
    g.n03.WORK_CUTOFF = END - 15


def unit(args):
    import n09_settler_games as g

    if time.time() + 240 >= END - 15:
        raise TimeoutError("noon unit")
    g.play_range(*args, 240)


def check_and_run():
    g = archive()
    import n09_settler_summary as summary

    records = []
    for name, expected in FILES.items():
        value, digest = g.n05.dual_read(g.paths(Path("evidence") / name))
        if digest != expected:
            raise ValueError(name)
        records.append(value)
    ctx = g.load_context()
    if ctx.selected_incumbent != "Y" or ctx.execution["source_commit"] != BASE:
        raise ValueError("incumbent")
    g.verify_qualification(
        g.n05.dual_read(g.paths(g.QUALIFICATION_PATH))[0],
        g.load_context(production=False),
        replay=True,
    )
    old = records[2]["verified_blocks"]
    if {(r["table"], r["seed_index"]) for r in old} != {
        (t, i) for t in g.TABLES for i in range(25)
    } or len(old) != 100:
        raise ValueError("partial inventory")
    for row in old:
        key = row["table"], row["seed_index"]
        actual = summary.paired_digests(g.block_paths(*key), g.block_receipt_paths(*key))
        if any(actual[k] != row[k] for k in ("compressed_sha256", "receipt_sha256")):
            raise ValueError("changed block")
    queue = records[3]["pending"]
    keys = [(t, i) for t, a, b in queue for i in range(a, b + 1)]
    if len(keys) != 92 or set(keys) != {(t, i) for t in g.TABLES for i in range(25, 48)}:
        raise ValueError("schedule")
    if "--qualify" in sys.argv:
        prepare()
        g.Worker(120, production=True).core.guard()
        print("N09 admission PASS")
        return
    with ProcessPoolExecutor(6, initializer=prepare) as pool:
        list(pool.map(unit, queue))
    print("replaying 1536", flush=True)
    report, _, _ = summary.summarize()
    for root in g.ROOTS:
        path = root / "noon" / "summary.json"
        if not path.exists():
            g.publish(path, report)
        if g.read(path) != json.loads(json.dumps(report)):
            raise ValueError("summary roundtrip")
    print(report["selection"])


def main():
    if "--archive" in sys.argv:
        check_and_run()
        return
    # isort: off
    import run_n08y_role_training as train
    from experiment_ops.native import controller_lock
    # isort: on

    s = train.screen
    s.RUN = RUN
    if "--inside-job" in sys.argv:
        train.PATHS += ("scripts/final_noon_settler.py",)
        commit = train.frozen_source()
        s.resources()
        path = Path("noon/admission-v2.json.gz")
        previous = s.load(path)
        registered = previous["commit"] if previous else commit
        subprocess.run(
            ["git", "diff", "--exit-code", registered, commit, "--", *train.PATHS], check=True
        )
        s.save(path, dict(commit=registered, base=BASE, files=FILES, end=END))
        subprocess.run([sys.executable, "-Bu", __file__, "--archive", *sys.argv[1:]], check=True)
    else:
        with controller_lock(s.BACKUP / RUN):
            train.supervise(END, entrypoint=__file__, stage=Path("noon"), label=RUN)


if __name__ == "__main__":
    main()
