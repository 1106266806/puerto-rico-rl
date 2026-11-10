"""Bounded teaching work units, reusing the admitted E6 and BC implementations."""

from __future__ import annotations

import math
import random
import time
from collections import Counter
from typing import Any

import numpy as np
import torch

from puerto_rico.core.replay import action_from_dict
from puerto_rico.rl.expert_pool_credit import Lane
from puerto_rico.rl.expert_pool_p2_observation import CONTRACT
from puerto_rico.rl.rewards import terminal_rank
from scripts import e6_student_game as game
from scripts import e6_student_learning as bc
from scripts import e6_student_rev02_ops as original_ops
from scripts import e6_student_rev02_parity as parity
from scripts import e6_teaching_ops as ops
from scripts.critic_binding import bind
from scripts.e6_student_data import actor_semantic, parent_model, select_labels
from scripts.e6_student_learning_state import Learner
from scripts.e6_student_qualification import equal, isolation
from scripts.p2_transactions import fingerprint


class TeachingGame(game.Game):
    @staticmethod
    def validate_scene(scene: dict[str, Any]) -> None:
        domain = scene["stream"].split("/")[1]
        p, i = scene["parent"], scene["episode"]
        if type(p) is not int or p not in range(3) or type(i) is not int:
            raise ValueError("Invalid collection identity")
        if domain == "Q":
            valid = p == 0 and i in (0, 4, 8, 12)
        else:
            valid = domain == "train" and i in range(128)
        if not valid or scene != ops.training_scene(domain, p, 0, i):
            raise ValueError("Collection does not match the registered teaching identity")

    def __init__(self, scene, model):
        super().__init__(scene, model)
        self.rng.manual_seed(ops.seed("focal", scene["stream"], scene["episode"], scene["seat"]))


def audit_label(record):
    if record["input_contract"] != CONTRACT or record["source"] != "teacher-shadow-prefix":
        raise ValueError("Unexpected E6 label contract")
    if not record["steps"] or record["accepted"] != (record["action"] == record["actual_action"]):
        raise ValueError("Unsettled teaching transaction")
    action_from_dict(record["action"])
    action_from_dict(record["actual_action"])
    for row in record["steps"]:
        e, pad, mask, act = (row[k] for k in ("entities", "padding", "mask", "action"))
        if (
            (e.shape, pad.shape, mask.shape) != ((192, 32), (192,), (3393,))
            or (e.dtype, pad.dtype, mask.dtype) != (np.float32, np.bool_, np.bool_)
            or not np.isfinite(e).all()
            or type(act) is not int
            or not 0 <= act < 3393
            or not mask[act]
            or row["forced"] != (int(mask.sum()) == 1)
        ):
            raise ValueError("Invalid observation/teacher micro-prefix")
    if record["nonforced"] != any(not row["forced"] for row in record["steps"]):
        raise ValueError("Invalid forced-action label accounting")


def game_path(p, i):
    return f"collection/P{p}/{i:03}.json"


def dataset_path(p):
    return f"datasets/P{p}.json"


def train_path(p, u):
    return f"learning/P{p}/{u:03}.json"


def checkpoint(name, value, **fields):
    payload = name.removesuffix(".json") + ".pkl.gz"
    digest = ops.save(payload, value)
    ops.put(name, dict(sha256=digest, payload=payload, **fields))
    return digest


def restored(receipt):
    return ops.load(receipt["payload"], receipt["sha256"])


def collect(p, start, check, qualification=False, cold=False):
    # The dedicated worker consumes frozen expert policies from the physical F drive.
    vars(parity)["ops"] = bind(original_ops, EXPERTS=ops.EXPERT_BACKUP)
    model, parent_sha = parent_model(p)
    schedule = ops.schedule()
    if qualification:
        scenes = [schedule["q_collection"][start]]
    else:
        scenes = schedule["collection"][128 * p + start : 128 * p + start + 4]
    for scene in scenes:
        check()
        i = scene["episode"]
        name = f"qualification/game_{start}.json" if qualification else game_path(p, i)
        intent = f"qualification/intent_{start}.json"
        if cold:
            old = ops.get(name)
            ops.reserve("q_resume", start)
            resumed = TeachingGame.restore(restored(ops.get(intent)), model, scene)
            if resumed.teacher_acts or resumed.mode != "H_role":
                raise ValueError("Qualification restored the wrong policy mode")
            recovered = resumed.run(check)
            equal(restored(old), recovered)
            ops.put(
                f"qualification/cold_{start}.json",
                dict(
                    status="PASS",
                    scene=scene,
                    data=old["sha256"],
                    manifest=ops.authority_sha("manifest"),
                ),
            )
            return
        if ops.exists(name):
            continue
        ops.reserve("q_collect" if qualification else "collect", [p, i])
        lane = TeachingGame(scene, model)
        saved = False

        def capture(site, current, intent=intent, scene=scene):
            nonlocal saved
            if saved or site != "after_query":
                return
            # Inherited nonmutating peek is also exercised on this new schedule.
            before = isolation(current)
            current.lane.query.peek(current.lane.env, check)
            equal(before, isolation(current))
            checkpoint(intent, current.snapshot(), scene=scene, site=site)
            saved = True

        before = time.perf_counter()
        result, labels = lane.run(check, capture if qualification else None)
        if qualification and not saved:
            raise ValueError("Qualification did not reach a pending teacher transaction")
        if (
            result["spec"] != scene
            or not result["replay_verified"]
            or len(labels) != lane.lane.decision_sequence
        ):
            raise ValueError("Collection did not end at the registered complete trajectory")
        for j, label in enumerate(labels):
            if (
                label["game"] != (scene["stream"], i, scene["seat"])
                or label["semantic_sequence"] != j
            ):
                raise ValueError("Label origin or sequence differs from the real trajectory")
            audit_label(label)
        if len({r["uid"] for r in labels}) != len(labels):
            raise ValueError("Teacher query IDs repeated in a trajectory")
        checkpoint(
            name,
            (result, labels),
            scene=scene,
            parent_sha=parent_sha,
            labels=len(labels),
            nonforced=sum(r["nonforced"] for r in labels),
            eligible=dict(Counter(r["kind"] for r in labels if r["nonforced"])),
            forced_micro=sum(row["forced"] for r in labels for row in r["steps"]),
            valid_micro=sum(not row["forced"] for r in labels for row in r["steps"]),
            seconds=time.perf_counter() - before,
        )


def select(p, check):
    """Select on IDs and kind only; load full selected rows in a second pass."""
    ledger: list[dict[str, Any]] = []
    receipts: list[dict[str, Any]] = []
    for i in range(128):
        check()
        row = ops.get(game_path(p, i))
        result, labels = restored(row)
        if row["scene"] != ops.training_scene("train", p, 0, i) or result["spec"] != row["scene"]:
            raise ValueError("Dataset provenance failed")
        ledger.extend(
            dict(uid=r["uid"], kind=r["kind"], nonforced=r["nonforced"], game=i) for r in labels
        )
        receipts.append(row)
    eligible = Counter(r["kind"] for r in ledger if r["nonforced"])
    if len({r["uid"] for r in ledger}) != len(ledger):
        raise ValueError("Repeated registered query identity")
    try:
        chosen = select_labels(ledger)
        have = {r["kind"] for r in chosen}
        if any(bc.layer(k) == "other" and k not in have for k in eligible):
            raise ValueError("DATA_COVERAGE_INSUFFICIENT: other subtype excluded")
    except ValueError as error:
        if not str(error).startswith("DATA_COVERAGE_INSUFFICIENT"):
            raise
        ops.put(
            dataset_path(p),
            dict(
                status="DATA_COVERAGE_INSUFFICIENT",
                parent=p,
                reason=str(error),
                eligible=dict(eligible),
                layers=dict(Counter(bc.layer(r["kind"]) for r in ledger if r["nonforced"])),
            ),
        )
        return
    want = {r["uid"] for r in chosen}
    records: dict[str, dict[str, Any]] = {}
    for row in receipts:
        check()
        _, labels = restored(row)
        records.update((r["uid"], r) for r in labels if r["uid"] in want)
    data = [records[r["uid"]] for r in chosen]
    planned = bc.rows(data)
    if not math.isclose(sum(w for _, w in planned), 1, abs_tol=1e-10):
        raise ValueError("Semantic loss does not have unit mass")
    checkpoint(
        dataset_path(p),
        data,
        status="PASS",
        parent=p,
        count=len(data),
        eligible=dict(eligible),
        selected=dict(Counter(r["kind"] for r in data)),
        layers=dict(Counter(bc.layer(r["kind"]) for r in data)),
        micro_rows=len(planned),
        trajectories=[r["sha256"] for r in receipts],
        selector="original-semantic-uid-order",
    )


class Sampler:
    """Preindex a single fixed round; keep the original three uniform draws per slot."""

    def __init__(self, data):
        self.groups: dict[str, list[dict[str, Any]]] = {category: [] for category in bc.LAYERS}
        for record in data:
            self.groups[bc.layer(record["kind"])].append(record)
        other = self.groups["other"]
        self.other = [
            [r for r in other if r["kind"] == kind] for kind in sorted({r["kind"] for r in other})
        ]
        if any(not self.groups[c] for c in bc.LAYERS):
            raise ValueError("Missing a registered layer")

    def batch(self, parent, update):
        rng = random.Random(ops.seed("sampler", parent, update))
        batch = []
        for category in bc.LAYERS:
            for _ in range(8):
                _, kind, index = rng.random(), rng.random(), rng.random()
                pool = (
                    self.other[int(kind * len(self.other))]
                    if category == "other"
                    else self.groups[category]
                )
                batch.append(pool[int(index * len(pool))])
        return batch


def learner_for(p, identity):
    model, _ = parent_model(p)
    return Learner(model, identity)


def register_optimizer(learner, p, qualification=False):
    stage = "q_train" if qualification else "train"

    def reserve_step(_optimizer, _args, _kwargs):
        ops.reserve(stage, [p, learner.updates + 1])

    learner.optimizer.register_step_pre_hook(reserve_step)


def q_learner(check):
    labels: list[dict[str, Any]] = []
    for i in range(4):
        _, records = restored(ops.get(f"qualification/game_{i}.json"))
        labels.extend(r for r in records if r["nonforced"])
    sampler = Sampler(labels)
    legacy = bind(bc, seed=ops.seed)
    for update in (0, 1, 499):
        if [r["uid"] for r in sampler.batch(0, update)] != [
            r["uid"] for r in legacy.paired_sample([labels], 0, update)[0]
        ]:
            raise ValueError("Indexed sampler changed the original semantic sampling")
    batch0, batch1 = sampler.batch(0, 0), sampler.batch(0, 1)
    identity = (ops.TASK, "Q", ops.authority_sha("manifest"), fingerprint(labels))
    check()
    learner = learner_for(0, identity)
    register_optimizer(learner, 0, True)
    initial = learner.snapshot()
    first = learner.update(batch0, check=check)
    checkpoint("qualification/learner_boundary.json", learner.snapshot())
    expected = learner.update(batch1, check=check)
    terminal = learner.snapshot()
    del learner
    cold = learner_for(0, identity)
    cold.restore(restored(ops.get("qualification/learner_boundary.json")))
    register_optimizer(cold, 0, True)
    diag_before = cold.snapshot()
    diagnostic = cold.metrics(batch1)
    equal(diag_before, cold.snapshot())
    equal(expected, cold.update(batch1, check=check))
    equal(terminal, cold.snapshot())
    del cold
    cold = learner_for(0, identity)
    cold.restore(initial)

    class Interrupted(Exception):
        pass

    def interrupt(learner):
        checkpoint("qualification/learner_partial.json", learner.snapshot())
        raise Interrupted

    try:
        cold.update(batch0, chunk=32, check=check, interrupt=interrupt)
    except Interrupted:
        del cold
    else:
        raise ValueError("No genuine partial gradient checkpoint")
    cold = learner_for(0, identity)
    cold.restore(restored(ops.get("qualification/learner_partial.json")))
    register_optimizer(cold, 0, True)
    if cold.pending is None or not 0 < cold.pending["cursor"] < len(bc.rows(batch0)):
        raise ValueError("Partial gradient cursor did not cover a strict prefix")
    actual = cold.update(batch0, chunk=32, check=check)
    if not math.isclose(first["ce"], actual["ce"], abs_tol=1e-5, rel_tol=1e-5):
        raise ValueError("Semantic loss changed under split gradient accumulation")
    equal(expected["semantic_decisions"], cold.update(batch1, check=check)["semantic_decisions"])
    equal(terminal, cold.snapshot())
    ops.put(
        "qualification/learner.json",
        dict(
            status="PASS",
            sampled=64,
            completed_updates=5,
            diagnostic=diagnostic,
            manifest=ops.authority_sha("manifest"),
        ),
    )


def train(p, start, check):
    row = ops.get(dataset_path(p))
    data = restored(row)
    if row["status"] != "PASS" or len(data) != 4096 or row["parent"] != p:
        raise ValueError("Production dataset mismatch")
    sampler = Sampler(data)
    identity = (ops.TASK, p, row["sha256"], ops.authority_sha("manifest"))
    check()
    learner = learner_for(p, identity)
    if start > 0:
        learner.restore(restored(ops.get(train_path(p, start))))
    register_optimizer(learner, p)
    if learner.updates != start or learner.pending is not None:
        raise ValueError("Production checkpoint is not a committed update boundary")
    metrics = []
    for i in range(start, start + 50):
        check()
        batch = sampler.batch(p, i)
        row_metrics = learner.update(batch, check=check)
        metrics.append(row_metrics | dict(sample_uid_sha=fingerprint([r["uid"] for r in batch])))
    checkpoint(
        train_path(p, start + 50),
        learner.snapshot(),
        status="PASS",
        identity=list(identity),
        update=start + 50,
        metrics=metrics,
    )


def evaluate_game(scene, model, mode, check):
    check()
    lane = Lane(ops.EXPERT_BACKUP, scene)
    if lane.focal is not None:
        raise ValueError("Teacher must be absent from the DEV focal seat")
    rng = torch.Generator(device="cpu").manual_seed(
        ops.seed("evaluation-focal", mode, scene["table"], scene["episode"], scene["seat"])
    )
    while not lane.env.done:
        actor_semantic(lane, model, rng, mode, check)
        lane.advance()
    result = lane.result()
    result["terminal_rank"] = terminal_rank(result["ranking_groups"], scene["seat"])
    return result


def dev_path(mode, table, i, p, taught):
    return f"dev/{mode}/{table}/P{p}_{taught}/{i:03}.json"


def evaluate(mode, table, start, p, taught, check, qualification=False):
    model, parent_sha = parent_model(p)
    model_sha = parent_sha
    if taught:
        receipt = ops.get(train_path(p, 500))
        state = restored(receipt)
        if state["updates"] != 500 or state["pending"] is not None:
            raise ValueError("DEV requires the unique 500-update endpoint")
        model.load_state_dict(state["model"], strict=True)
        model_sha = receipt["sha256"]
        del state
    end = start + (1 if qualification else ops.EVAL_BLOCK)
    registered = {(r["stream"], r["episode"]): r for r in ops.schedule()["scenarios"]}
    for i in range(start, end):
        name = "qualification/dev.json" if qualification else dev_path(mode, table, i, p, taught)
        if ops.exists(name):
            continue
        begin = time.perf_counter()
        results = []
        for seat in range(4):
            scene = ops.dev_scene(mode, table, i, seat, qualification)
            if not qualification and scene != registered[(scene["stream"], scene["episode"])]:
                raise ValueError("DEV scope differs from the frozen scene")
            ops.reserve("q_dev" if qualification else "dev", [mode, table, i, p, taught, seat])
            results.append(evaluate_game(scene, model, mode, check))
        checkpoint(
            name,
            results,
            status="PASS",
            games=4,
            model_sha=model_sha,
            start=i,
            seconds=time.perf_counter() - begin,
            mode=mode,
            table=table,
            parent=p,
            taught=taught,
        )
