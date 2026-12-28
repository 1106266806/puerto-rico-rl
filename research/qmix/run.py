"""PR_QMIX_1228, evaluation only. Run from the dedicated checkout."""

from __future__ import annotations

import gzip
import itertools
import json
import math
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/mix1219"))
# ruff: noqa: E402
import cup
from cup import check as check
from cup import encode as encode
from cup import h as h
from cup import once as once
from experiment_ops.native import Job

from members_native import exclusive
from n09_random_evolver_audit import strategy

ID = "PR_QMIX_1228_V1"
OUT = ROOT / "runs" / ID
DF = Path("D:/PuertoRicoArtifacts/PR_C10_DF_REP_01/DF_1227_0019_R84")
END = time.mktime((2026, 12, 28, 14, 7, 30, 0, 0, -1))
G = 2**30
SELF = Path(__file__).resolve()


def plans() -> list[dict[str, Any]]:
    out = []
    for g in range(1, 6):
        pairs = (
            list(itertools.combinations(range(4), 2)) * 4
            + [(0, 1), (1, 3), (2, 3), (0, 2), (0, 3)][g - 1 : g]
        )
        random.Random(f"{ID}/{g}").shuffle(pairs)
        for i, (a, b) in enumerate(pairs):
            key = f"{ID}/G{g}/{i}"

            def digest(name: str, key: str = key) -> str:
                return str(h(f"{key}/{name}".encode()))

            seats = [""] * 4
            seats[a], seats[b] = "Q", "C10"
            others = [j for j in range(4) if not seats[j]]
            if int(digest("swap"), 16) % 2:
                others.reverse()
            guests = [
                ["A10", "B10"],
                ["B10", "E6"],
                ["B10", "Random"],
                ["E", "E"],
                ["E", cup.OLD[i % 4]],
            ][g - 1]
            for j, x in zip(others, guests, strict=True):
                seats[j] = x
            es = [j for j, x in enumerate(seats) if x in ("E", "E6")]
            for k in range(100):
                ns = digest(f"pool/{k}")
                rows = {str(j): 6 if g == 2 else strategy(ns, j) for j in es}
                if len(set(rows.values())) == len(es):
                    break
            check(len(set(rows.values())) == len(es), "rows")
            streams = {str(j): int(h(f"battle-evolver:{ns}:{j}".encode())[:6], 16) for j in es}
            for leg in range(2):
                out.append(
                    dict(
                        uid=f"G{g}-{i:02}-{leg}",
                        group=g,
                        i=i,
                        leg=leg,
                        seed=int(digest("deck")[:15], 16),
                        namespace=ns,
                        random_seed=int(digest("rand")[:15], 16),
                        seats=seats.copy(),
                        expected=rows,
                        streams=streams,
                    )
                )
                seats[a], seats[b] = seats[b], seats[a]
    check(len(out) == 250 and len({p["seed"] for p in out}) == 125, "budget")
    return out


def ready() -> bool:
    for n in (7, 9, 12):
        name = f"bench{n}"
        if not (DF / f"ops/{name}/observer/closed.json").exists():
            return False
        status = DF / f"perf/{name}/status.json"
        if not status.exists() or not json.loads(status.read_bytes())["ok"]:
            return False
    return all(
        shutil.disk_usage(x + ":/").free >= limit * G
        for x, limit in zip("CDF", [15, 30, 15], strict=True)
    )


def load() -> dict[str, Any]:
    import actor
    import torch

    import land_ops as op
    import r40_game as rg
    from puerto_rico.bots.expert_bots import QuarryBuildingBot
    from puerto_rico.bots.heuristic_bot import HeuristicBot
    from puerto_rico.bots.random_bot import RandomBot
    from puerto_rico.bots.strategic_heuristic_bot import (
        LegacyStrategicHeuristicBot,
        StrategicHeuristicBot,
    )

    actor.init()
    cup.BOTS.update(
        Random=RandomBot,
        First=HeuristicBot,
        Legacy=LegacyStrategicHeuristicBot,
        Strategic=StrategicHeuristicBot,
        Quarry=QuarryBuildingBot,
    )
    sys.path.insert(0, str(ROOT / "research/economy"))
    from features import features
    from network import Economic

    import full_evolver_policy as f
    from sprint_features import augment

    info: dict[str, Any] = dict(
        rules=op.RULES,
        evolver=rg.experts._digest,
        files={},
        members={},
        torch=str(torch.__version__),
    )
    check(
        torch.get_num_threads() == torch.get_num_interop_threads() == 1
        and torch.are_deterministic_algorithms_enabled(),
        "threads",
    )
    for src, ev, labels in [
        ("PR_PUBLIC_LAND_SCALE_01/LAND_EXT_1218_1517_S", "land317", ["A10", "B10", "C10"]),
        ("PR_C10_ECONOMY_01/ECO_1225_2058", "economy323", ["Q"]),
    ]:
        ref = ROOT / "reports/evidence" / ev
        raw = op.old("sealed/manifest.json", src)
        check(h(raw) == json.loads((ref / "complete.json").read_bytes())["manifest"], "seal")
        manifest = json.loads(raw)

        def read(name: str, src: str = src, manifest: dict[str, Any] = manifest) -> bytes:
            data: bytes = op.old(name, src)
            check(manifest[name] == [len(data), h(data)], name)
            info["files"][src + "/" + name] = manifest[name]
            return data

        lock = read("locked.json")
        check(lock == (ref / "locked.json").read_bytes(), "lock")
        frozen = json.loads(lock)
        if ev == "economy323":
            check(
                frozen["P"] == json.loads(read("parents.json"))["P"] == info["members"]["C10"], "P"
            )
        for label in labels:
            spec = frozen[label]
            info["members"][label] = spec
            nets = []
            for j, (name, digest) in enumerate(spec, 1):
                data = read(name)
                cold = (op.ROOTS[1] / src / name).read_bytes()
                check(h(data) == digest and cold == data, "raw")
                c = op.unpack(cold)
                check(c["arm"] == label[0] and c["rep"] == j and c["complete_games"], "member")
                if label == "Q":
                    check(c["land"] == "C" and c["schema"] == "economic-v1", "Q")
                    net = Economic()
                else:
                    from land_model import Branch

                    check(c["schema"] == op.SCHEMA, "land")
                    net = Branch()
                net.load_state_dict(c["model"], strict=True)
                nets.append(net.eval())
            check(
                len(nets) == len(set(x[1] for x in spec)) == 3
                and all(not m.training and next(m.parameters()).device.type == "cpu" for m in nets),
                "ensemble",
            )
            cup.MODELS[label] = nets
    original = cup.predict

    def predict(env: Any, mem: Any, who: str, mask: tuple[bool, ...]) -> int:
        if who != "Q":
            return int(original(env, mem, who, mask))
        ids = f.legal_ids(mask)
        if len(ids) == 1:
            return int(ids[0])
        st, m = env.state, env._micro
        data = augment(st, m, mask, ids, f.encode(st, m, mask, ids))
        x = [
            torch.from_numpy(t[None])
            for t in (*data, mem.features("C"), *features(st, m, ids, "Q"))
        ]
        vals = [net(*x) for net in cup.MODELS["Q"]]
        check(all(torch.isfinite(s).all() and torch.isfinite(v).all() for s, v in vals), "finite")
        prob = torch.stack([s[0, : len(ids)].double().softmax(0) for s, _ in vals]).mean(0)
        return int(ids[int(prob.argmax())])

    cup.predict = predict
    return info


def worker(mode: str) -> None:
    check(ready(), "benchmark")
    meta = load()
    once(OUT / "assets.json", encode(meta))
    todo = plans()
    once(OUT / "plan.json", encode(todo))
    print("verified", h(encode(meta)), flush=True)
    if mode == "check":
        return
    once(
        OUT / "freeze.json",
        encode(
            dict(
                script=h(SELF.read_bytes()),
                plan=h(encode(todo)),
                assets=h(encode(meta)),
                deadline=END,
            )
        ),
    )
    for i, p in enumerate(todo, 1):
        path = OUT / (p["uid"] + ".json.gz")
        if not path.exists():
            if psutil.virtual_memory().available < 4.5 * G or not ready():
                sys.exit(42)
            if time.time() > END - 100:
                sys.exit(43)
            row = cup.task(p)
            row["assets"] = h(encode(meta))
            cup.save(OUT, row)
        raw = path.read_bytes()
        row = json.loads(gzip.decompress(raw))
        check(
            row["spec"] == p
            and row["rows"] == p["expected"]
            and row["streams"] == p["streams"]
            and row["verified"]
            and row["assets"] == h(encode(meta)),
            p["uid"],
        )
        once(OUT / "receipts" / p["uid"], h(raw).encode())
        if i % 10 == 0 or i == 1:
            print(i, p["uid"], time.strftime("%H:%M:%S"), flush=True)


def control(mode: str) -> None:
    peakfile = OUT / "peak"
    peak = int(peakfile.read_text()) if peakfile.exists() else 0
    with exclusive(OUT / "controller.lock"):
        once(OUT / "plan.json", encode(plans()))
        while time.time() < END - 100:
            floor = max(6 * G, math.ceil(peak / (G / 4)) * (G // 4) + 4 * G)
            if not ready() or psutil.virtual_memory().available < floor:
                time.sleep(30)
                continue
            readings = []
            for _ in range(10):
                readings.append(psutil.virtual_memory().available)
                time.sleep(1)
            if min(*readings, psutil.virtual_memory().available) < floor or not ready():
                continue
            job = Job()
            stopped = False
            low = min(readings)
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-B", str(SELF), "child", mode],
                    creationflags=4 | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
                )
                job.resume(proc)
                while proc.poll() is None:
                    free = psutil.virtual_memory().available
                    low = min(low, free)
                    if free < 4 * G or time.time() >= END - 5:
                        stopped = True
                        break
                    for pid in job.pids():
                        try:
                            peak = max(peak, psutil.Process(pid).memory_info().peak_wset)
                        except psutil.NoSuchProcess:
                            pass
                    time.sleep(0.09)
            finally:
                job.close()
            code = proc.wait(timeout=3)
            peakfile.write_text(str(peak))
            print("empty job", code, peak, low, flush=True)
            if stopped or code == 42:
                time.sleep(30)
                continue
            check(code == 0, "worker")
            return
        raise TimeoutError


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if sys.argv[1] == "child":
        worker(sys.argv[2])
    else:
        control(sys.argv[1])
