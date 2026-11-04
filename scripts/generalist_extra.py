"""Real interface qualification, four-policy crossplay and retained TEST analysis."""

# ruff: noqa: E402
from __future__ import annotations

import copy
import itertools
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
import torch
from experiment_ops.core import encoded, publish, read
from experiment_ops.native import controller_lock, verify_exit

from puerto_rico.core.replay import state_hash
from puerto_rico.rl import generalist_spec as spec
from puerto_rico.rl.expert_pool_p2_observation import encode
from puerto_rico.rl.generalist_runtime import Lane, Neural, Trainer
from puerto_rico.rl.rewards import terminal_rank
from scripts import generalist_ops as ops
from scripts.generalist_work import endpoint, setup
from scripts.qualify_expert_pool_p2 import equal
from scripts.role_ident_replay import replay


def interfaces() -> None:
    attempt = os.environ.get("GENERALIST_INTERFACE_ATTEMPT", "01")
    if attempt not in ("01", "02", "03"):
        raise ValueError("unregistered interface qualification attempt")
    prefix = f"qualification/interfaces/{attempt}"
    lease = setup("Q-interface", 600)
    scenario = spec.episode(
        4, "MS", 0, "Q-interface", dict(current=None, history=[], version=0), {}
    )
    scenario["opponents"] = ["P0", "E6", "Random"]
    lane = Lane(Path(ops.get("control/manifest.json")["expert_backup"]), scenario)
    snapshot = lane.snapshot()
    hidden = copy.deepcopy(lane.env)
    ops.save(prefix + "/interface_lane.pkl.gz", snapshot)
    restored = Lane.restore(lane.assets, ops.load(prefix + "/interface_lane.pkl.gz"))
    for _ in range(64):
        lease.check()
        if lane.env.done:
            assert restored.env.done
            break
        equal(lane.frame(), restored.frame())
        if state_hash(lane.env.state) != state_hash(restored.env.state):
            raise ValueError("typed interface state diverged")
        action = int(np.flatnonzero(lane.frame()["mask"])[0])
        lane.transition(action)
        restored.transition(action)
    if state_hash(lane.env.state) != state_hash(restored.env.state):
        raise ValueError("restored continuation differs")
    if not hidden.done:
        before = encode(hidden, hidden.agent_selection)
        for p in hidden.state.players:
            if p.seat != hidden.agent_selection:
                p.secret_vp += 37
        hidden.state.plantation_deck.reverse()
        after = encode(hidden, hidden.agent_selection)
        if not np.array_equal(before.entities, after.entities) or not np.array_equal(
            before.action_mask, after.action_mask
        ):
            raise ValueError("hidden inputs leaked into encoded features")
    else:
        raise ValueError("hidden-state qualification requires nonterminal fixture")
    parent = ops.registry()["parents"]["P0"]
    for change in ({"sha256": "0" * 64}, {"input_contract": "wrong"}):
        try:
            Neural({**parent, **change}, 1, 0)
        except (ValueError, RuntimeError):
            pass
        else:
            raise ValueError("invalid neural reference accepted")
    from scripts import p2_native

    timeout_root = ops.CONTROL / "qualification_timeout"
    previous_commands = set(timeout_root.glob("command_*"))
    try:
        p2_native.run(
            [str(ops.PYTHON), "-c", "import time;time.sleep(30)"],
            ROOT,
            timeout_root,
            time.time() + 3,
            1,
        )
    except Exception:
        pass
    else:
        raise ValueError("native timeout did not fire")
    new_commands = set(timeout_root.glob("command_*")) - previous_commands
    if len(new_commands) != 1:
        raise ValueError("timeout command identity ambiguous")
    closed = read(next(iter(new_commands)) / "closed.json")
    if not closed["population"]:
        raise ValueError("timeout has no registered child population")
    for identity in closed["population"]:
        publish(
            timeout_root
            / "child_population/native"
            / f"{identity['pid']}_{identity['created_ticks']}.json",
            identity,
        )
    proof = verify_exit([timeout_root / "child_population"], [])
    if proof["status"] != "PASS":
        raise ValueError("native timeout population remains live")
    with controller_lock(ops.CONTROL / "qualification_lock"):
        result = __import__("subprocess").run(
            [
                str(ops.PYTHON),
                "-c",
                "from pathlib import Path;"
                "from experiment_ops.native import controller_lock;\n"
                "with controller_lock(Path(r'"
                + str(ops.CONTROL / "qualification_lock")
                + "')):pass",
            ],
            cwd=ROOT,
            capture_output=True,
        )
        if (
            result.returncode == 0
            or b"another revision controller owns the lock" not in result.stderr
        ):
            raise ValueError("duplicate controller admitted")
        ops.put(
            prefix + "/duplicate_controller.json",
            dict(
                returncode=result.returncode, stderr=result.stderr.decode("utf8", errors="replace")
            ),
        )
    # The paired initialization test uses its own domain and makes no optimizer updates.
    for left, right in (("MF", "MS"), ("TF", "TS")):
        baseline = None
        for arm in (left, right):
            trainer = Trainer(arm, 0, lane.assets, domain="Q-pair")
            try:
                current = trainer.snapshot()
                reduced = {
                    k: current[k]
                    for k in ("model", "optimizer", "random", "numpy", "torch", "cuda", "workers")
                }
                if baseline is None:
                    baseline = reduced
                else:
                    equal(baseline, reduced)
            finally:
                trainer.close()
    dynamic(attempt)
    ops.put(
        "qualification/interfaces.json",
        dict(
            status="PASS",
            real_lane_restore=True,
            hidden_isolation=True,
            bad_sha_refused=True,
            timeout_exit=proof,
            duplicate_controller_refused=True,
            production_samples=0,
            attempt=attempt,
        ),
    )


def dynamic(attempt: str = "01") -> None:
    """Real Transformer opponents in an explicitly synthetic generation-32 fixture."""
    lease = setup("Q-dynamic", 900)
    assets = Path(ops.get("control/manifest.json")["expert_backup"])
    trainer = Trainer("TS", 0, assets, domain="Q-dynamic")
    state = trainer.snapshot()
    prefix = f"qualification/dynamic/{attempt}"
    name = prefix + "/fixture_weights.pkl.gz"
    digest = ops.save(
        name,
        dict(
            kind="B",
            input_contract=state["input_contract"],
            model=state["model"],
            fixture_source_updates=0,
        ),
    )
    reference = dict(
        path=str(ops.BACKUP / name),
        sha256=digest,
        kind="B",
        input_contract=state["input_contract"],
        arm="TS",
        seed=0,
        domain="Q-dynamic",
        update=32,
        committed=True,
        fixture_source_updates=0,
    )
    generations = spec.pool("TS", 32, {"32": reference}, 0, "Q-dynamic")
    bindings = {"0": dict(table="current", opponents=[reference] * 3, pool_version=32)}
    replacements: list[dict[int, Any]] = [{}, {}]
    for environment in range(4):
        replacements[environment // 2][environment % 2] = spec.episode(
            environment, "TS", 0, "Q-dynamic", generations, bindings
        )
    outputs = trainer.workers.exchange("reset", replacements)
    trainer.frames = [outputs[i // 2][i % 2]["frame"] for i in range(4)]
    trainer.bindings = bindings
    trainer.generations = generations
    try:
        saved = copy.deepcopy(trainer.snapshot())
        ops.save(prefix + "/base.pkl.gz", saved)
        metrics = trainer.unit(lease)
        expected = trainer.snapshot()
    finally:
        trainer.close()
    restored = Trainer("TS", 0, assets, ops.load(prefix + "/base.pkl.gz"), "Q-dynamic")
    try:
        equal(saved, restored.snapshot())
        actual = restored.unit(lease)
        equal(expected, restored.snapshot())
        if metrics["trace_sha256"] != actual["trace_sha256"]:
            raise ValueError("dynamic opponent recovery diverged")
    finally:
        restored.close()
    ops.put(
        prefix + "/result.json",
        dict(
            status="PASS",
            fixture_generation=32,
            actual_starting_updates=0,
            actual_complete_updates=2,
            production_updates=0,
            real_transformer_opponents=True,
        ),
    )


class CrossLane(Lane):
    def advance(self) -> None:
        return


def crossplay(s: int, index: int) -> None:
    lease = setup("train", 300)
    rows = []
    permutation = list(itertools.permutations(spec.ARMS[1:]))[index % 6]
    order = ["MF", *permutation]
    for rotation in range(4):
        arms = order[rotation:] + order[:rotation]
        refs = [endpoint(f"{arm}_s{s}") for arm in arms]
        models = []
        rngs = []
        for seat, ref in enumerate(refs):
            if not isinstance(ref, dict):
                raise ValueError("crossplay requires network endpoints")
            temporary = Neural(ref, spec.seed("cross-model", s, index, seat), seat)
            models.append(copy.deepcopy(temporary.model).to("cuda").eval())
            rngs.append(
                torch.Generator(device="cuda").manual_seed(
                    spec.seed("cross-focal", s, index, rotation, seat)
                )
            )
            del temporary
        scenario = dict(
            table="crossplay",
            episode=index * 4 + rotation,
            seat=0,
            opponents=refs[1:],
            seed=spec.seed("cross-game", s, index),
            stream=f"{spec.TASK}/cross/{s}",
        )
        lane = CrossLane(Path(ops.get("control/manifest.json")["experts"]), scenario)
        while not lane.env.done:
            lease.check()
            actor = lane.env.agent_selection
            f = encode(lane.env, actor)
            with torch.inference_mode():
                logits, _ = models[actor](
                    torch.as_tensor(f.entities, device="cuda")[None],
                    torch.as_tensor(f.padding, device="cuda")[None],
                )
                mask = torch.as_tensor(f.action_mask, device="cuda")
                probs = torch.softmax(logits[0].masked_fill(~mask, -torch.inf), -1)
                sampled = int(torch.multinomial(probs, 1, generator=rngs[actor]))
                action = (
                    sampled
                    if lane.env.state.pending_decision.kind.value == "choose_role"
                    else int(probs.argmax())
                )
            lane.step(action)
        game = lane.result()
        game["terminal_rank"] = terminal_rank(game["ranking_groups"], 0)
        game = json.loads(encoded(game))
        game["trajectory"] = replay(game, None, None, lease.check)
        game["arms"] = arms
        rows.append(game)
    name = f"crossplay/s{s}/{index:03}"
    digest = ops.save(name + ".pkl.gz", rows)
    ops.put(
        name + ".json", dict(payload=name + ".pkl.gz", sha256=digest, games=4, diagnostic_only=True)
    )


def test_analysis() -> None:
    from scripts.generalist_analysis import blocks, interval

    selection = ops.get("analysis/selection.json")
    if not selection["eligible"]:
        raise ValueError("TEST selection absent")
    arm = selection["arm"]
    names = [f"{arm}_s{s}" for s in range(3)] + list(spec.P) + ["E6"]
    data = {c: {t: blocks(c, "H_role", t) for t in ("X1", "X2", "X3")} for c in names}
    rng = np.random.default_rng(spec.seed("bootstrap", "test"))
    seed_draw = rng.integers(0, 3, (10000, 3))
    estimates = {}
    win_estimate = None
    for t in ("X1", "X2", "X3"):
        draws = rng.integers(0, spec.scenarios(t), (10000, spec.scenarios(t)))
        matrix = np.stack(
            [
                data[f"P{s}"][t]["rank"][draws].mean(1)
                - data[f"{arm}_s{s}"][t]["rank"][draws].mean(1)
                for s in range(3)
            ],
            1,
        )
        per_seed = [
            float(data[f"P{s}"][t]["rank"].mean() - data[f"{arm}_s{s}"][t]["rank"].mean())
            for s in range(3)
        ]
        estimates[t] = dict(
            **interval(sum(per_seed) / 3, np.take_along_axis(matrix, seed_draw, axis=1).mean(1)),
            per_seed=per_seed,
            draws=matrix,
        )
        if t == "X1":
            wins = np.stack([data[f"{arm}_s{s}"][t]["win"][draws].mean(1) for s in range(3)], 1)
            point = sum(float(data[f"{arm}_s{s}"][t]["win"].mean()) for s in range(3)) / 3
            win_estimate = interval(point, np.take_along_axis(wins, seed_draw, axis=1).mean(1))
    matrix = sum(estimates[t]["draws"] for t in estimates) / 3
    per_seed = [sum(estimates[t]["per_seed"][s] for t in estimates) / 3 for s in range(3)]
    total = interval(sum(per_seed) / 3, np.take_along_axis(matrix, seed_draw, axis=1).mean(1))
    win_gain = (
        sum(
            float(data[f"{arm}_s{s}"]["X1"]["win"].mean() - data[f"P{s}"]["X1"]["win"].mean())
            for s in range(3)
        )
        / 3
    )
    passed = bool(
        total["mean"] >= 0.1
        and total["interval"][0] > 0
        and min(per_seed) > 0
        and estimates["X1"]["mean"] >= 0.2
        and estimates["X1"]["interval"][0] > 0
        and win_gain >= 0.05
        and min(estimates[t]["mean"] for t in ("X2", "X3")) >= -0.1
    )
    for row in estimates.values():
        del row["draws"]
    ops.put(
        "analysis/test.json",
        dict(
            status="COMPLETE",
            confirmed=passed,
            arm=arm,
            overall=total,
            tables=estimates,
            win_gain=win_gain,
            promotion=False,
            absolute_evolver_win=win_estimate,
            competitive=bool(win_estimate is not None and win_estimate["interval"][0] > 0.25),
            stable_victory=bool(win_estimate is not None and win_estimate["interval"][0] > 0.5),
            mean={
                c: {t: {k: float(v.mean()) for k, v in cols.items()} for t, cols in tables.items()}
                for c, tables in data.items()
            },
        ),
    )


if __name__ == "__main__":
    if sys.argv[1] == "interfaces":
        interfaces()
    elif sys.argv[1] == "crossplay":
        crossplay(int(sys.argv[2]), int(sys.argv[3]))
    else:
        test_analysis()
