"""Cold N replication with no tuning surface and a separate named-opponent screen."""

from __future__ import annotations

import json
import os
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from pathlib import Path
from typing import Any

import r40_game as rg
import r40_stats as stats
from n09_random_evolver_audit import strategy
from r40_freeze import git
from r40_ops import DIRS, DRAIN, HARD, encode, exclusive, guard, now, pair, read, supervise
from r40_plan import ELITE, require, sha
from r40_session import Session, compact, load

ID = "PR_EVOLVER_R40_N_REPLICATION_01"
DOC = "prompts/prompt252_R40_N_REPLICATION.md"
ROWS = [6, 1973, 1996, 1910]
ZIP = "6174618c025e7d0f2daf47443b81ac4d9a26e916aa995c2907202b39f6df5ba0"
MODELS = {"N": ("N_research.zip", ZIP), "Elite": ("inputs/elite.pt", ELITE)}


def plan() -> dict:
    def case(label: str, i: int, row: int = 0, direct: bool = False) -> dict:
        seat = i % 4

        def key(k: str) -> str:
            return sha(f"{ID}/{label}/{i}/{seat}/{k}".encode())

        ns = key("opponents")
        lineup = None
        target = None
        if row:
            lineup = [row] * 3
            if direct:
                target = (seat + 1 + i // 4 % 3) % 4
                lineup = [
                    row if j == target else strategy(ns, j)
                    for j in [(seat + k) % 4 for k in (1, 2, 3)]
                ]
        return dict(
            index=i,
            seed=int(key("game")[:15], 16),
            sampling_seed=int(key("policy")[:15], 16),
            namespace=ns,
            seat=seat,
            lineup=lineup,
            target=target,
        )

    plans = {c: [case(c, i) for i in range(512)] for c in "ABCD"}
    for r in ROWS:
        for tag, n in [("full", 256), ("direct", 384)]:
            label = f"{tag}{r}"
            plans[label] = [case(label, i, r, tag == "direct") for i in range(n)]
    plans["probe"] = [case("probe", i) for i in range(8)]
    plans["fixture"] = [case("fixture", i, 6, i >= 4) for i in range(8)]
    for field in ("seed", "namespace"):
        values = [
            p[field]
            for groups in (
                plans,
                json.loads(read("inputs/schedule.json"))["plans"],
                json.loads(read("FCT/plan.json"))["plans"],
            )
            for data in groups.values()
            for p in data
        ]
        require(len(set(values)) == len(values), "domain overlap")
    return plans


def init() -> None:
    global policy
    rg.init()
    folder = DIRS[1] / "N_research"
    sys.path.insert(0, str(folder))
    import night_ensemble

    require(Path(night_ensemble.__file__).samefile(folder / "night_ensemble.py"), "cold source")
    policy = night_ensemble.NightEnsemble(folder)


policy: Any = None


def play(arg: tuple) -> tuple:
    p, path, digest, mode, end = arg
    if digest == ZIP:
        rg._cached[ZIP] = policy
    g, b = rg.game(arg)
    for j in range(1, 4):
        s = (p["seat"] + j) % 4
        expected = p["lineup"][j - 1] if p["lineup"] else strategy(p["namespace"], s)
        require(g["rows"][str(s)] == expected, "row")
    return g, b


class Work(Session):
    def __init__(self, pool: Any, rev: str, prefix: str, plans: dict) -> None:
        super().__init__(pool, rev, prefix, plans)
        self.production = prefix == "Rep/study"

    def wave(self, plans: list, model: tuple, mode: str, outer: float) -> list:
        guard(240)
        end = min(now() + 240, outer)
        self.lease(end)
        path, digest = model
        require(sha(read(path)) == digest, "frozen weight")
        tasks = []
        for p in plans:
            if not self.production:
                self.count += 1
                require(self.count <= 128, "qualification budget")
            tasks.append(self.pool.submit(play, (p, DIRS[1] / path, digest, mode, end)))
        results = [f.result(timeout=max(0.01, end - now())) for f in tasks]
        for p, (g, _) in zip(plans, results, strict=True):
            require(
                g["spec"] == p
                and g["weights"] == digest
                and g["replay_verified"]
                and abs(stats.units(g) / 12 - g["win"]) < 1e-10,
                "game",
            )
            g.pop("pid")
        require(now() < end, "late game")
        self.lease(outer)
        return results


def paired(groups: list) -> dict:
    import numpy as np

    rng = np.random.default_rng(2026121704)
    boot = np.zeros((20000, 2))
    batches = []
    require(len(groups) == 4, "batch count")
    for a, b in groups:
        require(len(a) == len(b) == 512, "pair count")
        for i, (u, v) in enumerate(zip(a, b, strict=True)):
            require(
                u["spec"] == v["spec"]
                and u["rows"] == v["rows"]
                and u["streams"] == v["streams"]
                and u["spec"]["seat"] == i % 4,
                "pair",
            )
        scores = np.array([[stats.units(x) for x in g] for g in [a, b]]).T
        batches.append(
            dict(
                N=stats.summary(a),
                Elite=stats.summary(b),
                passed=int(scores[:, 0].sum()) * 5 >= 12 * 512 * 2,
            )
        )
        for j in range(4):
            for start in range(0, 20000, 250):
                idx = rng.integers(128, size=(250, 128))
                boot[start : start + 250] += scores[j::4][idx].sum(1) / (12 * 2048)
    total = [stats.summary([g for pair_ in groups for g in pair_[j]]) for j in range(2)]
    return dict(
        batches=batches,
        N=total[0],
        Elite=total[1],
        passed=sum(b["passed"] for b in batches),
        delta=total[0]["share"] - total[1]["share"],
        ci=np.percentile(boot[:, 0] - boot[:, 1], [2.5, 97.5]).tolist(),
        share_ci=np.percentile(boot[:, 0], [2.5, 97.5]).tolist(),
    )


def named(games: list, direct: bool, rng: Any) -> dict:
    import numpy as np

    vals = []
    for g in games:
        if direct:
            rank = {s: i for i, t in enumerate(g["ranking_groups"]) for s in t}
            a, b = rank[g["spec"]["seat"]], rank[g["spec"]["target"]]
            vals.append(1 if a < b else 0.5 if a == b else 0)
        else:
            vals.append(stats.units(g) / 12)
    stride = 12 if direct else 4
    require(len(vals) == (384 if direct else 256), "named count")
    boots = np.zeros(20000)
    for i in range(stride):
        arr = vals[i::stride]
        boots += rng.choice(arr, (20000, len(arr))).mean(1) / stride
    ci: list[float] = np.quantile(boots, [0.025 / 8, 1 - 0.025 / 8]).tolist()
    return dict(
        metric=sum(vals) / len(vals),
        interval=ci,
        signal=ci[0] > (0.60 if direct else 0.50),
        all=stats.summary(games),
    )


def work(mode: str, rev: str) -> None:
    import numpy as np
    import psutil

    guard(480)
    head = git("rev-parse", "HEAD")
    require(
        git("branch", "--show-current") == "codex/next-generation-ai"
        and not git("diff", "HEAD", "--name-only"),
        "source",
    )
    for name in ["scripts/night_replicate.py", DOC]:
        require(git("rev-parse", "HEAD:" + name) == git("hash-object", name), "uncommitted")
    git("merge-base", "--is-ancestor", "f71fa03", head)
    require(
        not git(
            "diff",
            "f71fa03",
            "HEAD",
            "--name-only",
            "src",
            "scripts/r40*",
            "scripts/night_ensemble.py",
        ),
        "dependency",
    )
    require(json.loads(read("ops/fctprod01/observer/closed.json"))["empty"], "active")
    raw = read("N_research.zip")
    require(sha(raw) == ZIP and sha(read(MODELS["Elite"][0])) == ELITE, "anchors")
    with zipfile.ZipFile(BytesIO(raw)) as z:
        for filename in z.namelist():
            require(read("N_research/" + filename) == z.read(filename), "extraction")
    plans = plan()
    proof = dict(
        id=ID,
        models=MODELS,
        head=head,
        code=sha(Path(__file__).read_bytes()),
        protocol=sha(Path(DOC).read_bytes()),
        plan=pair("Rep/plan02.json", encode(plans)),
    )
    floor = 15.25
    if mode == "production":
        q = json.loads(read("Rep/qualified.json"))
        require(q["count"] == 32 and encode(q["proof"]) == encode(proof), "qualification")
        for layer in ("driver", "observer"):
            r = json.loads(read(f"ops/{q['rev']}/{layer}/closed.json"))
            require(r["empty"] and r["exit_code"] == 0, "exit")
            floor = max(floor, r["launch_gib"])
        pair("Rep/freeze.json", encode(proof))
    require(psutil.virtual_memory().available >= floor * 2**30, "RAM")
    with ProcessPoolExecutor(8, initializer=init) as pool:
        if mode == "probe":
            s = Work(pool, rev, "Rep/" + rev, plans)
            a = s.evaluate("N", plans["probe"], MODELS["N"])
            require(a == s.evaluate("N", plans["probe"], MODELS["N"]), "resume")
            s.evaluate("E", plans["probe"], MODELS["Elite"])
            s.evaluate("fixture", plans["fixture"], MODELS["N"])
            b = s.evaluate("repeat", plans["probe"], MODELS["N"])
            require(
                a == b and paired([[a * 64, b * 64]] * 4)["ci"] == [0, 0] and s.count == 32, "probe"
            )
            pair("Rep/qualified.json", encode(dict(proof=proof, count=s.count, rev=rev)))
            return
        require(mode == "production", "mode")
        s = Work(pool, rev, "Rep/study", plans)
        for label in "ABCD":
            for name, m in MODELS.items():
                s.evaluate(label + "/" + name, plans[label], m, True)
        groups = [
            [
                [compact(load(f"Rep/study/{label}/{name}/{i:04}")) for i in range(512)]
                for name in MODELS
            ]
            for label in "ABCD"
        ]
        result = paired(groups)
        pair("Rep/result.json", encode(result))
        if result["passed"] != 4 or result["ci"][0] <= 0:
            return
        rng = np.random.default_rng(2026121705)
        for r in ROWS:
            for tag in ("full", "direct"):
                label = f"{tag}{r}"
                games = s.evaluate(label, plans[label], MODELS["N"])
                pair("Rep/" + label + ".json", encode(named(games, tag == "direct", rng)))
        print("complete", flush=True)


def main() -> None:
    mode, rev = sys.argv[1:3]
    require(rev.isalnum() and rev.startswith("rep"), "rev")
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
    require(mode in ("probe", "production"), "mode")
    from r40_ops import ORIGIN

    os.environ.update(
        R40_ORIGIN=str(ORIGIN),
        CUBLAS_WORKSPACE_CONFIG=":4096:8",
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
