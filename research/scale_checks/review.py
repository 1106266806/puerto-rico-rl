"""Read-only replay in groups. No summary is emitted until all groups exist."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

from research.land_audit.verify import verify_game

from land_ops import ARMS, DIRS, encode, fetch, guard, pair, read, require, sha
from scale_resume import union
from scale_source import BLOCKS, OLD, source


def keyname(b: str, i: int) -> str:
    return f"proof/{b}/{i:04}.gz"


def audit(scale: bool = False) -> None:
    schedule = json.loads(read("schedule.json"))["plans"]
    locked = json.loads(read("locked.json"))
    arms = json.loads(read("registration.json"))["arms"] if scale else ARMS
    count = 0
    for b in BLOCKS:
        for offset in range(0, len(schedule[b]), 8):
            guard()
            name = keyname(b, offset)
            if (DIRS[0] / name).exists():
                read(name)
                count += 8
                continue
            groups = []
            for p in schedule[b][offset : offset + 8]:
                cohort = {}
                for a in arms:
                    key = f"eval/{b}/{p['index']:04}/{a}"
                    g = fetch(key) if scale else union(key)
                    if g is None:
                        print("audited", count, flush=True)
                        return
                    verify_game(g, p, a, locked[a])
                    ref = key + ".ref"
                    raw = source(ref) if not scale and (OLD[0] / ref).exists() else read(ref)
                    record = {
                        k: g[k]
                        for k in ("ranking_groups", "scores", "win", "rank", "shuffles", "spec")
                    }
                    record["ref"] = sha(raw)
                    if b == "DEV":
                        record.update(diagnosis=g["diagnosis"], actions=g["actions"])
                    cohort[a] = record
                groups.append(cohort)
            payload = encode(dict(groups=groups, verifier=sha(Path(__file__).read_bytes())))
            pair(name, gzip.compress(payload, compresslevel=1, mtime=0))
            count += 8
            if count % 512 == 0:
                print("audited", count, flush=True)
    require(count == 9984, "count")
    pair("proof/ready.json", encode(dict(count=count, arms=arms, locked=sha(read("locked.json")))))
    print("audited", count, flush=True)


if __name__ == "__main__":
    audit(sys.argv[1] == "scale")
