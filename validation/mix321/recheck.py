"""Recheck high-interest choices one at a time with the original CPU inference path."""

from __future__ import annotations

import json
import sys
from collections import Counter
from typing import Any

import rescore as s
from decisions import MEMBERS, REPORT, subset
from flow import windows
from readback import BC, OUT, ROOT, Readback, Row, get, load, select, verify

sys.path.insert(0, str(ROOT / "research/mix1219"))
import cup  # noqa: E402


class Input:
    def __init__(self, mem: Any, mode: str) -> None:
        self.mem = mem
        self.mode = mode

    def features(self, arm: str) -> Any:
        verify(arm in ("B", "C"), "wrong branch")
        if self.mode == "0":
            return s.np.zeros((14, 4), s.np.float32)
        return self.mem.features(self.mode)


def targets(z: Row, h: Row, first: dict[tuple[int, str], int]) -> dict[int, str]:
    if z["group"] != "JRandom":
        if z["focal"] == BC[0]:
            return {first[(z["i"], z["group"])]: "first divergence"}
        return {}
    chosen = {}
    b, c = [z["seats"].index(t) for t in BC]
    for _, r, nxt, _following in windows(z["phases"]):
        if r["who"] == c:
            chosen[r["step"]] = "C10 chose craftsman"
            if nxt and nxt["who"] == b and "captain" in nxt["legal"]:
                chosen[nxt["step"]] = "B10 could immediately captain"
    for r in h["rows"]:
        if "early_corn_quarry" in subset(r):
            chosen[r["step"]] = "early corn and quarry"
        if r["top"][0] != r["top"][1] or r["top"][3] != r["top"][4]:
            chosen.setdefault(r["step"], "memory swap")
    return chosen


def verify_all() -> Row:
    first = {(r["i"], r["group"]): r["step"] for r in get(OUT / "decisions.json")["first"]}
    counts: Counter[str] = Counter()
    s.init()
    cup.MODELS.update(s.NETS)
    with s.torch.inference_mode():
        for block in range(38):
            sources = zip(select(block), load("phases", block), load("policy", block), strict=True)
            for game, z, h in sources:
                verify(game["spec"]["uid"] == z["uid"] == h["uid"], "source")
                todo = targets(z, h, first)
                if not todo:
                    continue
                saved = {r["step"]: r["top"] for r in h["rows"]}
                env: Any = Readback()
                env.reset(seed=game["spec"]["seed"])
                mem = s.Memory(s.projection(env.state, 0))
                for j, a in enumerate(game["actions"]):
                    if j in todo:
                        mask = env.action_mask()
                        choices = [
                            cup.predict(env, Input(mem, code[1]), code[0] + "10", mask)
                            for code in MEMBERS
                        ]
                        verify(choices == saved[j], "scalar disagrees")
                        counts[todo.pop(j)] += 1
                        if not todo:
                            break
                    env.step(a)
                    mem.update(s.projection(env.state, mem.seq))
                verify(not todo, "incomplete prefix")
    verify(counts["first divergence"] == 608, "replacement coverage")
    return dict(
        counts=counts,
        n=sum(counts.values()),
        predictions=sum(counts.values()) * len(MEMBERS),
        mismatches=0,
    )


if __name__ == "__main__":
    result = verify_all()
    (REPORT / "scalar.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf8"
    )
    print(result)
