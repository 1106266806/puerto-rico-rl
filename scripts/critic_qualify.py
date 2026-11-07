"""Per-parent actual full-update equivalence, cold recovery and native qualification."""

# ruff: noqa: E402
import gc
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import torch

from puerto_rico.rl import critic_spec as spec
from puerto_rico.rl import expert_pool_credit_train as base
from puerto_rico.rl.critic_runtime import Lane, Neural, Trainer, registry
from scripts import critic_ops as ops
from scripts.critic_binding import adapted, bind
from scripts.critic_work import setup, weight
from scripts.qualify_expert_pool_p2 import equal


def path(arm, s):
    import uuid

    lease = setup("Q-" + arm, 900)
    assets = Path(ops.get("control/manifest.json")["expert_backup"])
    domain = f"Q-{arm}-{s}"
    t = Trainer(arm, s, assets, domain=domain)
    initial = t.snapshot()
    attempt = f"qualification/v2/{arm}/s{s}/attempts/{uuid.uuid4().hex}"
    start = attempt + "/initial.pkl.gz"
    digest = ops.save(start, initial)
    try:
        t.unit(lease)
        expected = t.snapshot()
        expected_sha = ops.save(attempt + "/expected.pkl.gz", expected)
    finally:
        t.close()
    checks = {"continuous": "PASS"}
    for mode in ("collection", "optimization", "diagnostics_off") + (
        ("legacy_math",) if arm == "S" else ()
    ):
        gc.collect()
        torch.cuda.empty_cache()
        t = Trainer(
            arm, s, assets, ops.load(start, digest), domain, diagnostics=mode != "diagnostics_off"
        )
        try:
            equal(ops.load(start, digest), t.snapshot())
            if mode in ("collection", "optimization"):
                captured = []

                def interrupt(phase, step, mode=mode):
                    if phase == mode and step == (137 if mode == "collection" else 7):
                        raise RuntimeError("intentional-critic-interrupt")

                def progress(state, phase, captured=captured):
                    if phase == "INTERRUPTED":
                        captured.append(state)

                try:
                    t.unit(lease, interrupt=interrupt, progress=progress)
                except RuntimeError as error:
                    if str(error) != "intentional-critic-interrupt":
                        raise
                else:
                    raise ValueError("fault site not exercised")
                if len(captured) != 1:
                    raise ValueError("interruption state missing")
                t.close()
                name = attempt + f"/{mode}.pkl.gz"
                sha = ops.save(name, captured[0])
                t = Trainer(arm, s, assets, ops.load(name, sha), domain)
            if mode == "legacy_math":
                import types

                fn = adapted(
                    base.Trainer._unit,
                    dict(vars(base)),
                    [
                        (
                            '0.99 ** int(v["semantic_commit"]) if self.group[1] == "1" else 0.99',
                            '1.0 ** int(v["semantic_commit"])',
                        )
                    ],
                )
                t._unit = types.MethodType(fn, t)
            t.unit(lease)
            equal(expected, t.snapshot())
            checks[mode] = "PASS"
        finally:
            t.close()
    # Production initial state is independently initialized in the train domain.
    t = Trainer(arm, s, assets)
    try:
        state = t.snapshot()
        if state["updates"] or state["optimizer"]["state"] or state["partial"]:
            raise ValueError("production factory not fresh")
        row = ops.latest(arm, s)
        if row is None:
            ops.commit_state(
                arm,
                s,
                state,
                dict(initial=True, parameters=sum(p.numel() for p in t.model.parameters())),
                "train",
            )
        else:
            equal(state, ops.load(row["payload"], row["sha256"]))
        weight(arm, s, state, "train")
    finally:
        t.close()
    ops.put(
        f"qualification/v2/{arm}/s{s}/result.json",
        dict(
            status="PASS",
            checks=checks,
            expected_state=attempt + "/expected.pkl.gz",
            expected_state_sha256=expected_sha,
            complete_engineering_updates=5 if arm == "S" else 4,
            production_updates=0,
        ),
    )


def extra():
    from scripts import generalist_micro_qual as micro
    from scripts.critic_work import setup as current_setup

    assets = Path(ops.get("control/manifest.json")["expert_backup"])
    current = bind(micro, ops=ops, spec=spec, Lane=Lane, Neural=Neural, setup=current_setup)
    current.main()
    import copy

    import numpy as np

    from puerto_rico.rl.expert_pool_p2_observation import encode

    lane = Lane(assets, spec.episode(0, "S", 0, "Q-hidden", spec.pool("S", 0, {}), {}))
    hidden = copy.deepcopy(lane.env)
    a = encode(lane.env, lane.seat)
    hidden.state.plantation_deck.reverse()
    for p in hidden.state.players:
        if p.seat != lane.seat:
            p.secret_vp += 37
    b = encode(hidden, lane.seat)
    assert np.array_equal(a.entities, b.entities) and np.array_equal(a.action_mask, b.action_mask)
    # Reuse the native timeout/lock checks, while retaining all their real evidence.
    import inspect

    from scripts import objective_qualify as previous

    source = inspect.getsource(previous.main)
    tail = source[
        source.index(
            "    from experiment_ops.native import controller_lock, verify_exit"
        ) : source.index('    ops.put(\n        "qualification/extra.json"')
    ]
    namespace = dict(vars(previous), ops=ops, ROOT=ROOT)
    exec(compile("def native():\n" + tail, "<critic native qualification>", "exec"), namespace)
    namespace["native"]()
    for s in range(3):
        states = []
        for arm in spec.ARMS:
            row = ops.latest(arm, s)
            states.append(ops.load(row["payload"], row["sha256"]))
        shared = states[0]["model"]
        independent = states[1]["model"]
        for key, value in shared.items():
            equal(value, independent[key])
        for key, value in shared.items():
            if key.startswith("encoder."):
                equal(value, independent["critic_encoder." + key[len("encoder.") :]])
        equal(states[0]["torch"], states[1]["torch"])
        equal(states[0]["cuda"], states[1]["cuda"])
    ops.put(
        "qualification/extra.json",
        dict(
            status="PASS",
            native_timeout_and_duplicate_lock="PASS",
            micro=ops.get("qualification/micro/result.json"),
            hidden_isolation="PASS",
            initial_pi_v_and_rng="PASS",
            production_updates=0,
        ),
    )


def entry():
    from scripts.critic_work import evaluate, train

    os.environ["GENERALIST_ENGINEERING"] = "Q-evaluation"
    stage = sys.argv[2]
    # The pipeline's exact entrypoint is exercised with a fixed smaller Q seed domain.
    if stage == "train":
        for arm in spec.ARMS:
            while (ops.latest(arm, 0, "Q-entry") or {"update": 0})["update"] < 2:
                train(arm, 0, domain="Q-entry")
            row = ops.latest(arm, 0, "Q-entry")
            if row["update"] != 2:
                raise ValueError("Q-entry budget overshoot")
            weight(arm, 0, ops.load(row["payload"], row["sha256"]), "Q-entry")
        ops.put("qualification/entry_train.json", dict(status="PASS", engineering_updates=4))
        return
    # Q endpoints point to Q updates, never to formal weights.
    import scripts.critic_work as work

    def endpoint(name):
        if name in spec.P:
            return registry()["parents"][name]
        if name in ("E6", "Strategic"):
            return name
        arm, s = name.split("_")
        return ops.get(f"Q-entry/{arm}/{s}/policies/0002.json")

    work._evaluate.__globals__["endpoint"] = endpoint
    names = ["S_s0", "D_s0", "P0", "E6", "Strategic"]
    if stage == "evaluate":
        name, mode, table = sys.argv[3:6]
        if name not in names or table not in [f"D{i}" for i in range(1, 9)]:
            raise ValueError("invalid Q evaluation identity")
        evaluate(name, mode, table, 0)
        return
    # Midpoint uses the same evaluator with a disjoint receipt namespace.
    mid = adapted(
        work.original.evaluate,
        {**vars(work._work), "endpoint": endpoint, "EvaluationTrace": work.EvaluationTrace},
        work._EVAL_CHANGES
        + [
            (
                '+ f"evaluation/{condition}/{mode}/{table}/{index:03}"',
                '+ f"entry_midpoint/{condition}/{mode}/{table}/{index:03}"',
            )
        ],
    )
    if stage == "midpoint":
        name, table = sys.argv[3:5]
        if name not in names[:2] or table not in ("D1", "D2", "D3", "D7"):
            raise ValueError("invalid Q midpoint")
        work.evaluation_environment(name)
        mid(name, "sample", table, 0)
        return
    if stage != "analyze":
        raise ValueError("unknown Q-entry stage")
    from scripts.critic_closeout import calibration
    from scripts.generalist_analysis import metrics

    checked = 0
    calibrated = []
    for p in (ops.PRIMARY / "qualification/evaluation").rglob("*.json"):
        row = ops.get(p.relative_to(ops.PRIMARY).as_posix())
        for game in ops.load(row["payload"], row["sha256"]):
            metrics(game)
            checked += 1
            calibrated.extend(
                (r["value"], game["terminal_rank"]) for r in game["critic_calibration"]
            )
    if checked != 256:
        raise ValueError("Q main/sensitivity count differs")
    if not calibrated:
        raise ValueError("Q value calibration has no records")
    ops.put(
        "qualification/read_analysis.json",
        dict(
            status="PASS",
            checked_games=checked,
            calibration=calibration(calibrated),
            production_games=0,
        ),
    )
    ops.put(
        "qualification/entry.json",
        dict(status="PASS", engineering_updates=4, engineering_games=288, production_games=0),
    )


if __name__ == "__main__":
    if sys.argv[1] == "extra":
        extra()
    elif sys.argv[1] == "entry":
        entry()
    else:
        path(sys.argv[1], int(sys.argv[2]))
