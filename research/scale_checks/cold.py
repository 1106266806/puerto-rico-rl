"""After exit, restore sealed high- and low-budget models without updates."""

import json

import torch
from actor import models

from land_model import restore
from land_ops import encode, guard, pair, read, require, sha


def check() -> None:
    guard()
    torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction(0.3)
    locks = json.loads(read("locked.json"))
    require(len(models(("N0",), "N0")) == 3, "N")
    review = json.loads(read("analysis/independent.json"))
    require(review["result"] == sha(read("analysis/result.json")), "statistics")
    chains = json.loads(read("analysis/training.json"))["chains"]
    heads = {}
    for a in "ACB":
        for j in range(1, 4):
            previous: dict = {}
            for label, t in ((a + "6", 128), (a + "10", 384)):
                name, h = locks[label][j - 1]
                raw = read(name)
                require(sha(raw) == h, "cold hash")
                net, _, c = restore(raw, j, a, t)
                if a == "A":
                    require(not net.memory.weight.any(), "A")
                if previous:
                    info = chains[f"{j}{a}"]
                    require(
                        info["steps"] == c["steps"] - previous["steps"]
                        and info["choices"] == c["choices"] - previous["choices"]
                        and info["batches"] == 256,
                        "chain totals",
                    )
                heads[f"{j}{label}"] = dict(
                    cursor=c["cursor"], steps=c["steps"], choices=c["choices"], hash=h
                )
                previous = c
    pair("analysis/cold.json", encode(heads))
    print("restored", len(heads), "plus N0")


if __name__ == "__main__":
    check()
