"""Independent R2 share, root and double-disk validation."""

import json

import numpy as np

from night_r2 import KINDS, key
from r40_ops import DIRS, encode, exclusive, guard, pair, read
from r40_plan import require, sha
from r40_session import load


def audit() -> None:
    guard(180)
    with exclusive(DIRS[0] / "controller.lock"):
        roots = json.loads(read("R2/roots02.json"))
        expected = json.loads(read("R2/results.json"))
        require(len({r["i"] // 4 for r in roots["roots"]}) == 512, "independence")
        ledger = {}
        blocks = []
        for i, root in enumerate(roots["roots"]):
            gain = 0.0
            for j in range(4):
                name = f"R2/pairs/{i * 4 + j:04}"
                item = load(name)
                ledger[name] = sha(read(name + ".ref"))
                require(
                    item["root"] == root
                    and item["domain"] == key("study", root["kind"], root["i"], j),
                    "identity",
                )
                a, b = item["base"], item["alternative"]
                require(
                    a["start"] == b["start"] and a["actions"][0] != b["actions"][0], "intervention"
                )
                for sign, g in ((-1, a), (1, b)):
                    top = g["groups"][0]
                    gain += sign * int(g["seat"] in top) / len(top)
            blocks.append(gain / 4)
        rng = np.random.default_rng(2026121702)
        for i, k in enumerate(KINDS):
            v = np.array(blocks[i * 128 : i * 128 + 128])
            draws = rng.integers(128, size=(20000, 128))
            q = np.quantile(v[draws].mean(1), [0.00625, 0.025, 0.975, 0.99375])
            require(
                np.allclose(q, expected[k]["ci"])
                and abs(v.mean() - expected[k]["difference"][0]) < 1e-12,
                "effect",
            )
        digest = pair("R2/checked.json", encode(ledger))
        print(digest, flush=True)


if __name__ == "__main__":
    audit()
