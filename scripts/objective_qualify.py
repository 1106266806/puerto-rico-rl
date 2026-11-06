"""True update identity, legacy-path equivalence and diagnostic noninterference."""

# ruff: noqa: E402
from __future__ import annotations

import gc
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import torch

from puerto_rico.rl import expert_pool_credit_train as base
from puerto_rico.rl import objective_spec as spec
from puerto_rico.rl.objective_runtime import Trainer
from scripts import objective_ops as ops
from scripts.objective_binding import bind
from scripts.objective_work import setup, weight
from scripts.qualify_expert_pool_p2 import equal


def main():
    import uuid

    attempt = uuid.uuid4().hex
    lease = setup("Q-equivalence", 900)
    assets = Path(ops.get("control/manifest.json")["expert_backup"])
    initial = {}
    for s in range(3):
        parent = None
        for arm in spec.ARMS:
            trainer = Trainer(arm, s, assets)
            try:
                state = trainer.snapshot()
                if state["updates"] or state["partial"] or state["optimizer"]["state"]:
                    raise ValueError("fresh parent initialization is not fresh")
                if parent is not None:
                    equal(parent, state["model"])
                parent = state["model"]
                row = ops.latest(arm, s)
                if row is None:
                    row = ops.commit_state(
                        arm,
                        s,
                        state,
                        dict(initial=True, parent_sha256=state["parent_sha256"]),
                        "train",
                    )
                else:
                    if row["update"] != 0:
                        raise ValueError("qualification cannot touch started production")
                    equal(state, ops.load(row["payload"], row["sha256"]))
                weight(arm, s, state, "train")
                initial[f"{arm}/s{s}"] = row["sha256"]
            finally:
                trainer.close()
            gc.collect()
            torch.cuda.empty_cache()
    trainer = Trainer("A", 0, assets, domain="Q-equivalence", diagnostics=False)
    try:
        state = trainer.snapshot()
        name = f"qualification/equivalence/{attempt}/start.pkl.gz"
        digest = ops.save(name, state)
        trainer.unit(lease)
        expected = trainer.snapshot()
    finally:
        trainer.close()
    for mode in ("diagnostics", "legacy"):
        restored = ops.load(name, digest)
        trainer = Trainer(
            "A", 0, assets, restored, "Q-equivalence", diagnostics=mode == "diagnostics"
        )
        try:
            if mode == "legacy":
                trainer._unit = types.MethodType(base.Trainer._unit, trainer)
            trainer.unit(lease)
            equal(expected, trainer.snapshot())
        finally:
            trainer.close()
        gc.collect()
        torch.cuda.empty_cache()
    # Reuse real nonzero Mayor/storage cursor and native timeout/duplicate-lock evidence.
    from puerto_rico.rl.objective_runtime import Lane, Neural
    from scripts import generalist_micro_qual as micro

    module = bind(micro, ops=ops, spec=spec, setup=setup, Lane=Lane, Neural=Neural)
    if not (ops.PRIMARY / "qualification/micro/result.json").exists():
        from scripts.objective_binding import adapted

        micro_main = adapted(
            micro.main,
            vars(module),
            [
                (
                    'f"qualification/micro/{kind}.pkl.gz"',
                    f'f"qualification/micro/{attempt}/{{kind}}.pkl.gz"',
                )
            ],
        )
        micro_main()
    import copy

    import numpy as np

    from puerto_rico.rl.expert_pool_p2_observation import encode

    scenario = spec.episode(0, "A", 0, "Q-hidden", spec.pool("A", 0, {}), {})
    lane = Lane(assets, scenario)
    hidden = copy.deepcopy(lane.env)
    before = encode(lane.env, lane.seat)
    for p in hidden.state.players:
        if p.seat != lane.seat:
            p.secret_vp += 37
    hidden.state.plantation_deck.reverse()
    after = encode(hidden, lane.seat)
    if not (
        np.array_equal(before.entities, after.entities)
        and np.array_equal(before.action_mask, after.action_mask)
    ):
        raise ValueError("hidden state leaked into objective policy input")
    from experiment_ops.native import controller_lock, verify_exit

    from scripts import p2_native

    root = ops.CONTROL / "native_qualification"
    previous = set(root.glob("command_*"))
    try:
        p2_native.run(
            [str(ops.PYTHON), "-c", "import time; time.sleep(30)"],
            ROOT,
            root,
            ops.cutoff("07:30"),
            1,
        )
    except Exception:
        pass
    else:
        raise ValueError("native timeout fault did not trigger")
    from experiment_ops.core import publish, read

    commands = set(root.glob("command_*")) - previous
    if len(commands) != 1:
        raise ValueError("native timeout command identity ambiguous")
    closed = read(next(iter(commands)) / "closed.json")
    if not closed["population"]:
        raise ValueError("native timeout population not captured")
    for identity in closed["population"]:
        publish(
            root
            / "child_population/native"
            / f"{identity['pid']}_{identity['created_ticks']}.json",
            identity,
        )
    proof = verify_exit([root / "child_population"], [])
    if proof["status"] != "PASS":
        raise ValueError("timed-out native process survived")
    with controller_lock(ops.CONTROL / "duplicate_qualification"):
        import subprocess

        lock_path = repr(str(ops.CONTROL / "duplicate_qualification"))
        process = subprocess.run(
            [
                str(ops.PYTHON),
                "-c",
                "from pathlib import Path; from experiment_ops.native import controller_lock;\n"
                "with controller_lock(Path(" + lock_path + ")):pass",
            ],
            cwd=ROOT,
            capture_output=True,
        )
        if process.returncode == 0 or b"another revision controller" not in process.stderr:
            raise ValueError("duplicate controller was not rejected")
    ops.put(
        "qualification/extra.json",
        dict(
            status="PASS",
            initial=initial,
            diagnostic_toggle_full_update="PASS",
            A_original_full_update="PASS",
            micro=ops.get("qualification/micro/result.json"),
            native_timeout=proof,
            duplicate_controller="PASS",
            hidden_isolation="PASS",
            production_samples=0,
        ),
    )


if __name__ == "__main__":
    main()
