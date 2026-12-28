"""PR_ABC10_DIFF_MIX_01: one guarded, CPU-only evaluation window."""

from __future__ import annotations

import gc
import gzip
import json
import random
import shutil
import subprocess
import sys
import time
from collections import Counter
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
from experiment_ops.memory import GIB, startup_bytes
from experiment_ops.native import Job

from members_native import exclusive
from n09_random_evolver_audit import strategy

ID = "PR_ABC10_DIFF_MIX_01"
OUT = ROOT / "runs" / ID
DF = Path("D:/PuertoRicoArtifacts/PR_C10_DF_REP_01/DF_1227_0019_R84")
SELF = Path(__file__).resolve()
PROMPT = ROOT / "prompts/prompt269_ABC10_DIFFICULTY_MIX_HANDOFF.md"
START = time.mktime((2026, 12, 28, 17, 16, 40, 0, 0, -1))
END = START + 7200
STOP = END - 600
ABC = ["A10", "B10", "C10"]
REF = ["C10", "Elite", "N0", "E6"]
GROUPS = [["Elite", "E6", "E1973"], ["N0", "E6", "E1973"], ["E6", "E59", "E469"], ["E"] * 3]
LAND = "choose_plantation_or_quarry"
SHIP = "choose_shipment"
FULL = ("choose_role", "choose_building_or_pass")
HALF = (LAND, "choose_good_or_pass", "choose_craftsman_bonus_good")
WEIGHT = {"S": (0.45, 0.3, 0.05), "M": (0.27, 0.08, 0.0), "H": (0.0, 0.0, 0.0)}
Row = dict[str, Any]


def schedule(domain: str = ID) -> list[Row]:
    plans = []
    for batch in range(3):
        for group, name, base in [(f"G{k}", a, g) for a in ABC for k, g in enumerate(GROUPS, 1)] + [
            ("R", r, ABC) for r in REF
        ]:
            for i in range(batch * 4, batch * 4 + 4):
                s = i % 4
                others = base.copy()
                if s % 2:
                    others[1:] = others[1:][::-1]
                shift = i // 4
                others = others[shift:] + others[:shift]
                seats = [""] * 4
                seats[s] = name
                for j, x in enumerate(others, 1):
                    seats[(s + j) % 4] = x
                scene = f"{domain}-{group}-{name}-{i:02}"
                ns = h((scene + "/evolver").encode())
                rows = {
                    str(j): strategy(ns, j) if x == "E" else int(x[1:])
                    for j, x in enumerate(seats)
                    if x == "E" or x[1:].isdigit() and x.startswith("E")
                }
                streams = {j: int(h(f"battle-evolver:{ns}:{j}".encode())[:6], 16) for j in rows}
                seed = (1 << 60) + int(h((scene + "/deck").encode())[:15], 16)
                for code in (
                    ("S", "M", "H", "SMH", "MHS", "HSM") if group == "R" else ("S", "M", "H")
                ):
                    tour = "T1" if group != "R" else "T2" if len(code) == 1 else "T3"
                    levels = [
                        (code if j == s else "-")
                        if tour == "T1"
                        else ("-" if j == s else (code * 3)[ABC.index(x)])
                        for j, x in enumerate(seats)
                    ]
                    plans.append(
                        dict(
                            uid=f"{scene}-{tour}-{code}",
                            scene=scene,
                            batch=batch + 1,
                            tour=tour,
                            group=group,
                            name=name,
                            i=i,
                            anchor=s,
                            seats=seats,
                            seed=seed,
                            namespace=ns,
                            rows=rows,
                            streams=streams,
                            levels=levels,
                            code=code,
                        )
                    )
    check(len(plans) == len({p["uid"] for p in plans}) == 720, "units")
    check(Counter(Counter(p["seed"] for p in plans).values()) == {3: 144, 6: 48}, "seeds")
    check(Counter(p["tour"] for p in plans) == dict(T1=432, T2=144, T3=144), "tables")
    for key in {(p["group"], p["name"]) for p in plans}:
        cells = [p for p in plans if (p["group"], p["name"]) == key and p["code"] == "S"]
        check(Counter(p["anchor"] for p in cells) == dict.fromkeys(range(4), 3), "seat")
        if key[0] != "G4":
            check(
                sorted(
                    Counter(
                        tuple(p["seats"][(p["anchor"] + k) % 4] for k in (1, 2, 3)) for p in cells
                    ).values()
                )
                == [2] * 6,
                "order",
            )
    return plans


def coefficient(
    kind: str, seat: int, rd: int, multi: bool, micro: bool, seen: set[tuple[int, int]]
) -> float:
    if not multi or micro:
        return 0.0
    if kind == SHIP and (seat, rd) not in seen:
        seen.add((seat, rd))
        return 0.5
    return 1.0 if kind in FULL else 0.5 if kind in HALF else 0.0


def adjust(p: list[float], level: str, c: float) -> list[float]:
    tail = [
        w * c * max(0.0, min(1.0, (v / p[0] - 0.10) / 0.15)) if p[0] < 0.9 else 0.0
        for w, v in zip(WEIGHT[level], p[1:4], strict=False)
    ]
    return [1.0 - sum(tail), *tail] + [0.0] * max(0, len(p) - 4)


def uniform(key: str) -> float:
    return int(h(key.encode())[:13], 16) / 2**52


def select(q: list[float], key: str) -> int:
    if q[0] == 1:
        return 0
    u = uniform(key)
    acc = 0.0
    for i, v in enumerate(q):
        acc += v
        if u < acc:
            return i
    raise ValueError("cdf")


def ranking(ids: list[int], probs: list[float]) -> tuple[list[int], list[float]]:
    pairs = sorted(zip(ids, probs, strict=True), key=lambda z: (-z[1], z[0]))
    return [x[0] for x in pairs], [x[1] for x in pairs]


def samples() -> None:
    examples: list[tuple[list[float], list[int], list[int]]] = [
        ([99.99, 0.005, 0.005], [100, 0, 0], [100, 0, 0]),
        ([80, 12, 6, 2], [85, 15, 0, 0], [91, 9, 0, 0]),
        ([60, 20, 15, 5], [25, 45, 30, 0], [65, 27, 8, 0]),
        ([35, 30, 20, 15], [20, 45, 30, 5], [65, 27, 8, 0]),
        ([55, 45], [55, 45], [73, 27]),
        ([90, 10], [100, 0], [100, 0]),
        ([100], [100], [100]),
    ]
    for p, s, m in examples:
        for level, want in [("S", s), ("M", m)]:
            got = adjust([x / 100 for x in p], level, 1.0)
            check(all(abs(x * 100 - y) < 1e-10 for x, y in zip(got, want, strict=True)), "example")
    check(
        adjust([0.8, 0.08, 0.08, 0.04], "S", 1.0)[0] == 1
        and adjust([0.8, 0.2], "S", 1.0)[1] == 0.45,
        "ratio",
    )
    check(ranking([9, 1], [0.5, 0.5])[0] == [1, 9], "tie")
    seen: set[tuple[int, int]] = set()
    check(
        [
            coefficient(SHIP, j, r, n, False, seen)
            for j, r, n in [(1, 2, False), (1, 2, True), (1, 2, True), (2, 2, True), (1, 3, True)]
        ]
        == [0, 0.5, 0, 0.5, 0.5],
        "ships",
    )
    check(
        [
            coefficient(k, 0, 1, True, False, seen)
            for k in (
                "choose_building_or_pass",
                "choose_good_or_pass",
                "storage_plan",
                "colonist_allocation",
            )
        ]
        == [1, 0.5, 0, 0],
        "pass",
    )
    check(not coefficient("choose_role", 0, 1, True, True, seen), "micro")
    rng = random.Random(122829)
    for _ in range(500):
        vals = sorted([rng.random() for j in range(rng.randint(1, 12))], reverse=True)
        pp = [v / sum(vals) for v in vals]
        for factor in (0.0, 0.5, 1.0):
            check(adjust(pp, "S", factor)[0] <= adjust(pp, "M", factor)[0] <= 1, "order")


def initialize() -> tuple[Row, Any]:
    import torch

    import land_ops as op
    import r40_game as rg
    from night_ensemble import HASHES
    from r40_plan import ELITE, ROOTS
    from sprint_inference import SprintPolicy

    cup.init()
    files: Row = {}
    seal = ROOT / "reports/evidence/land317"
    manifest = op.read("sealed/manifest.json")
    check(h(manifest) == json.loads((seal / "complete.json").read_bytes())["manifest"], "manifest")
    items = json.loads(manifest)
    lock = json.loads(op.read("locked.json"))
    for name, digest in [
        ("locked.json", h((seal / "locked.json").read_bytes())),
        *[(f"cold/L{i}.pt", x) for i, x in enumerate(HASHES, 1)],
        *[pair for label in ABC for pair in lock[label]],
    ]:
        data = op.read(name)
        check(h(data) == digest and items[name] == [len(data), digest], name)
        files[name] = items[name]
    for label in ABC:
        for j, (name, _) in enumerate(lock[label], 1):
            ck = op.unpack(op.read(name))
            check(
                ck["cursor"] == 10240
                and ck["rep"] == j
                and ck["arm"] == label[0]
                and ck["complete_games"],
                "land identity",
            )
    elite = op.old("inputs/elite.pt")
    check(h(elite) == ELITE, "Elite")
    files["inputs/elite.pt"] = [len(elite), ELITE]
    policy = SprintPolicy(ROOTS[1] / "PR_EVOLVER_R40_01/inputs/elite.pt", ELITE)
    check(
        torch.get_num_threads() == torch.get_num_interop_threads() == 1
        and torch.are_deterministic_algorithms_enabled()
        and not torch.cuda.is_initialized(),
        "cpu",
    )
    return dict(
        files=files,
        land={k: lock[k] for k in ABC},
        evolver=rg.experts._digest,
        rules=op.RULES,
        torch=str(torch.__version__),
        elite=ELITE,
        n0=HASHES,
    ), policy


def route(p: Row) -> tuple[Any, Row, Row]:
    import r40_game as rg

    es = tuple(map(int, p["rows"]))
    origin = p["anchor"] if p["tour"] == "T1" else (p["anchor"] + 1) % 4
    lineup = (
        None if p["group"] == "G4" else [p["rows"].get(str((origin + k) % 4)) for k in (1, 2, 3)]
    )
    pool, rows, streams = rg.opponents(dict(p, seat=origin, lineup=lineup), es)
    check(rows == p["rows"] and streams == p["streams"], "Evolver")
    return pool, rows, streams


def choice(
    env: Any,
    mem: Any,
    name: str,
    mask: tuple[bool, ...],
    level: str,
    scene: str,
    counts: Counter[Any],
    seen: set[tuple[int, int]],
    step: int,
) -> Row:
    import actor
    import numpy as np
    import torch

    import full_evolver_policy as f
    from sprint_features import augment

    st, micro = env.state, env._micro
    ids = f.legal_ids(mask)
    if len(ids) == 1:
        probs = [1.0]
    else:
        data = augment(st, micro, mask, ids, f.encode(st, micro, mask, ids))
        x = [torch.from_numpy(t[None]) for t in data]
        raw = np.zeros((14, 4), np.float32) if name == "A10" else mem.features(name[0])
        probs = actor.probs(cup.MODELS[name], x, torch.from_numpy(raw[None]), len(ids)).tolist()
    ids, probs = ranking(ids, probs)
    check(len(ids) == len(probs) and abs(sum(probs) - 1) < 1e-10 and min(probs) >= 0, "p")
    j = env.agent_selection
    rd = st.round_index
    kind = st.pending_decision.kind.value
    multi = len(ids) > 1
    c = coefficient(kind, j, rd, multi, micro is not None, seen)
    base = f"{scene}/difficulty/{j}/{rd}/{kind}"
    if multi:
        counts[base] += 1
    key = f"{base}/{counts[base]}"
    q = adjust(probs, level, c)
    pos = select(q, key)
    action = ids[pos]
    if level == "H":
        check(action == cup.predict(env, mem, name, mask), "original H")
    reason = (
        "forced"
        if not multi
        else "micro"
        if micro is not None
        else "phase"
        if not c
        else "confidence"
        if probs[0] >= 0.90
        else "hard"
        if level == "H"
        else "ratio"
        if q[0] == 1
        else "draw"
    )
    same = False
    label = []
    if pos:
        check(level != "H" and c > 0 and probs[0] < 0.9 and multi, "forbidden")
        for a in [ids[0], action]:
            act = env.codec.decode(a, st)
            idx = getattr(act, "market_index", None)
            label.append(
                str(act) if idx is None else f"land {idx} {st.face_up_plantations[idx].value}"
            )
        same = (
            kind == LAND
            and all(x.startswith("land ") for x in label)
            and label[0].split()[-1] == label[1].split()[-1]
        )
    return dict(
        step=step,
        round=rd,
        role=str(st.current_role),
        seat=j,
        kind=kind,
        forced=not multi,
        micro=micro is not None,
        ids=ids,
        p=probs,
        first=ids[0],
        c=c,
        reason=reason,
        q=q,
        key=key,
        draw=uniform(key) if q[0] < 1 else None,
        action=action,
        rank=pos + 1,
        same=same,
        label=label,
    )


def play(p: Row, elite: Any) -> Row:
    import torch

    import r40_game as rg
    from land_memory import Memory, projection
    from puerto_rico.core.replay import action_to_dict
    from puerto_rico.rl.expert_pool_storage_v2 import Lane, PuertoRicoEnv

    pool, rows, streams = route(p)
    es = tuple(map(int, rows))
    env = PuertoRicoEnv()
    env.reset(seed=p["seed"])
    check(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "schema",
    )
    mem = Memory(projection(env.state, 0))
    logs, actions = [], []
    trace: list[int] = []
    seen: set[tuple[int, int]] = set()
    counts: Counter[Any] = Counter()
    with torch.inference_mode():
        while not env.done:
            j = env.agent_selection
            mask = env.action_mask()
            a = pool.apply(rg.ui.make_frame(env, es)) if es else None
            if j not in es:
                check(a is None, "pool")
                name, level = p["seats"][j], p["levels"][j]
                if level != "-":
                    log = choice(env, mem, name, mask, level, p["scene"], counts, seen, len(trace))
                    logs.append(log)
                    a = log["action"]
                elif name == "Elite":
                    a = elite.act_env(env)
                else:
                    a = cup.predict(env, mem, name, mask)
            check(
                type(a) is int and 0 <= a < len(mask) and mask[a] and len(trace) < 10000, "illegal"
            )
            if a is None:
                raise ValueError("missing action")
            trace.append(a)
            *_, info = env.step(a)
            if not info["micro_step"]:
                actions.append(action_to_dict(env._last_action))
            mem.update(projection(env.state, mem.seq))
    table = Lane.__new__(Lane)
    table.spec, table.env, table.seat, table.actions = p, env, 0, actions
    table.micro_actions, table.expert_actions = len(trace), 0
    rec = table.result()
    check(rec["replay_verified"], "semantic")
    return dict(
        spec=p,
        rows=rows,
        streams=streams,
        terminal=rec["state_hash"],
        board=board(env),
        groups=rec["ranking_groups"],
        actions=trace,
        logs=logs,
        governor=env.state.initial_governor,
        rounds=env.state.round_index,
    )


def board(env: Any) -> list[list[int]]:
    from puerto_rico.core.scoring import large_building_bonus

    result = []
    for pl in env.state.players:
        score = env.final_scores[pl.seat]
        bonus = large_building_bonus(pl)
        result.append(
            [
                score,
                pl.secret_vp,
                score - pl.secret_vp - bonus,
                bonus,
                pl.doubloons + pl.total_goods,
            ]
        )
    return result


def verify(rec: Row, p: Row) -> None:
    from puerto_rico.core.replay import state_hash
    from puerto_rico.rl.expert_pool_storage_v2 import PuertoRicoEnv

    check(rec["spec"] == p and rec["rows"] == p["rows"] and rec["streams"] == p["streams"], "spec")
    env = PuertoRicoEnv()
    env.reset(seed=p["seed"])
    logs = iter(rec["logs"])
    used = set()
    counts: Counter[Any] = Counter()
    for step, a in enumerate(rec["actions"]):
        j = env.agent_selection
        mask = env.action_mask()
        check(0 <= a < len(mask) and mask[a], "mask replay")
        level = p["levels"][j]
        if level != "-":
            d = next(logs)
            ids, prob = d["ids"], d["p"]
            kind = env.state.pending_decision.kind.value
            rd = env.state.round_index
            micro = env._micro is not None
            multi = sum(mask) > 1
            check(
                d["role"] == str(env.state.current_role)
                and d["round"] == rd
                and d["seat"] == j
                and d["step"] == step
                and d["kind"] == kind
                and d["micro"] == micro
                and d["forced"] == (not multi),
                "log",
            )
            check(
                sorted(ids) == [i for i, b in enumerate(mask) if b]
                and ranking(ids, prob) == (ids, prob)
                and ids[0] == d["first"]
                and min(prob) >= 0
                and abs(sum(prob) - 1) < 1e-10,
                "legal",
            )
            c = 0.0
            if multi and not micro:
                if kind in FULL:
                    c = 1.0
                elif kind in HALF:
                    c = 0.5
                elif kind == SHIP and (rd, j) not in used:
                    used.add((rd, j))
                    c = 0.5
            counts[j, rd, kind] += int(multi)
            key = f"{p['scene']}/difficulty/{j}/{rd}/{kind}/{counts[j, rd, kind]}"
            q = adjust(prob, level, c)
            pos = select(q, key)
            check(
                d["key"] == key
                and d["c"] == c
                and d["q"] == q
                and d["rank"] == pos + 1
                and ids[pos] == a == d["action"]
                and d["draw"] == (uniform(key) if q[0] < 1 else None),
                "draw",
            )
            check(not pos or (multi and c > 0 and level != "H" and prob[0] < 0.9), "protection")
            check(adjust(prob, "S", c)[0] <= adjust(prob, "M", c)[0], "monotone")
        env.step(a)
    check(
        next(logs, None) is None
        and env.terminated
        and not env.truncated
        and state_hash(env.state) == rec["terminal"]
        and board(env) == rec["board"]
        and json.loads(encode(env.ranking_groups)) == rec["groups"],
        "terminal",
    )


def fingerprint() -> Row:
    return dict(
        script=h(SELF.read_bytes()),
        prompt=h(PROMPT.read_bytes()),
        base="e6f21e362d6dfb474e86fca5ecd0e599f7d55d19",
        files={
            x: h((ROOT / x).read_bytes())
            for x in [
                "research/mix1219/cup.py",
                "research/land_scale/actor.py",
                "scripts/r40_game.py",
                "scripts/sprint_inference.py",
                "scripts/night_ensemble.py",
                "scripts/land_memory.py",
                "scripts/full_evolver_policy.py",
                "scripts/sprint_features.py",
                "docs/abc10-difficulty-design.md",
            ]
        },
    )


def ledger(root: Path, p: Row, stage: str, value: str = "ok") -> None:
    once(root / stage / p["uid"], value.encode())


def execute(root: Path, p: Row, elite: Any, interrupt: bool = False) -> None:
    uid = p["uid"]
    path = root / "records" / (uid + ".json.gz")
    receipt = root / "verified" / uid
    if receipt.exists():
        check(h(path.read_bytes()) == receipt.read_text(), "existing")
        return
    if not path.exists():
        check(not (root / "dispatched" / uid).exists(), "unresolved dispatch")
        ledger(root, p, "dispatched", str(time.time()))
        rec = play(p, elite)
        cup.save(root / "records", rec)
        del rec
        if interrupt:
            return
    raw = path.read_bytes()
    ledger(root, p, "completed", h(raw))
    verify(json.loads(gzip.decompress(raw)), p)
    ledger(root, p, "verified", h(raw))
    gc.collect()


def available() -> bool:
    return all((DF / f"ops/bench{n}/observer/closed.json").exists() for n in (7, 9, 12)) and all(
        shutil.disk_usage(d + ":/").free > g * GIB for d, g in zip("CDF", (15, 30, 15), strict=True)
    )


def worker(mode: str) -> None:
    samples()
    assets, elite = initialize()
    once(OUT / "assets.json", encode(assets))
    plans = schedule()
    once(OUT / "plan.json", encode(plans))
    print("loaded", h(encode(assets)), flush=True)
    if mode == "preflight":
        if not (OUT / "pass.json").exists():
            for p in plans:
                if p["code"] == "S":
                    route(p)
        else:
            check(
                h((OUT / "engineering/original.py").read_bytes())
                == json.loads((OUT / "pass.json").read_bytes())["script"],
                "prior route qualification",
            )
        eng = schedule(ID + "_ENG")
        tests = [
            next(x for x in eng if x["group"] == g and x["code"] == lev and x["i"] == i)
            for g, lev, i in [
                ("G1", "S", 0),
                ("G2", "M", 1),
                ("G3", "H", 2),
                ("G4", "S", 3),
                ("R", "SMH", 0),
            ]
        ]
        root = OUT / "engineering"
        once(root / "plan.json", encode(tests))
        for i, p in enumerate(tests):
            ledger(root, p, "reserved")
            if not i:
                execute(root, p, elite, True)
            execute(root, p, elite)
            execute(root, p, elite)
            verify(
                json.loads(
                    gzip.decompress((root / "records" / (p["uid"] + ".json.gz")).read_bytes())
                ),
                p,
            )
            print("eng", p["uid"], flush=True)
        once(OUT / "qualified_final.json", encode(fingerprint()))
        return
    check(
        mode == "formal" and (OUT / "qualified_final.json").read_bytes() == encode(fingerprint()),
        "qualification",
    )
    freeze = dict(
        inputs=fingerprint(),
        assets=h(encode(assets)),
        schedule=h(encode(plans)),
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        protocol=h((OUT / "protocol.json").read_bytes()),
    )
    once(OUT / "freeze.json", encode(freeze))
    root = OUT / "formal"
    for p in plans:
        ledger(root, p, "reserved")
    for i, p in enumerate(plans, 1):
        if time.time() >= STOP:
            raise SystemExit(43)
        if psutil.virtual_memory().available < 4.5 * GIB or not available():
            raise SystemExit(42)
        try:
            execute(root, p, elite)
        except Exception as exc:
            ledger(root, p, "failed", str(exc))
            raise
        if i % 20 == 0 or i == 1:
            print(i, time.strftime("%H:%M:%S"), flush=True)
    once(
        OUT / "sealed.json",
        encode({p["uid"]: (root / "verified" / p["uid"]).read_text() for p in plans}),
    )


def control(mode: str) -> None:
    check(mode in ("preflight", "formal", "stress", "clock"), "mode")
    peakfile = OUT / "peak"
    peak = int(peakfile.read_text()) if peakfile.exists() else 1
    with exclusive(OUT / "controller.lock"):
        once(
            OUT / "protocol.json",
            encode(
                dict(
                    id=ID,
                    start=START,
                    stop=STOP,
                    end=END,
                    timezone="Asia/Shanghai",
                    workers=1,
                    threads=1,
                    device="cpu",
                    ram=[6, 4.5, 4],
                    engineering=12,
                    formal=720,
                    source=PROMPT.read_text(encoding="utf8"),
                )
            ),
        )
        while time.time() < STOP:
            floor = startup_bytes(peak, workers=1)
            if not available() or psutil.virtual_memory().available < floor:
                print("waiting", time.time(), floor, flush=True)
                time.sleep(30)
                continue
            readings = []
            for _ in range(10):
                readings.append(psutil.virtual_memory().available)
                time.sleep(1)
            readings.append(psutil.virtual_memory().available)
            if min(readings) < floor or not available():
                continue
            low = min(readings)
            job = Job()
            stopped = False
            deadline = min(END - 10, time.time() + 1 if mode == "clock" else END)
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-B", str(SELF), "child", mode],
                    creationflags=4 | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
                )
                job.resume(proc)
                while proc.poll() is None:
                    free = psutil.virtual_memory().available
                    low = min(low, free)
                    if free < 4 * GIB or time.time() >= deadline or mode == "stress":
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
            rc = proc.wait(timeout=3)
            peakfile.write_text(str(peak))
            event = dict(
                mode=mode, exit=rc, peak=peak, low=low, end=time.time(), empty=True, stopped=stopped
            )
            once(OUT / "observer" / f"{time.time_ns()}.json", encode(event))
            print(event, flush=True)
            if mode in ("clock", "stress"):
                check(stopped, "probe")
                return
            if stopped or rc == 42:
                time.sleep(30)
                continue
            check(rc == 0, "worker")
            return
        raise TimeoutError


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if sys.argv[1] == "child":
        if sys.argv[2] in ("clock", "stress"):
            time.sleep(30)
        else:
            worker(sys.argv[2])
    else:
        control(sys.argv[1])
