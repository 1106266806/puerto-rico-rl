"""One bounded factorial work unit; all scientific execution uses this entry."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import copy
import gc
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import torch
from experiment_ops.core import Deadline, encoded
from experiment_ops.native import register

from puerto_rico.rl import generalist_spec as spec
from puerto_rico.rl.expert_pool_credit_train import Resources, configure
from puerto_rico.rl.generalist_runtime import Lane, Neural, Trainer, registry
from scripts import generalist_ops as ops
from scripts.p2_transactions import fingerprint
from scripts.qualify_expert_pool_p2 import equal
from scripts.role_ident_replay import replay


def setup(domain: str, maximum: int) -> Any:
    register(ops.CONTROL / "workers")
    ops.configure()
    ops.freeze_check()
    configure()
    ops.guard()
    if domain == "train":
        if ops.get("control/input_inventory.json")["status"] != "PASS":
            raise ValueError("production required input inventory missing")
        if ops.get("control/qualification.json")["status"] != "PASS":
            raise ValueError("production qualification missing")
        if os.environ.get("NIGHT_WORKLOAD") != "TRAINING":
            raise ValueError("production requires admitted schema-2 task")
        from scripts.night_resume import read_resume_receipt, verify_resume

        _, resume = read_resume_receipt()
        verify_resume(ROOT, resume)
    return Deadline(ops.cutoff("07:30") - 120, maximum)


def weight(arm: str, s: int, state: Any, domain: str) -> None:
    name = f"{domain}/{arm}/s{s}/policies/{state['updates']:04}.json"
    exists = [(root / name).exists() for root in (ops.PRIMARY, ops.BACKUP)]
    if any(exists):
        if not all(exists):
            raise ValueError("half-published policy receipt requires explicit repair")
        reference = ops.get(name)
        if reference["model_fingerprint"] != fingerprint(state["model"]):
            raise ValueError("policy reference differs from committed model")
        return
    reference = ops.publish_weights(arm, s, state, domain)
    ops.put(name, reference)


def train(arm: str, s: int, domain: str = "train") -> None:
    lease = setup(domain, 600)
    start = time.perf_counter()
    previous = ops.latest(arm, s, domain)
    saved = None if previous is None else ops.load(previous["payload"], previous["sha256"])
    if saved and saved["updates"] >= 96:
        return
    trainer = Trainer(arm, s, Path(ops.get("control/manifest.json")["experts"]), saved, domain)
    try:
        if domain == "train":
            from scripts.night_resume import read_resume_receipt

            _, resume = read_resume_receipt()
            admitted = resume["cursor"][f"{arm}/s{s}"]
            if trainer.updates < admitted["updates"]:
                raise ValueError("worker cursor precedes admitted restore")
            if admitted.get("fresh_factory") and previous is None:
                if fingerprint(trainer.model.state_dict()) != admitted["initial_model_fingerprint"]:
                    raise ValueError("worker factory differs from admitted initialization")
            if previous is not None:
                if fingerprint(saved) != previous["state_fingerprint"]:
                    raise ValueError("worker full-state fingerprint mismatch")
                if not admitted.get("fresh_factory"):
                    anchor = ops.get(ops.receipt(arm, s, admitted["updates"]))
                    from experiment_ops.core import sha

                    if (
                        sha(ops.BACKUP / ops.receipt(arm, s, anchor["update"]))
                        != admitted["receipt_sha256"]
                    ):
                        raise ValueError("worker receipt ancestry differs from restore")
        if previous is None:
            state = trainer.snapshot()
            ops.commit_state(
                arm,
                s,
                state,
                dict(initial=True, parameters=sum(p.numel() for p in trainer.model.parameters())),
                domain,
            )
            weight(arm, s, state, domain)
        elif trainer.updates % 16 == 0:
            weight(arm, s, saved, domain)
        trainer.generations = spec.pool(
            arm, trainer.updates, ops.snapshots(arm, s, domain), s, domain
        )

        def progress(state: Any, phase: str) -> None:
            # The last fully committed cursor remains authoritative after a failed unit.
            # Partial attempts are preserved as evidence, never silently counted.
            if phase == "INTERRUPTED":
                ops.save(f"attempts/{domain}/{arm}/s{s}/{time.time_ns()}.pkl.gz", state)

        metrics = trainer.unit(lease, progress=progress)
        state = trainer.snapshot()
        metrics["whole_unit_seconds"] = time.perf_counter() - start
        ops.commit_state(arm, s, state, metrics, domain)
        if state["updates"] % 16 == 0:
            weight(arm, s, state, domain)
        print(
            json.dumps(
                dict(
                    run=f"{arm}/s{s}",
                    update=state["updates"],
                    domain=domain,
                    seconds=metrics["whole_unit_seconds"],
                )
            ),
            flush=True,
        )
    finally:
        trainer.close()


def qualification(arm: str) -> None:
    """Fresh full updates and actual backup next-update equivalence, both fault sites."""
    domain = "Q-" + arm
    lease = setup(domain, 900)
    assets = Path(ops.get("control/manifest.json")["expert_backup"])
    trainer = Trainer(arm, 0, assets, domain=domain)
    try:
        trainer.unit(lease)
        saved = trainer.snapshot()
        name = f"qualification/{arm}/base.pkl.gz"
        digest = ops.save(name, saved)
        metrics = trainer.unit(lease)
        expected = trainer.snapshot()
    finally:
        trainer.close()
    gc.collect()
    torch.cuda.empty_cache()
    checks = {}
    for site in ("cold", "collection", "optimization"):
        state = ops.load(name, digest)
        trainer = Trainer(arm, 0, assets, state, domain)
        interrupted: list[Any] = []
        try:
            equal(state, trainer.snapshot())
            if site != "cold":

                def interrupt(phase: str, step: int, site: str = site) -> None:
                    if phase == site and step == (137 if site == "collection" else 7):
                        raise RuntimeError("intentional-generalist-qualification-interrupt")

                def capture(value: Any, phase: str, interrupted: Any = interrupted) -> None:
                    if phase == "INTERRUPTED":
                        interrupted.append(value)

                try:
                    trainer.unit(lease, interrupt=interrupt, progress=capture)
                except RuntimeError as error:
                    if str(error) != "intentional-generalist-qualification-interrupt":
                        raise
                else:
                    raise ValueError("fault injection did not trigger")
                if len(interrupted) != 1:
                    raise ValueError("consistent interruption state missing")
                trainer.close()
                interrupted_name = f"qualification/{arm}/{site}.pkl.gz"
                ops.save(interrupted_name, interrupted[0])
                trainer = Trainer(arm, 0, assets, ops.load(interrupted_name), domain)
            actual = trainer.unit(lease)
            equal(expected, trainer.snapshot())
            if metrics["trace_sha256"] != actual["trace_sha256"]:
                raise ValueError("recovered trajectory differs")
            checks[site] = "PASS"
        finally:
            trainer.close()
        gc.collect()
        torch.cuda.empty_cache()
    ops.put(
        f"qualification/{arm}/result.json",
        dict(status="PASS", checks=checks, new_samples=5 * 2048, production_samples=0),
    )


def endpoint(name: str) -> dict[str, Any] | str:
    if name == "QTransformer" and os.environ.get("GENERALIST_ENGINEERING") == "Q-evaluation":
        attempt = ops.get("qualification/interfaces.json")["attempt"]
        state = ops.load(f"qualification/dynamic/{attempt}/base.pkl.gz")
        return cast(dict[str, Any], state["generalist"]["pool"]["current"])
    if name in spec.P:
        return cast(dict[str, Any], registry()["parents"][name])
    if name in ("E6", "Strategic"):
        return name
    arm, s = name.split("_")
    row = ops.get(f"train/{arm}/{s}/policies/0096.json")
    final = ops.latest(arm, int(s[1:]))
    if final["update"] != 96 or (
        row["arm"],
        row["seed"],
        row["domain"],
        row["update"],
        row["kind"],
    ) != (arm, int(s[1:]), "train", 96, spec.kind(arm)):
        raise ValueError("fixed endpoint reference identity differs")
    return cast(dict[str, Any], row)


def evaluate(condition: str, mode: str, table: str, index: int) -> None:
    started = time.perf_counter()
    engineering = os.environ.get("GENERALIST_ENGINEERING") == "Q-evaluation"
    lease = setup("Q-evaluation" if engineering else "train", 300)
    if engineering and table.startswith("X"):
        raise ValueError("TEST excluded from engineering evaluation")
    if table.startswith("X"):
        if ops.get("analysis/selection.json")["eligible"] is not True:
            raise ValueError("TEST not admitted")
    root = (
        "qualification/" if engineering else ""
    ) + f"evaluation/{condition}/{mode}/{table}/{index:03}"
    if (ops.PRIMARY / (root + ".json")).exists():
        ops.get(root + ".json")
        return
    resource = Resources("cuda")
    reference = endpoint(condition)
    model = None
    if isinstance(reference, dict):
        temporary = Neural(reference, spec.seed("eval-bootstrap", condition), 0)
        model = copy.deepcopy(temporary.model).to("cuda").eval()
        del temporary
    games = []
    for seat in range(4):
        lease.check()
        ops.guard()
        resource.check()
        scenario = spec.evaluation(table, index, seat, mode)
        if engineering:
            scenario["seed"] = spec.seed("Q-evaluation", table, index)
            scenario["stream"] = "Q-evaluation/" + scenario["stream"]
        lane = Lane(
            Path(ops.get("control/manifest.json")["experts"]),
            scenario,
            "E6" if reference == "E6" else None,
        )
        rng = torch.Generator(device="cuda").manual_seed(
            spec.seed("Q-eval-focal" if engineering else "eval-focal", mode, table, index, seat)
        )
        focal: Any = None
        if model is None:
            if reference == "E6":
                focal = lane.focal
            else:
                from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot

                focal = StrategicHeuristicBot()
        diagnostics: dict[str, Any] = {}
        while not lane.env.done:
            lease.check()
            frame = lane.frame()
            if model is None:
                if reference == "E6":
                    focal.notify(lane.env.state)
                    action = focal.act_env(lane.env)
                else:
                    action = focal.act(
                        lane.env.observe(seat),
                        lane.env.state.pending_decision,
                        lane.env.action_mask(),
                    )
            else:
                with torch.inference_mode():
                    logits, _ = model(
                        torch.as_tensor(frame["entities"], device="cuda")[None],
                        torch.as_tensor(frame["padding"], device="cuda")[None],
                    )
                    mask = torch.as_tensor(frame["mask"], device="cuda")
                    probs = torch.softmax(logits[0].masked_fill(~mask, -torch.inf), -1)
                    candidate = int(torch.multinomial(probs, 1, generator=rng))
                    action = (
                        candidate
                        if mode == "sample"
                        or mode == "H_role"
                        and frame["decision"] == "choose_role"
                        else int(probs.argmax())
                    )
                    entry = diagnostics.setdefault(
                        frame["decision"], dict(count=0, entropy=0.0, actions={})
                    )
                    entry["count"] += 1
                    entry["entropy"] += float(-(probs * probs.clamp_min(1e-30).log()).sum())
                    entry["actions"][str(action)] = entry["actions"].get(str(action), 0) + 1
            lane.transition(int(action))
        game = lane.result()
        from puerto_rico.rl.rewards import terminal_rank

        game["terminal_rank"] = terminal_rank(game["ranking_groups"], seat)
        game = json.loads(encoded(game))
        trajectory = replay(game, None, None, lease.check)
        game["trajectory"] = trajectory
        game["diagnostics"] = diagnostics
        games.append(game)
    digest = ops.save(root + ".pkl.gz", games)
    ops.put(
        root + ".json",
        dict(
            payload=root + ".pkl.gz",
            sha256=digest,
            games=4,
            condition=condition,
            mode=mode,
            table=table,
            index=index,
            resources=resource.check(),
            seconds=time.perf_counter() - started,
        ),
    )


def cold(arm: str, s: int) -> None:
    setup("train", 600)
    row = ops.latest(arm, s)
    state = ops.load(row["payload"], row["sha256"])
    trainer = Trainer(arm, s, Path(ops.get("control/manifest.json")["expert_backup"]), state)
    try:
        equal(state, trainer.snapshot())
    finally:
        trainer.close()
    ops.put(
        f"control/final_restore/{arm}_s{s}.json",
        dict(
            status="PASS",
            new_samples=0,
            new_updates=0,
            update=row["update"],
            state_fingerprint=fingerprint(state),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("train", "qualify", "evaluate", "cold"))
    parser.add_argument("args", nargs="*")
    args = parser.parse_args()
    if args.command == "train":
        train(args.args[0], int(args.args[1]))
    elif args.command == "qualify":
        qualification(args.args[0])
    elif args.command == "cold":
        cold(args.args[0], int(args.args[1]))
    else:
        evaluate(args.args[0], args.args[1], args.args[2], int(args.args[3]))
