"""Remaining bounded G0 work; all artifacts stay separate from formal learning."""

# ruff: noqa: E402 -- independent qualification worker bootstrap.
from __future__ import annotations

import copy
import json
import pickle
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np
import torch
from experiment_ops.core import Deadline
from experiment_ops.native import controller_lock, register

from puerto_rico.core.replay import state_hash
from puerto_rico.rl.expert_pool_credit_train import Resources
from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_data import TABLES, actor_step, parent_model, scene
from scripts.e6_student_game import Game
from scripts.e6_student_learning_state import Learner
from scripts.p2_transactions import fingerprint


def equal(a, b, path="root"):
    if type(a) is not type(b):
        raise ValueError("recovery type mismatch: " + path)
    if isinstance(a, torch.Tensor):
        if a.dtype != b.dtype or a.shape != b.shape:
            raise ValueError("recovery tensor layout: " + path)
        if a.is_floating_point():
            torch.testing.assert_close(a.cpu(), b.cpu(), atol=1e-5, rtol=1e-5)
        elif not torch.equal(a.cpu(), b.cpu()):
            raise ValueError("recovery discrete tensor: " + path)
    elif isinstance(a, np.ndarray):
        if a.dtype != b.dtype or not np.array_equal(a, b):
            raise ValueError("recovery array mismatch: " + path)
    elif isinstance(a, dict):
        if set(a) != set(b):
            raise ValueError("recovery keys mismatch: " + path)
        for key in a:
            equal(a[key], b[key], path + "/" + str(key))
    elif isinstance(a, (tuple, list)):
        if len(a) != len(b):
            raise ValueError("recovery length mismatch: " + path)
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            equal(x, y, path + "/" + str(i))
    elif a != b:
        raise ValueError("recovery value mismatch: " + path)


def isolation(game):
    bots = {}
    for seat, bot in game.lane.bots.items():
        if hasattr(bot, "policy") and hasattr(bot.policy, "engine"):
            e = bot.policy.engine
            bots[seat] = (
                e.rng.state,
                list(e.draws),
                dict(bot.policy.calls),
                list(bot.policy.queue),
                bot.boundary,
            )
        elif hasattr(bot, "rng"):
            rng = bot.rng
            bots[seat] = rng.get_state() if hasattr(rng, "get_state") else rng.getstate()
        else:
            bots[seat] = None
    return dict(
        env=pickle.dumps(game.lane.env, protocol=5),
        bots=bots,
        student_rng=game.rng.get_state(),
        torch_rng=torch.get_rng_state(),
        python_rng=random.getstate(),
        numpy_rng=np.random.get_state(),
    )


def student(index, attempt=0):
    if index not in range(24) or attempt not in range(10):
        raise ValueError("unregistered G0 student path")
    register(ops.CONTROL / "student")
    ops.freeze_check()
    lease = Deadline(ops.cutoff("07:30") - 120, 300)
    resource = Resources("cpu")
    root = f"qualification/student/attempt{attempt:02}/{index:02}"
    if (ops.PRIMARY / (root + ".json")).exists():
        raise ValueError("student path already has preserved receipt")
    parent, index_local = divmod(index, 8)
    mode_index, seat = divmod(index_local, 4)
    mode = ("H_role", "sample")[mode_index]
    table = TABLES[(2 * parent + mode_index) % 4]
    spec = scene("Q", parent, 0, index_local, table)
    model, parent_sha = parent_model(parent)
    torch.set_num_threads(1)
    game = Game(spec, model, mode)
    before = None
    checks = 0
    saved = {}
    probe = None
    start = time.time()

    def checkpoint(site, current):
        nonlocal before, checks, probe
        lease.check()
        resource.check()
        if site == "before_query":
            before = fingerprint(isolation(current))
        elif site == "after_query":
            if before != fingerprint(isolation(current)):
                raise ValueError("query ON/OFF changed real environment or external RNG")
            checks += 1
            if (
                current.lane.query.peek(current.lane.env)["uid"]
                != current.lane.query.pending["uid"]
            ):
                raise ValueError("repeated query UID changed")
        elif site == "before_action":
            # Compare every complete student action with an isolated no-query
            # local transition from exactly the same true prefix and RNG.
            if state_hash(current.lane.env.state) == current.lane.query.pending["before_hash"]:
                env = pickle.loads(pickle.dumps(current.lane.env, protocol=5))
                rng = torch.Generator(device="cpu")
                rng.set_state(current.rng.get_state())
                for _ in range(10000):
                    action = actor_step(env, model, rng, mode)
                    _, _, _, _, info = env.step(action)
                    if not info["micro_step"]:
                        break
                else:
                    raise ValueError("OFF probe micro bound")
                probe = (state_hash(env.state), rng.get_state())
        elif site == "after_action":
            if (
                probe is None
                or state_hash(current.lane.env.state) != probe[0]
                or not torch.equal(current.rng.get_state(), probe[1])
            ):
                raise ValueError("query ON/OFF student semantic transition differs")
        if site in {
            "teacher_micro",
            "student_micro",
            "after_action",
            "after_resolve",
            "before_action",
        }:
            kind = (
                current.pending_label["kind"]
                if current.pending_label is not None
                else current.lane.env.state.pending_decision.kind.value
            )
            if (kind in {"colonist_allocation", "storage_plan"} or site == "before_action") and (
                site,
                kind,
            ) not in saved:
                name = root + f"_checkpoints/{kind}_{site}.pkl.gz"
                digest = ops.save(name, current.snapshot())
                saved[(site, kind)] = dict(
                    payload=name,
                    sha256=digest,
                    site=site,
                    kind=kind,
                    parent=parent,
                    mode=mode,
                    index=index,
                )
        return False

    with controller_lock(ops.CONTROL / "student"):
        try:
            result, candidates = game.run(lambda: (lease.check(), resource.check()), checkpoint)
            counts = Counter(r["kind"] for r in candidates if r["nonforced"])
            digest = ops.save(
                root + ".pkl.gz", dict(game=result, candidates=candidates, parent_sha=parent_sha)
            )
            row = dict(
                status="PASS",
                index=index,
                completed_games=1,
                payload=root + ".pkl.gz",
                sha256=digest,
                checkpoints=list(saved.values()),
                coverage=dict(counts),
                candidate_count=len(candidates),
                query_on_off_checks=checks,
                seconds=time.time() - start,
                resources=resource.check(),
                formal_updates=0,
                ppo_updates=0,
            )
            ops.put(root + ".json", row)
            print(json.dumps(row), flush=True)
        except BaseException as error:
            digest = ops.save(
                root + "_failure.pkl.gz", dict(error=repr(error), state=game.snapshot())
            )
            ops.put(
                root + ".json",
                dict(
                    status="FAIL",
                    index=index,
                    error=repr(error),
                    sha256=digest,
                    seconds=time.time() - start,
                    completed_games=0,
                    formal_updates=0,
                    ppo_updates=0,
                ),
            )
            raise


def resume(index):
    register(ops.CONTROL / "resume")
    ops.freeze_check()
    resource = Resources("cpu")
    lease = Deadline(ops.cutoff("07:30") - 120, 300)
    selected = ops.get("qualification/resume_plan.json")["paths"]
    if index not in range(8) or len(selected) != 8:
        raise ValueError("unregistered recovery continuation")
    row = selected[index]
    model, _ = parent_model(row["parent"])
    # ops.load verifies both independent files and actually deserializes F.
    game = Game.restore(ops.load(row["payload"], row["sha256"]), model, row["spec"])
    with controller_lock(ops.CONTROL / "resume"):
        result, candidates = game.run(lambda: (lease.check(), resource.check()))
        reference = ops.load(row["reference_payload"], row["reference_sha256"])
        if result["state_hash"] != reference["game"]["state_hash"]:
            raise ValueError("cold continuation terminal state differs")
        equal(result["student_rng"], reference["game"]["student_rng"])
        equal(result["teacher"], reference["game"]["teacher"])
        equal(candidates, reference["candidates"])
        ops.put(
            f"qualification/resume/{index:02}.json",
            dict(
                status="PASS",
                cold_source="F",
                checkpoint=row,
                completed_continuations=1,
                terminal_hash=result["state_hash"],
                formal_updates=0,
                ppo_updates=0,
            ),
        )


def dataset():
    chosen = []
    for row in ops.get("qualification/student_complete.json")["paths"]:
        value = ops.load(row["payload"], row["sha256"])
        for record in value["candidates"]:
            if record["nonforced"]:
                chosen.append(record)
        chosen = sorted(chosen, key=lambda r: r["uid"])[:128]
        del value
    if len(chosen) != 128 or len({r["uid"] for r in chosen}) != 128:
        raise ValueError("G0 requires 128 unique actual nonforced semantic decisions")
    return chosen


def private_batch(data, parent, update):
    """G0 numerical fixture: fixed uniform resampling, never formal training data."""
    from scripts.e6_student_query import seed

    rng = random.Random(seed("Q", "private-batch", parent, update))
    return [data[rng.randrange(len(data))] for _ in range(64)]


def updates(path):
    """Four variants x two updates for exactly one of six private learning paths."""
    register(ops.CONTROL / "updates")
    ops.freeze_check()
    if path not in range(6):
        raise ValueError("unregistered private update path")
    lease = Deadline(ops.cutoff("07:30") - 120, 600)
    resource = Resources("cuda")
    data = dataset()
    parent = path // 2
    model, parent_sha = parent_model(parent)
    identity = (ops.TASK, "Q", path, parent_sha, fingerprint(data))
    baseline = None
    evidence = []
    for variant in ("continuous", "partial", "boundary", "diagnostics_off"):
        learner = Learner(copy.deepcopy(model), identity)
        for update in range(2):
            lease.check()
            resource.check()
            batch = private_batch(data, parent, update)
            if variant == "partial" and update == 0:

                def interrupt(current):
                    raise InterruptedError("injected partial semantic batch")

                try:
                    learner.update(batch, check=lease.check, interrupt=interrupt)
                except InterruptedError:
                    name = f"qualification/updates/{path}/partial.pkl.gz"
                    digest = ops.save(name, learner.snapshot())
                    learner = Learner(copy.deepcopy(model), identity)
                    learner.restore(ops.load(name, digest))
            learner.update(batch, check=lease.check)
            if variant != "diagnostics_off":
                learner.metrics(data)
            if variant == "boundary" and update == 0:
                name = f"qualification/updates/{path}/boundary.pkl.gz"
                digest = ops.save(name, learner.snapshot())
                learner = Learner(copy.deepcopy(model), identity)
                learner.restore(ops.load(name, digest))
        state = learner.snapshot()
        if baseline is None:
            baseline = copy.deepcopy(state)
        else:
            equal(baseline, state)
        evidence.append(dict(variant=variant, updates=2, metrics=learner.metrics(data)))
        del learner
    ops.put(
        f"qualification/updates/{path}.json",
        dict(
            status="PASS",
            updates=8,
            evidence=evidence,
            resources=resource.check(),
            formal_updates=0,
            ppo_updates=0,
        ),
    )


def overfit():
    if (ops.PRIMARY / "qualification/overfit.json").exists():
        raise ValueError("preserved private overfit receipt forbids an automatic rerun")
    register(ops.CONTROL / "overfit")
    ops.freeze_check()
    lease = Deadline(ops.cutoff("07:30") - 120, 600)
    resource = Resources("cuda")
    data = dataset()
    model, parent_sha = parent_model(0)
    learner = Learner(model, (ops.TASK, "Q", "overfit", parent_sha, fingerprint(data)))
    checkpoints = []
    for update in range(300):
        lease.check()
        resource.check()
        batch = private_batch(data, 0, update)
        learner.update(batch, check=lease.check)
        if (update + 1) % 50 == 0:
            name = f"qualification/overfit_state/{update + 1:03}.pkl.gz"
            digest = ops.save(
                name,
                dict(
                    learner=learner.snapshot(),
                    dataset_sha256=fingerprint(data),
                    next_update=update + 1,
                    last_batch_uids=[row["uid"] for row in batch],
                    sampler_contract="Q/private-batch/parent/update; fresh local RNG per update",
                ),
            )
            checkpoints.append(dict(update=update + 1, payload=name, sha256=digest))
    metrics = learner.metrics(data)
    status = "PASS" if metrics["ce"] <= 0.10 and metrics["top1"] >= 0.95 else "FAIL"
    ops.put(
        "qualification/overfit.json",
        dict(
            status=status,
            updates=300,
            metrics=metrics,
            semantics=128,
            batch=64,
            checkpoints=checkpoints,
            formal_updates=0,
            ppo_updates=0,
        ),
    )
    if status != "PASS":
        raise ValueError("fixed-budget private overfit gate failed")


def probes():
    """No new games: replay saved query starts for privacy and schema rejection."""
    from puerto_rico.core.visibility import serialize_view
    from scripts.e6_student_query_v2 import SemanticQuery

    register(ops.CONTROL / "probes")
    ops.freeze_check()
    lease = Deadline(ops.cutoff("07:30") - 120, 300)
    resource = Resources("cpu")
    starts = []
    for game in ops.get("qualification/student_complete.json")["paths"]:
        for cp in game["checkpoints"]:
            if cp["site"] == "before_action":
                starts.append(cp)
    starts = sorted(starts, key=lambda r: (r["index"], r["kind"]))
    seen = set()
    evidence = []
    negative = Counter()
    for cp in starts:
        if cp["kind"] in seen:
            continue
        lease.check()
        resource.check()
        saved = ops.load(cp["payload"], cp["sha256"])
        state = saved["joint"]["query"]
        tx = state["pending"]
        env = pickle.loads(tx["before_env"])
        base = copy.deepcopy(state)
        base["pending"] = None
        base["generating"] = None
        query = SemanticQuery(ops.EXPERT_BACKUP, env.agent_selection, 0)
        query.restore(base)
        before = state_hash(env.state)
        first = query.peek(env, lease.check)
        variant = pickle.loads(pickle.dumps(env, protocol=5))
        variant.state.plantation_deck.reverse()
        for seat, player in enumerate(variant.state.players):
            if seat != query.seat:
                player.secret_vp += 13
        if json.loads(json.dumps(serialize_view(env.state, query.seat))) != json.loads(
            json.dumps(serialize_view(variant.state, query.seat))
        ):
            raise ValueError("hidden perturbation altered filtered input")
        query.restore(base)
        second = query.peek(variant, lease.check)
        if first != second:
            raise ValueError("hidden fields changed teacher suggestion")
        for issue in ("missing", "type", "seat", "codec", "asset", "partial"):
            bad = copy.deepcopy(base)
            if issue == "missing":
                del bad["teacher"]
            elif issue == "type":
                bad["sequence"] = False
            elif issue == "seat":
                bad["seat"] = (query.seat + 1) % 4
            elif issue == "codec":
                bad["contract"] = "old-query"
            elif issue == "asset":
                bad["teacher"]["asset_manifest_sha256"] = "wrong"
            else:
                bad["generating"] = {"missing": True}
            try:
                query.restore(bad)
            except (ValueError, KeyError):
                negative[issue] += 1
            else:
                raise ValueError("negative checkpoint was accepted: " + issue)
        try:
            ops.load(cp["payload"], "0" * 64)
        except Exception:
            negative["SHA"] += 1
        else:
            raise ValueError("wrong snapshot SHA accepted")
        query.restore(base)
        try:
            query.resolve(env, "stale-transaction")
        except ValueError:
            negative["stale"] += 1
        else:
            raise ValueError("stale transaction accepted")
        evidence.append(
            dict(
                kind=cp["kind"],
                source=cp["payload"],
                hidden_unchanged=True,
                real_state_before=before,
                diagnostic_queries=2,
            )
        )
        seen.add(cp["kind"])
    required = {
        "choose_role",
        "choose_plantation_or_quarry",
        "colonist_allocation",
        "choose_building_or_pass",
        "choose_good_or_pass",
        "choose_shipment",
        "storage_plan",
    }
    if not required <= seen:
        raise ValueError("privacy probe decision coverage incomplete")
    ops.put(
        "qualification/probes.json",
        dict(
            status="PASS",
            evidence=evidence,
            negative=dict(negative),
            new_games=0,
            diagnostic_queries=2 * len(evidence),
            formal_updates=0,
            ppo_updates=0,
        ),
    )


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "student":
        student(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 0)
    elif command == "resume":
        resume(int(sys.argv[2]))
    elif command == "updates":
        updates(int(sys.argv[2]))
    elif command == "overfit":
        overfit()
    elif command == "probes":
        probes()
    else:
        raise ValueError("unknown G0 worker command")
