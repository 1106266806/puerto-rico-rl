"""Read only complete independently verified development pairings after exit."""

import json

from report import mechanism

from land_ops import ARMS, encode, fetch, pair, read, require, sha

if __name__ == "__main__":
    require(json.loads(read("ops/p01/driver/closed.json"))["empty"], "running")
    require(json.loads(read("complete/DEV.json"))["n"] == 256, "dev")
    groups = []
    for i in range(256):
        k = f"eval/DEV/{i:04}"
        proof = json.loads(read(f"independent/{k}.json"))
        require(proof["refs"] == [sha(read(f"{k}/{a}.ref")) for a in ARMS], "proof")
        groups.append({a: fetch(f"{k}/{a}") for a in ARMS})
    pair("analysis/dev_only.json", encode(mechanism(groups)))
