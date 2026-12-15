"""Paired evaluation of the locked role clone and its N09_P parent on new tables."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import n09_evolver_clone as clone
import n09_random_evolver as pilot
from n09_random_evolver import ROOT, require


def spec(i: int) -> dict:
    def key(label: str) -> str:
        return hashlib.sha256(f"{clone.RUN}/match/{label}/{i}".encode()).hexdigest()

    return dict(index=i, seat=i % 4, seed=int(key("game")[:15], 16), namespace=key("pool"))


class RoleOnly:
    """Delegate every non-role decision to the verified original worker."""

    def __init__(self, worker: Any, model: Any):
        self.worker = worker
        self.core = worker.core
        self.model = model
        self.log: list[list[int]] = []

    def incumbent_choice(self, env: Any, decision: Any, mask: tuple, *, settler: bool) -> tuple:
        import torch

        import n08y_role_models as m
        from puerto_rico.core.enums import DecisionKind

        result = self.worker.incumbent_choice(env, decision, mask, settler=settler)
        if decision.kind != DecisionKind.CHOOSE_ROLE:
            return result
        rows, legal = clone.features(env.state)
        require(list(legal) == [mask[a] for a in m.ROLE_IDS] and not settler, "role mask")
        with torch.inference_mode():
            scores = self.model(torch.from_numpy(rows[None]))[0]
            require(bool(torch.isfinite(scores).all()), "role scores")
            chosen = m.ROLE_IDS[
                int(scores.masked_fill(~torch.from_numpy(legal), -torch.inf).argmax())
            ]
        self.log.append([result[0], chosen])
        return chosen, None, None


def evaluate(old: Any) -> None:
    import torch

    import n08y_role_models as m
    import puerto_rico.server as srv

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    start = time.monotonic()
    files = clone.FILES + [
        "scripts/final_noon_settler.py",
        "scripts/n09_evolver_clone_match.py",
        "scripts/n09_evolver_clone_stats.py",
        "src/puerto_rico",
        "experiment_ops",
    ]
    code = pilot.source(ROOT, files)
    require(Path(m.__file__).parent == ROOT / "scripts", "model code")
    training = clone.record("trained")
    require(training is not None, "missing locked weights")
    subprocess.run(
        [
            "git",
            "diff",
            "--exit-code",
            training["code"],
            code,
            "--",
            *clone.FILES,
            "src/puerto_rico",
            "experiment_ops",
        ],
        cwd=ROOT,
        check=True,
        timeout=30,
    )
    model = clone.reload_model(training)
    server = "src/puerto_rico/server"
    ui_files = [server + "/battle_evolver_" + x + ".py" for x in ("assets", "policy")]
    require(pilot.source(pilot.UX, ui_files) == pilot.UX_COMMIT, "UI source")
    srv.__path__.append(str(pilot.UX / server))
    from puerto_rico.server import battle_evolver_assets as loader
    from puerto_rico.server import battle_evolver_policy as ui

    require(all(Path(x.__file__).parent == pilot.UX / server for x in (loader, ui)), "UI module")
    assets = pilot.UX / "runs/battle_evolver/package/assets"
    digest = loader.verify_evolver_assets(assets)
    prior = pilot.receipt(clone.ROOTS, "manifest")
    require(prior["assets"] == digest and prior["code"] == clone.PILOT_CODE, "UI assets")
    old.prepare()
    g = old.archive()
    g.n03.WORK_CUTOFF = time.time() + 3600
    worker = g.Worker(900, production=True)
    require(worker.context.selected_incumbent == "Y", "baseline")
    require(g.policy_identity(worker.context) == prior["policy"], "frozen policy")
    plans = [spec(i) for i in range(clone.N)]
    for key in ("seed", "namespace"):
        require(len({x[key] for x in plans + prior["schedule"]}) == clone.N + 64, key)
    require(not set(g.SEEDS).intersection(p["seed"] for p in plans), "old seed")
    fixture = pilot.play(g, worker, ui, assets, pilot.spec(0))
    expected = pilot.receipt(clone.ROOTS, "games/000")
    for key in ("rows", "state_hash", "actions", "rank", "changes"):
        require(fixture[key] == expected[key], "fixture mismatch " + key)
    manifest = dict(
        commit=code,
        training=training["code"],
        checkpoint=training["sha256"],
        policy=prior["policy"],
        schedule=plans,
        assets=digest,
        ui=pilot.UX_COMMIT,
        fixture=fixture["state_hash"],
    )
    clone.record("match/manifest", manifest)
    print("fixture and sealed checkpoint PASS", flush=True)
    for i, plan in enumerate(plans):
        paired = []
        for name in "AB":
            clone.protect()
            worker.core.lease = g.n03.Deadline(g.n03.WORK_CUTOFF, 240)
            worker.core.guard()
            path = f"match/{i:02d}{name}"
            out = clone.record(path)
            if out is None:
                active = RoleOnly(worker, model) if name == "B" else worker
                out = pilot.play(g, active, ui, assets, plan)
                out.update(arm=name, choices=active.log if name == "B" else [])
                out = clone.record(path, out)
            require(out["spec"] == plan and out["arm"] == name and out["replay_verified"], "case")
            paired.append(out)
        require(paired[0]["rows"] == paired[1]["rows"], "strategy pair")
        require(len(paired[1]["choices"]) > 0, "no B role")
        print("pairs", i + 1, "seconds", round(time.monotonic() - start, 1), flush=True)


def main() -> None:
    clone.low_priority()
    sys.path.insert(0, str(ROOT))
    import final_noon_settler as old

    old.archive()
    from experiment_ops.native import controller_lock

    with controller_lock(clone.ROOTS[1] / clone.RUN):
        evaluate(old)


if __name__ == "__main__":
    main()
