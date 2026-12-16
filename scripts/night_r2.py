"""R2 public opportunity screen and single-action counterfactual rollouts."""

from __future__ import annotations

import json
import os
import random
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from pathlib import Path
from typing import Any

from night40_review import receipt
from puerto_rico.core.catalog import PLANTATION_COUNTS
from puerto_rico.core.engine import apply_action, legal_actions, new_game
from puerto_rico.core.enums import DecisionKind as D
from puerto_rico.core.enums import PlantationType as P
from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
from puerto_rico.rl.action_codec import ActionCodec as Codec
from puerto_rico.rl.env import PuertoRicoEnv
from r40_ops import (
    DIRS,
    DRAIN,
    HARD,
    encode,
    exclusive,
    guard,
    lease_lock,
    now,
    pair,
    read,
    supervise,
)
from r40_plan import ASSETS, ELITE, require, sha

ID = "PR_EVOLVER_R40_R2_01"
RULES = "prompts/prompt250_R40_R2_SINGLE_ALTERNATIVE.md"
MODEL = "science/C2/inference.pt"
WEIGHT = "db515c793111793652369298aabcc415313352caf3c1641180e8efc15447fe5e"
KINDS = [D.CHOOSE_SHIPMENT, D.COLONIST_ALLOCATION, D.CHOOSE_BUILDING_OR_PASS, D.CHOOSE_ROLE]


def key(*args: Any) -> str:
    return sha("/".join(map(str, [ID, *args])).encode())


def options(i: int) -> dict:
    g = receipt(f"screen/{i:04}")
    spec = g["spec"]
    require(g["weights"] == ELITE and spec["index"] == i, "prefix")
    st = new_game(seed=spec["seed"])
    found = {}
    for offset, raw in enumerate(g["actions"]):
        d = st.pending_decision
        if (
            st.round_index >= 6
            and d.actor == spec["seat"]
            and d.kind in KINDS
            and d.kind.value not in found
        ):
            if d.kind == D.COLONIST_ALLOCATION:
                m = Codec.begin_micro(st, d)
                # San Juan is an overflow sink, never an alternative working position.
                slots = [c for target, c in m.targets if target != "san_juan" and c > 0]
                eligible = len(slots) >= 2 and 0 < m.expected_total < sum(slots)
            else:
                eligible = len(legal_actions(st, d.actor)) > 1
            if eligible:
                found[d.kind.value] = dict(
                    i=i, offset=offset, kind=d.kind.value, round=st.round_index
                )
        if len(found) == 4:
            break
        apply_action(st, action_from_dict(raw))
    return found


def choose(cases: list) -> dict:
    used: set = set()
    roots = []
    probes = []
    frequency = {}
    for k in KINDS:
        name = k.value
        candidates = sorted([v[name] for v in cases if name in v], key=lambda r: key(name, r["i"]))
        frequency[name] = len(candidates)
        group = []
        for r in candidates:
            if r["i"] // 4 in used:
                continue
            used.add(r["i"] // 4)
            group.append(r)
            if len(group) == 128:
                break
        require(len(group) == 128, "insufficient " + name)
        roots.extend(group)
    ids = {r["i"] for r in roots}
    for k in KINDS:
        candidates = [v[k.value] for v in cases if k.value in v and v[k.value]["i"] not in ids]
        probes.extend(candidates[:2])
        ids.update(r["i"] for r in candidates[:2])
    require(len(probes) == 8 and len(used) == 512, "root identities")
    return dict(roots=roots, probes=probes, frequency=frequency, protocol=ID)


def opportunities() -> None:
    cases: list[dict] = []
    with ProcessPoolExecutor(8) as pool:
        for start in range(0, 2048, 128):
            guard(180)
            cases.extend(pool.map(options, range(start, start + 128), timeout=180))
    selected = choose(cases)
    require(cases[3].get(D.COLONIST_ALLOCATION.value, {}).get("offset") != 96, "forced allocation")
    require(
        sha(read("R2/roots.json"))
        == "fec3389ccc1fcf94fb1ffa37fdda6f77843b924c1df38bdf62e57d4408c33dd2",
        "history",
    )
    print(selected["frequency"], pair("R2/roots02.json", encode(selected)), flush=True)


class Env(PuertoRicoEnv):
    def _metadata(self) -> dict:
        return {}


def public_deck(st: Any) -> list:
    counts = Counter(PLANTATION_COUNTS)
    del counts[P.QUARRY]
    counts.subtract(t.kind for p in st.players for t in p.plantations)
    counts.subtract(st.face_up_plantations)
    counts.subtract(st.plantation_discard)
    require(min(counts.values()) >= 0, "public counts")
    return sorted(counts.elements(), key=lambda p: p.value)


def resample(st: Any, domain: str) -> Any:
    from dataclasses import replace

    tiles = public_deck(st)
    rng = random.Random(int(key(domain, "deck"), 16))
    rng.shuffle(tiles)
    return replace(st, plantation_deck=tiles, rng=rng, seed=int(key(domain, "game")[:15], 16))


policy: Any = None


def init() -> None:
    import r40_game as rg
    from sprint_inference import SprintPolicy

    global policy
    rg.init()
    require(sha(read(MODEL)) == WEIGHT, "C2")
    policy = SprintPolicy(DIRS[1] / MODEL, WEIGHT)


def prefix(root: dict, domain: str) -> tuple:
    import r40_game as rg
    from full_evolver_policy import micro_ids

    g = receipt(f"screen/{root['i']:04}")
    spec = g["spec"]
    e = Env()
    e.reset(seed=spec["seed"])
    seat = spec["seat"]
    others = tuple(j for j in range(4) if j != seat)
    pool, rows, _ = rg.opponents(spec, others)
    require(rows == g["rows"], "lineup")
    for raw in g["actions"][: root["offset"]]:
        a = action_from_dict(raw)
        e.action_mask()
        for move in micro_ids(e._micro, a):
            generated = pool.apply(rg.ui.make_frame(e, others))
            require((move if e.agent_selection != seat else None) == generated, "prefix mismatch")
            e.step(move)
        require(e._last_action == a, "history")
    require(
        e.agent_selection == seat and e.state.pending_decision.kind.value == root["kind"], "root"
    )
    require(Counter(e.state.plantation_deck) == Counter(public_deck(e.state)), "multiset")
    e.state = resample(e.state, domain)
    runtime, _ = rg.loader._load_modules(ASSETS.resolve())
    for j in others:
        bot = pool._policies[j]
        require(not bot.queue and bot.engine.tape is None, "opponent boundary")
        bot.engine.rng = runtime.VBRng(int(key(domain, "opponent", j)[:6], 16))
    return e, seat, others, pool


def continuation(root: dict, domain: str, alt: bool) -> dict:
    import numpy as np

    import r40_game as rg
    from sprint_robust import perturb

    end = now() + 240
    e, seat, others, pool = prefix(root, domain)
    base = deepcopy(e.state)
    before = len(base.semantic_actions)
    actions = []
    switched = False
    while not e.done:
        require(now() < end, "rollout lease")
        focal = e.agent_selection == seat
        move = pool.apply(rg.ui.make_frame(e, others))
        if focal:
            require(move is None, "focal")
            mask = e.action_mask()
            probs = policy.probabilities(e.state, e._micro, mask)
            order = sorted(probs, key=lambda a: (-probs[a], a))
            move = order[0]
            if len(e.state.semantic_actions) == before and len(order) > 1 and not switched:
                first = policy.inputs(e.state, e._micro, mask)
                hidden = policy.inputs(perturb(e.state), e._micro, mask)
                require(
                    all(np.array_equal(a, b) for a, b in zip(first, hidden, strict=True)), "hidden"
                )
                move = order[int(alt)]
                switched = True
        require(move is not None, "action")
        n = len(e.state.semantic_actions)
        e.step(move)
        if len(e.state.semantic_actions) > n:
            actions.append(action_to_dict(e._last_action))
    require(switched and e.terminated and not e.truncated, "branch")
    initial = state_hash(base)
    for a in actions:
        apply_action(base, action_from_dict(a))
    require(base.game_over and state_hash(base) == state_hash(e.state) and now() < end, "replay")
    groups = e.ranking_groups
    return dict(
        start=initial,
        actions=actions,
        state_hash=state_hash(base),
        groups=groups,
        scores=e.final_scores,
        seat=seat,
        share=int(seat in groups[0]) / len(groups[0]),
        rank=1 + sum(len(t) for t in groups[: next(i for i, t in enumerate(groups) if seat in t)]),
        last=int(seat in groups[-1]),
    )


def compare(item: tuple) -> dict:
    root, rep, phase = item
    domain = key(phase, root["kind"], root["i"], rep)
    a, b = [continuation(root, domain, alt) for alt in (False, True)]
    require(a["start"] == b["start"] and a["actions"][0] != b["actions"][0], "pair")
    return dict(root=root, domain=domain, rep=rep, base=a, alternative=b)


def analysis(items: list) -> dict:
    import numpy as np

    rng = np.random.default_rng(2026121702)
    results = {}
    for k in KINDS:
        records = [r for r in items if r["root"]["kind"] == k.value]
        require(
            len(records) == 512 and len({r["root"]["i"] for r in records}) == 128,
            "complete category",
        )
        diffs = []
        for j in range(0, 512, 4):
            rows = records[j : j + 4]
            require(
                len({r["root"]["i"] for r in rows}) == 1
                and [r["rep"] for r in rows] == list(range(4)),
                "blocks",
            )
            for arm in ("base", "alternative"):
                require(
                    all(r[arm]["actions"][0] == rows[0][arm]["actions"][0] for r in rows),
                    "public invariance",
                )
            diffs.append(
                [
                    sum(r["alternative"][m] - r["base"][m] for r in rows) / 4
                    for m in ("share", "rank", "last")
                ]
            )
        v = np.asarray(diffs)
        boot = rng.choice(v[:, 0], (20000, 128)).mean(1)
        ci = np.percentile(boot, [0.625, 2.5, 97.5, 99.375]).tolist()
        results[k.value] = dict(
            difference=v.mean(0).tolist(),
            base=[sum(r["base"][m] for r in records) / 512 for m in ("share", "rank", "last")],
            ci=ci,
            passed=bool(ci[0] > 0 and v[:, 1].sum() <= 0 and v[:, 2].sum() <= 0),
        )
    return results


def work(mode: str, rev: str) -> None:
    import psutil

    from r40_freeze import git
    from r40_session import durable, load

    guard(480)
    require(json.loads(read("ops/p02/observer/closed.json"))["empty"], "main active")
    head = git("rev-parse", "HEAD")
    require(
        git("branch", "--show-current") == "codex/next-generation-ai"
        and not git("diff", "HEAD", "--name-only"),
        "source",
    )
    for p in ["scripts/night_r2.py", RULES]:
        require(git("rev-parse", "HEAD:" + p) == git("hash-object", p), "commit")
    git("merge-base", "--is-ancestor", "3f4211a", head)
    require(
        not git(
            "diff", "3f4211a", "HEAD", "--name-only", "src", "scripts/r40*", "scripts/night40*"
        ),
        "dependency",
    )
    proof = dict(
        commit=head,
        scope=ID,
        source=sha(Path(__file__).read_bytes()),
        design=sha(Path(RULES).read_bytes()),
        weight=WEIGHT,
        main=sha(read("checksums.json")),
    )
    floor = 15.25
    if mode == "roots":
        require(psutil.virtual_memory().available >= floor * 2**30, "RAM")
        pair("R2/design.json", encode(dict(design=proof["design"], scope=ID)))
        opportunities()
        return
    roots = json.loads(read("R2/roots02.json"))
    proof.update(roots=sha(read("R2/roots02.json")))
    if mode == "production":
        proof_path = "R2/qualified.json"
        q = json.loads(read(proof_path))
        require(q["proof"] == proof and q["count"] == 32, "qualification")
        for layer in ("driver", "observer"):
            closed = json.loads(read("ops/" + q["rev"] + "/" + layer + "/closed.json"))
            require(closed["empty"] and closed["exit_code"] == 0, "qualification exit")
            floor = max(floor, closed["launch_gib"])
        pair("R2/freeze.json", encode(proof))
    require(psutil.virtual_memory().available >= floor * 2**30, "launch RAM")

    def lease(end: float) -> None:
        folder = DIRS[0] / "ops" / rev
        tmp = folder / "next.tmp"
        tmp.write_bytes(encode(dict(end=end)))
        with lease_lock(folder):
            os.replace(tmp, folder / "lease.json")

    with ProcessPoolExecutor(8, initializer=init) as pool:
        if mode == "probe":
            items = [(r, 0, "probe") for r in roots["probes"]]
            waves = []
            for wave in range(2):
                guard(480)
                lease(now() + 480)
                vals = list(pool.map(compare, items, timeout=478))
                waves.append(encode(vals))
                pair(f"R2/{rev}/wave{wave}.json", waves[-1])
                lease(DRAIN)
            require(waves[0] == waves[1], "non deterministic")
            pair("R2/qualified.json", encode(dict(proof=proof, rev=rev, count=32)))
            return
        require(mode == "production", "phase")
        items = [(r, j, "study") for r in roots["roots"] for j in range(4)]
        summary = []
        for i in range(0, len(items), 8):
            names = [f"R2/pairs/{j:04}" for j in range(i, i + 8)]
            rows = [load(name) for name in names]
            missing = [j for j in range(8) if rows[j] is None]
            if missing:
                guard(480)
                end = now() + 480
                lease(end)
                fs = {j: pool.submit(compare, items[i + j]) for j in missing}
                for j, f in fs.items():
                    obj = f.result(timeout=max(0.01, end - now()))
                    durable(names[j], obj, end)
                    rows[j] = load(names[j])
                lease(DRAIN)
            for j, row in enumerate(rows):
                root, rep, phase = items[i + j]
                require(
                    row["root"] == root
                    and row["rep"] == rep
                    and row["domain"] == key(phase, root["kind"], root["i"], rep),
                    "identity",
                )
                for arm in ("base", "alternative"):
                    row[arm]["actions"] = row[arm]["actions"][:1]
                summary.append(row)
            if i % 32 == 0:
                print(i + 8, time.strftime("%H:%M:%S"), flush=True)
        pair("R2/results.json", encode(analysis(summary)))


def main() -> None:
    mode, rev = sys.argv[1:3]
    require(rev.isalnum() and rev.startswith("r2"), "rev")
    folder = DIRS[0] / "ops" / rev
    if mode == "work":
        with exclusive(DIRS[0] / "science.lock"):
            work(sys.argv[3], rev)
        return
    if mode == "observer":
        phase = sys.argv[3]
        sys.exit(
            supervise(
                [sys.executable, "-u", __file__, "work", rev, phase],
                folder / "driver",
                DRAIN,
                2680 if phase != "production" else 36000,
                True,
            )
        )
    require(mode in ("roots", "probe", "production"), "mode")
    from r40_ops import ORIGIN

    os.environ.update(
        R40_ORIGIN=str(ORIGIN),
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    with exclusive(DIRS[0] / "controller.lock"):
        code = supervise(
            [sys.executable, "-u", __file__, "observer", rev, mode],
            folder / "observer",
            HARD,
            2700 if mode != "production" else 36100,
        )
        for path in folder.rglob("*"):
            if path.is_file():
                pair(path.relative_to(DIRS[0]).as_posix(), path.read_bytes())
        sys.exit(code)


if __name__ == "__main__":
    main()
