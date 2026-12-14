"""One frozen final comparison with paired, resumable games."""

import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
import torch

# isort: off
import run_n08y_role_depth_width as scale
import run_n08y_role_training as train
from experiment_ops.core import Deadline, checked
from experiment_ops.native import controller_lock
# isort: on

s = train.screen
RUN = "FINAL_PROJECT_20261214_CONFIRM_01"
END = datetime.fromisoformat("2026-12-14T11:55:00+08:00").timestamp()
SHA = "b629f1aea56809f9c1c2f8d67b536b5430c36e7c63d36a3a0da1f6326c63745e"
TABLES = dict(
    T_S=["Strategic"] * 3,
    T_X=["E1973", "s0M", "Strategic"],
    U1=["E6", "s1M", "s2M"],
    U2=["E6", "E1996", "E1910"],
)
CONTROL = Path("noon")
ASSETS = s.BACKUP / s.ASSET_NAME


def setup():
    global model
    s.RUN = RUN
    torch.set_num_threads(1)
    model = s.FrozenN08Y(ASSETS)


def play(spec, ensemble):
    lane = s.RoleLane(ASSETS, spec, Deadline(END - 20, 120))
    while not lane.env.done:
        env = lane.env
        if ensemble:
            action = s.focal_choice(model, lane)
        else:
            action = model.policies[0].act(
                env.observe(lane.seat), env.state.pending_decision, env.action_mask()
            )
        lane.transition(action)
    return lane.result()


def pair(spec):
    s.resources()
    if time.time() + 270 >= END:
        raise TimeoutError("admission closed")
    path = s.case_path(spec)
    if (old := s.load(path)) is not None:
        if old["spec"] != spec or len(old["games"]) != 2:
            raise ValueError("unexpected saved pair")
        return 2
    games = [play(spec, flag) for flag in (False, True)]
    s.save(path, dict(spec=spec, games=games))
    return 2


def summarize(specs):
    panel = np.empty((48, 4, 4, 2, 3))
    for spec in specs:
        row = s.load(s.case_path(spec))
        seat = spec["seat"]
        for arm, game in enumerate(row["games"]):
            groups = game["ranking_groups"]
            g = next(j for j, group in enumerate(groups) if seat in group)
            rank = 1 + sum(map(len, groups[:g]))
            first = 0 if g else 1 / len(groups[0])
            if (game["rank"], game["win"], game["spec"], game["replay_verified"]) != (
                rank,
                first,
                spec,
                True,
            ):
                raise ValueError("replay or score mismatch")
            points = game["scores"]
            margin = points[str(seat)] - np.mean([v for k, v in points.items() if int(k) != seat])
            panel[spec["index"], list(TABLES).index(spec["table"]), seat, arm] = rank, first, margin
    import random

    rng = random.Random(20261214)
    draws = np.array([[rng.randrange(48) for _ in range(48)] for _ in range(10000)])
    results = {}
    groups = {t: [i] for i, t in enumerate(TABLES)}
    groups.update(main=[0, 1], reserved=[2, 3], overall=[0, 1, 2, 3])
    for name, indices in groups.items():
        x = panel[:, indices].mean(axis=(1, 2))
        changes = (x[:, 1] - x[:, 0]) * [-1, 1, 1]
        results[name] = dict(
            averages=x.mean(axis=0).tolist(),
            effects={
                key: scale.effect(changes[:, i], draws, 0.05)
                for i, key in enumerate(("rank", "first", "margin"))
            },
        )
    return results


def execute():
    setup()
    commit = train.frozen_source()
    paths = [
        "scripts/final_noon_confirm.py",
        "scripts/run_n08y_role_depth_width.py",
        "reports/report295_FINAL_PROJECT_NOON_PLAN.md",
        "prompts/prompt224_FINAL_NOON_EXECUTION.md",
    ]
    if subprocess.check_output(["git", "status", "--porcelain", "--", *paths]):
        raise ValueError("uncommitted execution files")
    assets = s.verify_assets()
    # Resume after RAM protection with the original scientific freeze intact.
    original = "cc56bf7042cfac314b075f7809ae58c3dd60f66f"
    subprocess.run(
        ["git", "diff", "--exit-code", original, commit, "--", *train.PATHS, *paths[1:]],
        check=True,
    )
    s.save(CONTROL / "resume-4.json.gz", dict(commit=commit, workers=4, original=original))
    s.save(
        CONTROL / "freeze.json.gz",
        dict(
            commit=original,
            assets=assets,
            tables=TABLES,
            end=END,
            arms=["s0M", "N08_Y"],
            schedule=SHA,
            stream="final-confirm-v1",
        ),
    )
    spec = s.specification("eng", "T_X", 0, 0)
    results = [play(spec, b) for b in (False, True)]
    if any(play(spec, bool(i)) != r for i, r in enumerate(results)):
        raise ValueError("engineering repeat")
    s.save(CONTROL / "qualification.json.gz", dict(hashes=[r["state_hash"] for r in results]))
    print("qualification PASS", flush=True)
    if "--qualify" in sys.argv:
        return
    paths = [checked(p / RUN / "sealed_schedule.json", SHA) for p in (s.PRIMARY, s.BACKUP)]
    if paths[0].samefile(paths[1]):
        raise ValueError("aliased schedule")
    registered = json.loads(paths[1].read_bytes())
    seeds = registered["game_seeds"]
    if len(seeds) != 48 or len(set(seeds)) != 48 or not all(2**60 <= v < 2**61 for v in seeds):
        raise ValueError("schedule mismatch")
    if sorted(registered["lineups_clockwise_from_focus"].values()) != sorted(TABLES.values()):
        raise ValueError("lineup mismatch")
    specs = [
        dict(
            split="paired",
            table=t,
            index=i,
            seat=seat,
            seed=value,
            episode=4 * i + seat,
            stream="final-confirm-v1",
            opponents=opponents,
        )
        for i, value in enumerate(seeds)
        for t, opponents in TABLES.items()
        for seat in range(4)
    ]
    with ProcessPoolExecutor(4, initializer=setup) as pool:
        for i in range(0, len(specs), 32):
            s.resources()
            count = sum(pool.map(pair, specs[i : i + 32]))
            print(2 * i + count, "/1536", flush=True)
    result = summarize(specs)
    s.save(CONTROL / "summary.json.gz", result)
    print(json.dumps(result))


if __name__ == "__main__":
    s.RUN = RUN
    if "--inside-job" in sys.argv:
        execute()
    else:
        with controller_lock(s.BACKUP / RUN):
            train.supervise(END, entrypoint=__file__, stage=CONTROL, label=RUN)
