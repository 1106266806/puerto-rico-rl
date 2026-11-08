"""Bounded G1 student roots and paired continuations, with no learning."""

# ruff: noqa: E402 -- standalone worker bootstrap.
from __future__ import annotations

import copy
import json
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import torch
from experiment_ops.core import Deadline
from experiment_ops.native import controller_lock, register

from puerto_rico.core.actions import BuildBuilding, SellGood
from puerto_rico.core.engine import apply_action, legal_actions
from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
from puerto_rico.rl import expert_pool_storage_v2 as storage
from puerto_rico.rl.expert_pool_credit_train import Resources
from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_data import actor_semantic, joint, parent_model, scene
from scripts.e6_student_g0 import micro_plan
from scripts.e6_student_game import Game
from scripts.e6_student_guidance_selection import KINDS
from scripts.e6_student_query import seed
from scripts.e6_student_rev02_parity import Lane
from scripts.p2_transactions import fingerprint


def admit() -> None:
    ops.freeze_check()
    if ops.get("qualification/G0_complete.json")["status"] != "PASS":
        raise ValueError("complete G0 is required before G1")
    if ops.get("qualification/boundary_acceptance.json")["status"] != "PASS":
        raise ValueError("complete G0 building/production boundaries are required before G1")


def eligible(env, label) -> bool:
    if not label["nonforced"] or label["kind"] not in KINDS or not 1 <= label["round"] <= 6:
        return False
    if label["kind"] not in {"choose_building_or_pass", "choose_good_or_pass"}:
        return True
    options = legal_actions(env.state, env.agent_selection)
    if label["kind"] == "choose_building_or_pass":
        return any(isinstance(a, BuildBuilding) for a in options)
    for action in options:
        if isinstance(action, SellGood):
            shadow = pickle.loads(pickle.dumps(env.state, protocol=5))
            seat = env.agent_selection
            before = shadow.players[seat].doubloons
            apply_action(shadow, action)
            if shadow.players[seat].doubloons > before:
                return True
    return False


def collect(index: int) -> None:
    if type(index) is not int or index not in range(384):
        raise ValueError("unregistered G1 student root game")
    register(ops.CONTROL / "guidance_collect")
    admit()
    torch.set_num_threads(1)
    lease, resource = Deadline(ops.cutoff("07:30") - 120, 300), Resources("cpu")
    parent, local = divmod(index, 128)
    spec = scene("G", parent, 0, local)
    model, parent_sha = parent_model(parent)
    game = Game(spec, model)
    root = f"guidance/collection/attempt00/{index:03}"
    if (ops.PRIMARY / (root + ".json")).exists():
        raise ValueError("G1 game already has a preserved receipt")
    best, pending = {}, None
    start = time.time()

    def checkpoint(site, current):
        nonlocal pending
        lease.check()
        resource.check()
        if site == "before_action":
            label = current.pending_label
            previous = best.get(label["kind"])
            if eligible(current.lane.env, label) and (
                previous is None or label["uid"] < previous["metadata"]["uid"]
            ):
                pending = dict(joint=joint(current.lane, current.rng), label=copy.deepcopy(label))
            else:
                pending = None
        elif site == "after_action":
            actual = action_to_dict(current.lane.env._last_action)
            current.pending_label["actual_action"] = actual
            if pending is not None and pending["label"]["action"] != actual:
                label = pending["label"]
                metadata = dict(
                    uid=label["uid"],
                    kind=label["kind"],
                    parent=parent,
                    seat=spec["seat"],
                    scene_group=local // 4,
                    game=index,
                    semantic_sequence=label["semantic_sequence"],
                    round=label["round"],
                )
                best[label["kind"]] = dict(
                    metadata=metadata,
                    joint=pending["joint"],
                    parent_sha=parent_sha,
                    P=actual,
                    E=label["action"],
                    original_post_hash=state_hash(current.lane.env.state),
                )
            pending = None
        return False

    with controller_lock(ops.CONTROL / "guidance_collect"):
        try:
            result, candidates = game.run(lambda: (lease.check(), resource.check()), checkpoint)
            roots = []
            for kind, value in sorted(best.items()):
                name = root + "_roots/" + kind + ".pkl.gz"
                digest = ops.save(name, value)
                roots.append(dict(**value["metadata"], payload=name, sha256=digest))
            digest = ops.save(
                root + ".pkl.gz",
                dict(
                    result=result,
                    candidates=candidates,
                    parent_sha=parent_sha,
                    terminal_joint=joint(game.lane, game.rng),
                ),
            )
            row = dict(
                status="PASS",
                index=index,
                completed_games=1,
                roots=roots,
                payload=root + ".pkl.gz",
                sha256=digest,
                seconds=time.time() - start,
                candidates=len(candidates),
                formal_updates=0,
                ppo_updates=0,
            )
            ops.put(root + ".json", row)
            print(
                json.dumps(
                    dict(index=index, status="PASS", roots=len(roots), seconds=row["seconds"])
                ),
                flush=True,
            )
        except BaseException as error:
            digest = ops.save(
                root + "_failure.pkl.gz",
                dict(error=repr(error), game=game.snapshot(), best=best, pending=pending),
            )
            ops.put(
                root + ".json",
                dict(
                    status="FAIL",
                    index=index,
                    completed_games=0,
                    error=repr(error),
                    failure_sha256=digest,
                    seconds=time.time() - start,
                    formal_updates=0,
                    ppo_updates=0,
                ),
            )
            raise


class ContinuationLane(Lane):
    """After the one root intervention, only the original student acts."""

    notify = storage.Lane.notify


def paired(root_index: int, repeat: int) -> None:
    if root_index not in range(96) or repeat not in range(4):
        raise ValueError("unregistered G1 paired continuation")
    register(ops.CONTROL / "guidance_paired")
    admit()
    torch.set_num_threads(1)
    lease, resource = Deadline(ops.cutoff("07:30") - 120, 300), Resources("cpu")
    selected = ops.get("guidance/selection.json")
    if selected["status"] != "PASS" or len(selected["roots"]) != 96:
        raise ValueError("G1 root selection is incomplete")
    row = selected["roots"][root_index]
    value = ops.load(row["payload"], row["sha256"])
    if value["metadata"] != {k: row[k] for k in value["metadata"]}:
        raise ValueError("selected root metadata mismatch")
    specification = value["joint"]["lane"]["spec"]
    Game.validate_scene(specification)
    transaction = value["joint"]["query"]["pending"]
    if (
        specification["stream"].split("/")[1] != "G"
        or specification["parent"] != row["parent"]
        or specification["seat"] != row["seat"]
        or transaction["uid"] != row["uid"]
        or transaction["suggestion"]["action"] != value["E"]
        or value["P"] == value["E"]
    ):
        raise ValueError("guidance root domain/teacher/actual-action binding mismatch")
    model, parent_sha = parent_model(row["parent"])
    if value["parent_sha"] != parent_sha:
        raise ValueError("selected guidance parent mismatch")
    name = f"guidance/paired/{root_index:02}_{repeat}.json"
    if (ops.PRIMARY / name).exists():
        raise ValueError("paired G1 continuation receipt already exists")
    results = {}
    streams = seed("G", "continuation", row["uid"], repeat)
    normalized = copy.deepcopy(value["joint"]["lane"])
    # Pickle memo/alias layout is not a game-state identity. Compare after one
    # decode/re-encode on both sides, together with all typed bot/RNG fields.
    normalized["env"] = pickle.dumps(pickle.loads(normalized["env"]), protocol=5)
    before = fingerprint(normalized)
    start = time.time()
    with controller_lock(ops.CONTROL / "guidance_paired"):
        for branch in ("P", "E"):
            lane = ContinuationLane.restore(
                ops.EXPERT_BACKUP, copy.deepcopy(value["joint"]["lane"])
            )
            if fingerprint(lane.snapshot()) != before:
                raise ValueError("paired root restore changed complete environment/opponents")
            actual = value[branch]
            for action in micro_plan(lane.env, action_from_dict(actual)):
                lease.check()
                lane.step(action)
            if action_to_dict(lane.env._last_action) != actual:
                raise ValueError("paired root complete action differs")
            if branch == "P" and state_hash(lane.env.state) != value["original_post_hash"]:
                raise ValueError("saved student intervention does not reproduce actual root")
            rng = torch.Generator(device="cpu").manual_seed(streams)
            lane.advance()
            while not lane.env.done:
                lease.check()
                resource.check()
                actor_semantic(lane, model, rng, "H_role", lease.check)
                lane.advance()
            result = lane.result()
            scores = result["scores"]
            # final_scores is an integer-keyed seat mapping in the core API.
            own = scores[lane.seat]
            result["margin"] = own - sum(scores[s] for s in range(4) if s != lane.seat) / 3
            result["student_rng"] = rng.get_state()
            result["terminal_lane"] = lane.snapshot()
            results[branch] = result
        digest = ops.save(name.removesuffix(".json") + ".pkl.gz", results)
        ops.put(
            name,
            dict(
                status="PASS",
                root=root_index,
                repeat=repeat,
                parent=row["parent"],
                kind=row["kind"],
                uid=row["uid"],
                P={k: results["P"][k] for k in ("margin", "rank", "win")},
                E={k: results["E"][k] for k in ("margin", "rank", "win")},
                completed_continuations=2,
                root_sha256=row["sha256"],
                payload_sha256=digest,
                student_continuation_seed=streams,
                seconds=time.time() - start,
                formal_updates=0,
                ppo_updates=0,
            ),
        )


if __name__ == "__main__":
    if sys.argv[1] == "collect":
        collect(int(sys.argv[2]))
    elif sys.argv[1] == "paired":
        paired(int(sys.argv[2]), int(sys.argv[3]))
    else:
        raise ValueError("unknown guidance worker command")
