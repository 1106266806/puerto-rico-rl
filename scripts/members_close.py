"""Read-only accounting after release of the study handle. Never dispatch games."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import psutil

import members_ops as o
from members_run import checked, key_for


def exits() -> dict:
    records = {}
    for file in (o.DIRS[0] / "ops").rglob("closed.json"):
        raw = json.loads(file.read_bytes())
        o.require(raw["empty"], "nonempty")
        for pid, created in raw.pop("population").items():
            try:
                o.require(
                    abs(psutil.Process(int(pid)).create_time() - created) > 0.001, "active owner"
                )
            except psutil.NoSuchProcess:
                pass
        records[file.relative_to(o.DIRS[0]).as_posix()] = raw
    return records


def ledger() -> list:
    counts = []
    for n, (batches, arms) in enumerate(o.STAGES):
        by_arm = dict.fromkeys(arms, 0)
        full = 0
        missing = None
        for b in batches:
            for i in range(512):
                size = 0
                for a in arms:
                    key = key_for(b, a, i)
                    name = "games/" + key + ".gz.ref"
                    if all((r / name).exists() for r in o.DIRS):
                        checked(key)
                        size += 1
                        by_arm[a] += 1
                    elif missing is None:
                        missing = key
                full += int(size == len(arms))
        counts.append(
            dict(
                stage=n,
                by_arm=by_arm,
                groups=full,
                next=missing,
                verified=(o.DIRS[0] / f"stage{n}.json").exists(),
            )
        )
    return counts


def seal(rev: str) -> None:
    records = exits()
    for file in (o.DIRS[0] / "ops").rglob("*"):
        if file.is_file():
            o.pair(file.relative_to(o.DIRS[0]).as_posix(), file.read_bytes())
    totals = ledger()

    def names(root: Path) -> set:
        return {
            p.relative_to(root).as_posix()
            for p in root.rglob("*")
            if p.is_file()
            and p.suffix not in (".lock", ".part", ".pyc")
            and p.relative_to(root).parts[0] not in ("finish", "sealed")
        }

    a, b = map(names, o.DIRS)
    pending = sorted(a ^ b)
    entries = {name: o.sha(o.read(name)) for name in sorted(a & b)}
    digest = o.pair(f"sealed/{rev}/manifest.json", o.encode(entries))
    result = dict(
        window=o.WIN,
        at=o.now(),
        stages=totals,
        files=len(entries),
        unpaired=pending,
        manifest=digest,
        exits=records,
    )
    print(
        o.pair(f"sealed/{rev}/summary.json", o.encode(result)),
        totals,
        len(entries),
        pending[:3],
        flush=True,
    )


def main() -> None:
    mode, rev = sys.argv[1:]
    if mode == "seal":
        seal(rev)
    elif mode == "read":
        from members_results import reveal

        reveal()
    else:
        o.require(mode in ("final", "results") and rev.isalnum(), "mode")
        stop = o.SEAL if mode == "final" else o.HARD
        o.require(o.now() < stop, "expired")
        with (
            o.base.exclusive(o.DIRS[0] / "controller.lock"),
            o.base.exclusive(o.DIRS[0] / "study.lock"),
        ):
            exits()
            folder = o.DIRS[0] / "finish" / rev
            code = o.supervise(
                [sys.executable, __file__, "seal" if mode == "final" else "read", rev],
                folder,
                stop,
                1200,
            )
            for p in folder.iterdir():
                o.pair(p.relative_to(o.DIRS[0]).as_posix(), p.read_bytes())
            o.require(json.loads((folder / "closed.json").read_bytes())["empty"], "exit")
            sys.exit(code)


if __name__ == "__main__":
    main()
