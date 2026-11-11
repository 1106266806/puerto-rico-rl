"""First-opportunity E6 advice selection with unchanged parent continuation."""

from __future__ import annotations

import copy
import math
import pickle
import uuid
from collections import Counter
from typing import Any

import numpy as np
import torch

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.rl import generalist_runtime as runtime
from puerto_rico.rl.expert_pool_p2_state import capture
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from scripts import e6_advice_gate as gate_model
from scripts import e6_advice_selection as runner
from scripts.e6_entry_g1 import equal_lanes, intervention
from scripts.e6_one_intervention_work import Preview, committed, game_state, play_micro
from scripts.e6_student_data import actor_semantic, parent_model
from scripts.e6_student_data import labels as teacher_labels
from scripts.e6_student_guidance_selection import KINDS
from scripts.e6_student_guidance_worker import eligible
from scripts.e6_student_query_v2 import SemanticQuery
from scripts.p2_transactions import fingerprint

ops = runner.ops
MODES = ("P", "E", "G", "O")
GATE_PATH = "learning/gate.json"


class SelectionLane(runtime.Lane):  # type: ignore[misc]  # Reuse the frozen lane adapter.
    """Training-pool opponents and a separately owned public-history teacher."""

    def __init__(self, scene: dict[str, Any], teacher: bool) -> None:
        self.query = (
            SemanticQuery(ops.EXPERT_BACKUP, scene["seat"], scene["teacher_seed"])
            if teacher
            else None
        )
        super().__init__(ops.EXPERT_BACKUP, scene)

    def _make_bots(self) -> None:
        self.bots = {}
        for offset, policy in enumerate(self.spec["opponents"], 1):
            seat = (self.seat + offset) % 4
            seed = ops.seed(
                "opponent", self.spec["stream"], self.spec["table"], self.spec["episode"], seat
            )
            bot: Any
            if policy == "Strategic":
                from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot

                bot = StrategicHeuristicBot()
            elif policy in {"P0", "P1", "P2"}:
                raise ValueError("Parent opponents are outside the frozen training tables")
            else:
                bot = FrozenExpert(self.assets, policy, seed=seed, seat=seat)
                State.compact(bot)
            self.bots[seat] = bot

    def notify(self) -> None:
        super().notify()
        if self.query is not None:
            state = game_state(self.env)
            if state.round_index > 6:
                self.query = None
            else:
                self.query.notify(state)


def opponent_digest(lane: Any) -> dict[int, str]:
    result = {}
    for seat, bot in lane.bots.items():
        if isinstance(bot, FrozenExpert):
            value = capture(bot)
        elif isinstance(bot, runtime.Neural):
            value = bot.rng.get_state()
        else:
            # Strategic's observation cache and explanation are diagnostics;
            # every choice recomputes from the current public observation.
            value = dict(type=type(bot).__name__, cross_round_enabled=bot.cross_round_enabled)
        result[seat] = fingerprint(value)
    return result


def verify_root(root: dict[str, Any]) -> None:
    """Reconstruct the exact saved pre-action prefix without policy inference."""
    snapshot = root["lane"]
    env = pickle.loads(snapshot["env"])
    replay = new_game(seed=snapshot["spec"]["seed"])
    for action in snapshot["actions"]:
        apply_action(replay, action_from_dict(action))
    if state_hash(replay) != state_hash(env.state) or state_hash(replay) != root["before_hash"]:
        raise ValueError("Captured root has an invalid complete replay prefix")
    apply_action(replay, action_from_dict(root["P"]))
    if state_hash(replay) != root["original_post_hash"]:
        raise ValueError("Captured parent action does not reproduce its original post-state")
    if root["P"] == root["E"]:
        raise ValueError("Advice-selection root must contain a complete disagreement")


def run(
    scene: dict[str, Any],
    model: Any,
    parent: int,
    mode: str,
    check: Any,
    capture_root: bool = False,
    gate: Any = None,
) -> dict[str, Any]:
    """Consider the first eligible disagreement exactly once, then detach E6."""
    if mode not in MODES or (mode == "G" and gate is None):
        raise ValueError("Registered advice-selection mode and gate are required")
    lane = SelectionLane(scene, mode != "P")
    rng = torch.Generator(device="cpu").manual_seed(scene["focal_seed"])
    probes: list[dict[str, Any]] = []
    opportunity = trigger = root = None
    queries = 0
    teacher_trace = []
    while not lane.env.done:
        check()
        state = game_state(lane.env)
        decision = state.pending_decision
        if decision is None:
            raise ValueError("Active selection game has no semantic decision")
        early = 1 <= state.round_index <= 6
        trace = (
            dict(
                action_index=len(lane.actions),
                round=state.round_index,
                kind=decision.kind.value,
                before_hash=state_hash(state),
                rng_before=fingerprint(rng.get_state()),
            )
            if early
            else None
        )
        query = lane.query if early else None
        can_intervene = False
        advice = None
        if query is not None:
            if opportunity is not None or mode == "P":
                raise ValueError("Teacher remained attached after its only opportunity")
            lane.notify()
            advice = query.peek(lane.env, check)
            queries += 1
            if trace is None or state_hash(game_state(lane.env)) != trace["before_hash"]:
                raise ValueError("Teacher peek changed the live game")
            if decision.kind.value in KINDS:
                label = teacher_labels(lane.env, advice) | {"round": state.round_index}
                can_intervene = eligible(lane.env, label)
        if can_intervene:
            if advice is None or trace is None:
                raise ValueError("Eligible advice lacks its pending transaction or public trace")
            before_rng = rng.get_state().clone()
            shadow = Preview(lane.env)
            proposed = actor_semantic(shadow, model, rng, "H_role", check)
            action = committed(shadow.env)
            if action != advice["action"]:
                blocks = gate_model.feature_blocks(lane.env, action, advice["action"], parent)
                score = gate_model.predict(gate, blocks) if mode == "G" else None
                accepted = mode == "E" or (mode == "G" and score is not None and score >= 0.50)
                opportunity = dict(
                    **trace,
                    p_action=copy.deepcopy(action),
                    e_action=copy.deepcopy(advice["action"]),
                    rng_after=fingerprint(rng.get_state()),
                    teacher_uid=advice["uid"],
                    queries=queries,
                    accepted=accepted,
                    score=score,
                )
                if capture_root:
                    # snapshot() exposes live replay lists. Freeze all of them
                    # now, before either action or any opponent can advance.
                    root = copy.deepcopy(
                        dict(
                            lane=lane.snapshot(),
                            rng_before=before_rng,
                            rng_after=rng.get_state().clone(),
                            P=action,
                            E=advice["action"],
                            x=blocks,
                            parent=parent,
                            uid=advice["uid"],
                            before_hash=trace["before_hash"],
                            original_post_hash=state_hash(game_state(shadow.env)),
                            opportunity=opportunity,
                        )
                    )
                    verify_root(root)
                if accepted:
                    play_micro(lane, [r["action"] for r in advice["micro"]], check)
                    if committed(lane.env) != advice["action"]:
                        raise ValueError("Accepted advice changed its semantic action")
                    trigger = copy.deepcopy(opportunity)
                else:
                    play_micro(lane, proposed, check)
            else:
                play_micro(lane, proposed, check)
            if trigger is None and state_hash(game_state(lane.env)) != state_hash(
                game_state(shadow.env)
            ):
                raise ValueError("Parent live and proposal shadow diverged")
        else:
            actor_semantic(lane, model, rng, "H_role", check)
            action = committed(lane.env)
        if trace is not None:
            probes.append(trace | dict(p_action=action, rng_after=fingerprint(rng.get_state())))
        if query is not None:
            if trace is None or advice is None:
                raise ValueError("Pending teacher transaction lacks its original public trace")
            teacher_trace.append(
                dict(
                    action_index=trace["action_index"],
                    eligible=can_intervene,
                    disagreed=can_intervene and action != advice["action"],
                )
            )
            resolution = query.resolve(lane.env, advice["uid"])
            if opportunity is not None:
                if resolution["accepted"] != opportunity["accepted"]:
                    raise ValueError("Actual first-opportunity transaction acceptance differs")
                lane.query = None
        lane.advance()
    return dict(
        result=lane.result(),
        probes=probes,
        trigger=trigger,
        opportunity=opportunity,
        queries=queries,
        final_rng=fingerprint(rng.get_state()),
        final_opponents=opponent_digest(lane),
        teacher_trace=teacher_trace,
        root=root,
    )


def validate_pair(base: dict[str, Any], alternative: dict[str, Any]) -> None:
    p, e = base["result"], alternative["result"]
    if (
        p["spec"] != e["spec"]
        or not p["replay_verified"]
        or not e["replay_verified"]
        or base["queries"] != 0
        or base["trigger"] is not None
        or base["opportunity"] is not None
    ):
        raise ValueError("Unmatched selection baseline or terminal game")
    trace = alternative["teacher_trace"]
    disagreements = [row["action_index"] for row in trace if row["disagreed"]]
    opportunity, trigger = alternative["opportunity"], alternative["trigger"]
    if len(trace) != alternative["queries"] or disagreements != (
        [] if opportunity is None else [opportunity["action_index"]]
    ):
        raise ValueError("Selection did not close at its first eligible disagreement")
    if (trigger is not None) != (opportunity is not None and opportunity["accepted"]):
        raise ValueError("Selection trigger does not match the gate acceptance")
    if opportunity is not None:
        i = opportunity["action_index"]
        prefix = [row for row in alternative["probes"] if row["action_index"] <= i]
        if (
            not prefix
            or p["actions"][:i] != e["actions"][:i]
            or len(p["actions"]) <= i
            or len(e["actions"]) <= i
            or p["actions"][i] != opportunity["p_action"]
            or opportunity["p_action"] == opportunity["e_action"]
            or alternative["queries"] != opportunity["queries"]
            or base["probes"][: len(prefix)] != prefix
            or prefix[-1]
            != {
                k: v
                for k, v in opportunity.items()
                if k not in {"e_action", "teacher_uid", "queries", "accepted", "score"}
            }
        ):
            raise ValueError("Selection action, prefix, or parent RNG clock differs")
    if trigger is None:
        if any(
            base[key] != alternative[key]
            for key in ("result", "probes", "final_rng", "final_opponents")
        ):
            raise ValueError("Rejected or absent intervention must have a complete zero trajectory")
    elif e["actions"][trigger["action_index"]] != trigger["e_action"]:
        raise ValueError("Accepted action is not the registered E6 suggestion")


def validate_triple(base: dict[str, Any], always: dict[str, Any], gated: dict[str, Any]) -> None:
    validate_pair(base, always)
    validate_pair(base, gated)
    left, right = always["opportunity"], gated["opportunity"]
    if (
        (left is None) != (right is None)
        or left is not None
        and {k: v for k, v in left.items() if k not in {"accepted", "score"}}
        != {k: v for k, v in right.items() if k not in {"accepted", "score"}}
    ):
        raise ValueError("Always-advice and learned gate did not share their first opportunity")
    if left is not None and not left["accepted"]:
        raise ValueError("The always-advice arm rejected its first opportunity")
    if right is not None and (
        not isinstance(right["score"], (float, int))
        or not math.isfinite(right["score"])
        or right["accepted"] != (right["score"] >= 0.50)
    ):
        raise ValueError("Gate acceptance differs from its frozen half-point threshold")


def checkpoint(name: str, value: Any, **fields: Any) -> dict[str, Any]:
    payload = name.removesuffix(".json") + f"_{uuid.uuid4().hex}.pkl.gz"
    row = dict(payload=payload, sha256=ops.save(payload, value), **fields)
    ops.put(name, row)
    return row


def loaded(name: str) -> tuple[dict[str, Any], Any]:
    row = ops.get(name)
    return row, ops.load(row["payload"], row["sha256"])


def collection_value(index: int) -> tuple[dict[str, Any], dict[str, Any]]:
    receipt, value = loaded(f"collection/{index:03}.json")
    case = ops.schedule()["collection"][index]
    identity = receipt["identity"]
    parent_sha = runner.evidence()["parents"][f"P{case['parent']}"]["sha256"]
    if (
        identity["scene"] != case["scene"]
        or identity["parent"] != case["parent"]
        or identity["mode"] != "O"
        or identity["capture_root"] is not True
        or identity["gate"] is not None
        or identity["manifest"] != ops.authority_sha("manifest")
        or identity["model"] != parent_sha
        or value["result"]["spec"] != case["scene"]
        or not value["result"]["replay_verified"]
        or value["trigger"] is not None
    ):
        raise ValueError("Collection payload differs from its registered parent scene")
    root = value["root"]
    if (
        (root is None) != (value["opportunity"] is None)
        or root is not None
        and (
            root["parent"] != case["parent"]
            or root["lane"]["spec"] != case["scene"]
            or root["opportunity"] != value["opportunity"]
        )
    ):
        raise ValueError("Captured root differs from its natural collection opportunity")
    return receipt, value


def arm(
    name: str,
    scene: dict[str, Any],
    parent: int,
    model: Any,
    digest: str,
    mode: str,
    budget: str,
    logical: Any,
    check: Any,
    capture_root: bool = False,
    gate: Any = None,
    gate_sha: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    identity = dict(
        scene=scene,
        parent=parent,
        model=digest,
        mode=mode,
        capture_root=capture_root,
        gate=gate_sha,
        manifest=ops.authority_sha("manifest"),
    )
    if ops.exists(name):
        receipt, value = loaded(name)
        if receipt["identity"] != identity:
            raise ValueError("Existing advice-selection game belongs to another identity")
        return receipt, value
    check()
    ops.reserve(budget, logical)
    value = run(scene, model, parent, mode, check, capture_root, gate)
    return checkpoint(name, value, identity=identity), value


def collect(index: int, check: Any) -> None:
    case = ops.schedule()["collection"][index]
    model, digest = parent_model(case["parent"])
    arm(
        f"collection/{index:03}.json",
        case["scene"],
        case["parent"],
        model,
        digest,
        "O",
        "collection",
        index,
        check,
        capture_root=True,
    )


def restore_lane(snapshot: dict[str, Any]) -> Any:
    lane = runtime.Lane.restore(ops.EXPERT_BACKUP, copy.deepcopy(snapshot))
    equal_lanes(snapshot, lane.snapshot())
    return lane


def finish(
    lane: Any, model: Any, rng: Any, check: Any, capture_first: bool = False
) -> dict[str, Any]:
    lane.advance()
    first = None
    if capture_first and not lane.env.done:
        micro = actor_semantic(lane, model, rng, "H_role", check)
        first = copy.deepcopy(
            dict(micro=micro, action=committed(lane.env), lane=lane.snapshot(), rng=rng.get_state())
        )
        lane.advance()
    while not lane.env.done:
        check()
        actor_semantic(lane, model, rng, "H_role", check)
        lane.advance()
    return copy.deepcopy(
        dict(first=first, result=lane.result(), lane=lane.snapshot(), rng=rng.get_state())
    )


def continue_root(
    root: dict[str, Any], model: Any, side: str, seed: int, check: Any
) -> dict[str, Any]:
    verify_root(root)
    lane = restore_lane(root["lane"])
    intervention(lane, root[side], check)
    if side == "P" and state_hash(game_state(lane.env)) != root["original_post_hash"]:
        raise ValueError("Restored original parent post-state differs")
    rng = torch.Generator(device="cpu").manual_seed(seed)
    return finish(lane, model, rng, check, capture_first=True)


def verify_parent_proposal(root: dict[str, Any], model: Any, check: Any) -> dict[str, str]:
    lane = restore_lane(root["lane"])
    rng = torch.Generator(device="cpu")
    rng.set_state(root["rng_before"])
    actor_semantic(lane, model, rng, "H_role", check)
    if (
        committed(lane.env) != root["P"]
        or state_hash(game_state(lane.env)) != root["original_post_hash"]
        or not torch.equal(rng.get_state(), root["rng_after"])
    ):
        raise ValueError("Cold root does not reproduce the original parent proposal and RNG clock")
    return dict(
        post_hash=root["original_post_hash"],
        rng_before=fingerprint(root["rng_before"]),
        rng_after=fingerprint(root["rng_after"]),
    )


def qualification_branch(
    index: int,
    root: dict[str, Any],
    receipt: dict[str, Any],
    model: Any,
    digest: str,
    side: str,
    path: str,
    check: Any,
) -> tuple[dict[str, Any], dict[str, Any]]:
    seed = ops.seed("Q-continuation", index)
    name = f"qualification/{index}_{side}_{path}.json"
    identity = dict(source=receipt["sha256"], side=side, path=path, seed=seed, model=digest)
    if ops.exists(name):
        saved, outcome = loaded(name)
        if saved["identity"] != identity:
            raise ValueError("Cold qualification continuation identity differs")
    else:
        check()
        ops.reserve("qualification", [index, side, path])
        outcome = continue_root(root, model, side, seed, check)
        saved = checkpoint(name, outcome, identity=identity)
    return saved, outcome


def same_continuation(left: dict[str, Any], right: dict[str, Any]) -> None:
    if left["result"] != right["result"] or not torch.equal(left["rng"], right["rng"]):
        raise ValueError("Cold continuation terminal result or focal RNG differs")
    equal_lanes(left["lane"], right["lane"])
    if (left["first"] is None) != (right["first"] is None):
        raise ValueError("Cold continuation next-action presence differs")
    if left["first"] is not None:
        a, b = left["first"], right["first"]
        if (
            a["micro"] != b["micro"]
            or a["action"] != b["action"]
            or not torch.equal(a["rng"], b["rng"])
        ):
            raise ValueError("Cold continuation next complete semantic action differs")
        equal_lanes(a["lane"], b["lane"])


def margin_thirds(value: dict[str, Any], seat: int) -> int:
    scores = value["result"]["scores"]
    return int(4 * scores[seat] - sum(scores.values()))


def verified_label(
    index: int,
    repeat: int,
    source: dict[str, Any],
    root: dict[str, Any],
    record: dict[str, Any],
) -> int:
    """Derive each target again from both durable natural terminal payloads."""
    identity = dict(index=index, repeat=repeat, collection=source["sha256"])
    seed = ops.seed("continuation", index, repeat)
    if (
        record["status"] != "PASS"
        or record["seed"] != seed
        or any(record[key] != expected for key, expected in identity.items())
    ):
        raise ValueError("Training label identity or continuation stream differs")
    margins = {}
    scene, model = source["identity"]["scene"], source["identity"]["model"]
    for side in ("P", "E"):
        branch_name = f"labels/{index:03}_{repeat}_{side}.json"
        receipt, value = loaded(branch_name)
        expected = identity | dict(side=side, seed=seed, model=model)
        result, snapshot = value["result"], value["lane"]
        env = pickle.loads(snapshot["env"])
        if (
            receipt != record["arms"][side]
            or receipt["identity"] != expected
            or snapshot["spec"] != scene
            or result["spec"] != scene
            or not result["replay_verified"]
            or not env.terminated
            or env.truncated
            or env.state.seed != scene["seed"]
            or state_hash(env.state) != result["state_hash"]
            or env.final_scores != result["scores"]
            or env.ranking_groups != result["ranking_groups"]
            or root["parent"] != source["identity"]["parent"]
        ):
            raise ValueError("Counterfactual label does not bind both real terminal branches")
        margins[side] = margin_thirds(value, scene["seat"])
    delta = margins["E"] - margins["P"]
    if record["delta_thirds"] != delta:
        raise ValueError("Saved counterfactual label differs from its terminal score contrast")
    return delta


def labels(index: int, repeat: int, check: Any) -> None:
    name = f"labels/{index:03}_{repeat}.json"
    source, value = collection_value(index)
    root = value["root"]
    identity = dict(index=index, repeat=repeat, collection=source["sha256"])
    if ops.exists(name):
        saved = ops.get(name)
        if any(saved[key] != expected for key, expected in identity.items()):
            raise ValueError("Existing label belongs to another collection root or repeat")
        return
    if root is None:
        ops.put(name, dict(status="NO_OPPORTUNITY", **identity))
        return
    model, digest = parent_model(root["parent"])
    if digest != source["identity"]["model"]:
        raise ValueError("Continuation parent differs from the collection actor")
    results, receipts = {}, {}
    seed = ops.seed("continuation", index, repeat)
    for side in ("P", "E"):
        branch = name.removesuffix(".json") + "_" + side + ".json"
        branch_id = identity | dict(side=side, seed=seed, model=digest)
        if ops.exists(branch):
            receipt, outcome = loaded(branch)
            if receipt["identity"] != branch_id:
                raise ValueError("Continuation branch belongs to another root or stream")
        else:
            check()
            ops.reserve("continuation", [index, repeat, side])
            outcome = continue_root(root, model, side, seed, check)
            receipt = checkpoint(branch, outcome, identity=branch_id)
        results[side], receipts[side] = outcome, receipt
    seat = source["identity"]["scene"]["seat"]
    delta = margin_thirds(results["E"], seat) - margin_thirds(results["P"], seat)
    ops.put(name, dict(status="PASS", **identity, seed=seed, delta_thirds=delta, arms=receipts))


def fit(check: Any) -> None:
    if ops.exists(GATE_PATH):
        return
    xs, ys, sources, details = [], [], [], []
    parents: Counter[int] = Counter()
    for index in range(runner.COLLECTION):
        check()
        source, value = collection_value(index)
        root = value["root"]
        records = [ops.get(f"labels/{index:03}_{rep}.json") for rep in range(runner.REPEATS)]
        if any(r["collection"] != source["sha256"] for r in records):
            raise ValueError("Training labels changed their source root")
        if root is None:
            if any(r["status"] != "NO_OPPORTUNITY" for r in records):
                raise ValueError("An absent opportunity acquired a training outcome")
            continue
        if any(r["status"] != "PASS" for r in records):
            raise ValueError("Every fixed continuation repeat must complete before fitting")
        verify_root(root)
        env = pickle.loads(root["lane"]["env"])
        observed = gate_model.feature_blocks(env, root["P"], root["E"], root["parent"])
        if any(not np.array_equal(a, b) for a, b in zip(observed, root["x"], strict=True)):
            raise ValueError("Stored gate input differs from its original public pre-action input")
        deltas = [
            verified_label(index, repeat, source, root, record)
            for repeat, record in enumerate(records)
        ]
        xs.append(root["x"])
        ys.append(sum(deltas) / (3 * runner.REPEATS))
        parents[root["parent"]] += 1
        details.append(
            dict(
                index=index,
                parent=root["parent"],
                kind=root["opportunity"]["kind"],
                round=root["opportunity"]["round"],
                repeats=[delta / 3 for delta in deltas],
                target=ys[-1],
            )
        )
        sources.append(dict(index=index, collection=source["sha256"], labels=fingerprint(records)))
    roots_by_parent = [parents[p] for p in range(runner.PARENTS)]
    if len(xs) < runner.MIN_ROOTS or min(roots_by_parent) < runner.MIN_PARENT_ROOTS:
        ops.put(
            GATE_PATH,
            dict(
                status="TRAINING_COVERAGE_INSUFFICIENT",
                roots=len(xs),
                roots_by_parent=roots_by_parent,
                manifest=ops.authority_sha("manifest"),
            ),
        )
        return
    check()
    ops.reserve("fit", ["shared-rbf"])
    model = gate_model.fit(xs, ys)
    check()
    predictions = [gate_model.predict(model, x) for x in xs]
    for row, prediction in zip(details, predictions, strict=True):
        row["prediction"] = prediction
    errors = [p - y for p, y in zip(predictions, ys, strict=True)]
    repeat_left = [row["repeats"][0] for row in details]
    repeat_right = [row["repeats"][1] for row in details]
    repeat_errors = [a - b for a, b in zip(repeat_left, repeat_right, strict=True)]
    left_mean, right_mean = sum(repeat_left) / len(details), sum(repeat_right) / len(details)
    covariance = sum(
        (a - left_mean) * (b - right_mean) for a, b in zip(repeat_left, repeat_right, strict=True)
    )
    denominator = math.sqrt(
        sum((a - left_mean) ** 2 for a in repeat_left)
        * sum((b - right_mean) ** 2 for b in repeat_right)
    )
    diagnostics = dict(
        training_mse=sum(x * x for x in errors) / len(errors),
        training_mae=sum(abs(x) for x in errors) / len(errors),
        training_rmse=math.sqrt(sum(x * x for x in errors) / len(errors)),
        repeat_difference_mae=sum(abs(x) for x in repeat_errors) / len(details),
        repeat_difference_rmse=math.sqrt(sum(x * x for x in repeat_errors) / len(details)),
        repeat_sign_agreement=sum(
            (int(a > 0) - int(a < 0)) == (int(b > 0) - int(b < 0))
            for a, b in zip(repeat_left, repeat_right, strict=True)
        )
        / len(details),
        repeat_correlation=covariance / denominator if denominator else None,
        training_accepted=sum(p >= 0.50 for p in predictions),
    )
    qualification_predictions = []
    for index in range(len(ops.schedule()["qualification"])):
        check()
        root = loaded(f"qualification/{index}_O.json")[1]["root"]
        if root is not None:
            score = gate_model.predict(model, root["x"])
            qualification_predictions.append(
                dict(qualification=index, features=fingerprint(root["x"]), prediction=score)
            )
    dataset_sha = fingerprint(sources)
    parent_sha = {name: entry["sha256"] for name, entry in runner.evidence()["parents"].items()}
    checkpoint(
        GATE_PATH,
        dict(
            model=model,
            dataset_sha=dataset_sha,
            roots=len(xs),
            training=details,
            qualification_predictions=qualification_predictions,
            parents=parent_sha,
            feature_contract=gate_model.CONTRACT,
        ),
        status="PASS",
        manifest=ops.authority_sha("manifest"),
        dataset_sha=dataset_sha,
        parents=parent_sha,
        feature_contract=gate_model.CONTRACT,
        roots=len(xs),
        roots_by_parent=roots_by_parent,
        label_mean=sum(ys) / len(ys),
        diagnostics=diagnostics,
    )


def evaluate(block: int, parent: int, check: Any) -> None:
    model, digest = parent_model(parent)
    gate_receipt, saved = loaded(GATE_PATH)
    for scene in ops.schedule()["evaluation"][block]:
        name = runner.eval_path(block, parent, scene["seat"])
        if ops.exists(name):
            continue
        receipts, values = {}, {}
        for mode in ("P", "E", "G"):
            arm_name = name.removesuffix(".json") + f"_{mode}.json"
            receipts[mode], values[mode] = arm(
                arm_name,
                scene,
                parent,
                model,
                digest,
                mode,
                "evaluation",
                [block, parent, scene["seat"], mode],
                check,
                gate=saved["model"] if mode == "G" else None,
                gate_sha=gate_receipt["sha256"] if mode == "G" else None,
            )
        validate_triple(values["P"], values["E"], values["G"])
        ops.put(
            name,
            dict(
                status="PASS",
                scene=scene,
                parent=parent,
                gate=gate_receipt["sha256"],
                arms=receipts,
            ),
        )


def qualify_live(index: int, check: Any) -> None:
    case = ops.schedule()["qualification"][index]
    model, digest = parent_model(case["parent"])
    receipts, values = {}, {}
    for mode in ("P", "O", "E"):
        receipts[mode], values[mode] = arm(
            f"qualification/{index}_{mode}.json",
            case["scene"],
            case["parent"],
            model,
            digest,
            mode,
            "qualification",
            [index, mode],
            check,
            capture_root=mode == "O",
        )
    validate_pair(values["P"], values["O"])
    validate_pair(values["P"], values["E"])
    root = values["O"]["root"]
    synthetic = []
    continuations = []
    if root is not None:
        proposal_path = f"qualification/{index}_proposal.json"
        if not ops.exists(proposal_path):
            ops.reserve("qualification", [index, "parent-proposal"])
            proof = verify_parent_proposal(root, model, check)
            ops.put(proposal_path, dict(status="PASS", source=receipts["O"]["sha256"], **proof))
        for target, key in ((-1.0, "negative"), (1.0, "positive")):
            name = f"qualification/{index}_synthetic_{key}.json"
            identity = dict(source=receipts["O"]["sha256"], target=target)
            if ops.exists(name):
                temporary, saved = loaded(name)
                if temporary["identity"] != identity:
                    raise ValueError("Synthetic qualification gate belongs to another root")
            else:
                check()
                ops.reserve("qualification", [index, "synthetic-fit", target])
                fitted = gate_model.fit([root["x"], root["x"]], [target, target])
                score = gate_model.predict(fitted, root["x"])
                if not math.isfinite(score) or (score >= 0.50) != (target > 0):
                    raise ValueError(
                        "Synthetic constant gate did not exercise both acceptance paths"
                    )
                saved = dict(model=fitted, target=target, prediction=score)
                temporary = checkpoint(name, saved, identity=identity)
            mode_key = "G_" + key
            receipts[mode_key], guided = arm(
                f"qualification/{index}_{mode_key}.json",
                case["scene"],
                case["parent"],
                model,
                digest,
                "G",
                "qualification",
                [index, mode_key],
                check,
                gate=saved["model"],
                gate_sha=temporary["sha256"],
            )
            validate_triple(values["P"], values["E"], guided)
            reference = values["E"] if target > 0 else values["P"]
            if any(
                guided[field] != reference[field]
                for field in ("result", "probes", "final_rng", "final_opponents")
            ):
                raise ValueError("Real constant-gate game differs from its complete reference path")
            synthetic.append(temporary)
        for side in ("P", "E"):
            live, _ = qualification_branch(
                index, root, receipts["O"], model, digest, side, "live", check
            )
            continuations.append(live)
    ops.put(
        f"qualification/{index}_live.json",
        dict(
            status="PASS",
            case=case,
            arms=receipts,
            opportunity=root is not None,
            synthetic=synthetic,
            continuations=continuations,
        ),
    )


def qualify_cold(index: int, check: Any) -> None:
    receipt, value = loaded(f"qualification/{index}_O.json")
    root = value["root"]
    if root is None:
        ops.put(f"qualification/{index}_cold.json", dict(status="NO_OPPORTUNITY", paths=0))
        return
    model, digest = parent_model(root["parent"])
    if digest != receipt["identity"]["model"]:
        raise ValueError("Cold qualification parent identity differs")
    proposal_path = f"qualification/{index}_proposal_cold.json"
    if not ops.exists(proposal_path):
        ops.reserve("qualification", [index, "parent-proposal-cold"])
        proof = verify_parent_proposal(root, model, check)
        expected = dict(status="PASS", source=receipt["sha256"], **proof)
        if ops.get(f"qualification/{index}_proposal.json") != expected:
            raise ValueError("Fresh-process parent proposal differs from the earlier live proof")
        ops.put(proposal_path, expected)
    proofs: list[dict[str, Any]] = []
    for side in ("P", "E"):
        if not ops.exists(f"qualification/{index}_{side}_live.json"):
            raise ValueError(
                "Fresh-process cold qualification requires the earlier live continuation"
            )
        live_receipt, live = qualification_branch(
            index, root, receipt, model, digest, side, "live", check
        )
        # This worker is independently launched after the live worker exits;
        # load() physically reads the hashed payload from the F drive.
        cold_root = loaded(f"qualification/{index}_O.json")[1]["root"]
        cold_receipt, cold = qualification_branch(
            index, cold_root, receipt, model, digest, side, "cold", check
        )
        same_continuation(live, cold)
        proofs.extend((live_receipt, cold_receipt))
    synthetic = []
    for key in ("negative", "positive"):
        check()
        synthetic_receipt, recovered = loaded(f"qualification/{index}_synthetic_{key}.json")
        score = gate_model.predict(recovered["model"], root["x"])
        if score != recovered["prediction"]:
            raise ValueError("F-drive constant-gate prediction differs")
        synthetic.append(synthetic_receipt)
    ops.put(
        f"qualification/{index}_cold.json",
        dict(status="PASS", paths=4, continuations=proofs, synthetic=synthetic),
    )


def qualify_gate(check: Any) -> None:
    receipt, saved = loaded(GATE_PATH)
    proofs = []
    for index in range(len(ops.schedule()["qualification"])):
        check()
        root = loaded(f"qualification/{index}_O.json")[1]["root"]
        if root is None:
            continue
        reference = next(
            row for row in saved["qualification_predictions"] if row["qualification"] == index
        )
        first = gate_model.predict(saved["model"], root["x"])
        if (
            not math.isfinite(first)
            or reference["features"] != fingerprint(root["x"])
            or first != reference["prediction"]
        ):
            raise ValueError("Real frozen gate F-drive prediction differs")
        proofs.append(dict(qualification=index, prediction=first, accepted=first >= 0.50))
    if not proofs:
        raise ValueError("Gate qualification requires a real public opportunity")
    ops.put(
        "qualification/gate.json", dict(status="PASS", gate=receipt["sha256"], predictions=proofs)
    )


q_live, q_cold = qualify_live, qualify_cold
