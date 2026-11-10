"""Whole-game policies and durable matched-seat results for one E6 suggestion."""

from __future__ import annotations

import pickle
import uuid
from functools import cache

import torch

from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.rl import expert_pool_credit as credit
from puerto_rico.rl.expert_pool_p2_state import capture
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from puerto_rico.rl.generalist_runtime import Lane as NeuralLane
from puerto_rico.rl.generalist_runtime import Neural
from scripts import e6_one_intervention as runner
from scripts.e6_student_data import actor_semantic, labels, parent_model
from scripts.e6_student_guidance_selection import KINDS
from scripts.e6_student_guidance_worker import eligible
from scripts.e6_student_query_v2 import SemanticQuery
from scripts.p2_transactions import fingerprint

ops = runner.ops


@cache
def references():
    return {
        key: row | dict(input_contract=credit.INPUT_CONTRACT)
        for key, row in runner.evidence()["parents"].items()
    }


class GuidedLane(NeuralLane):
    def __init__(self, scene, guided):
        self.query = (
            SemanticQuery(ops.EXPERT_BACKUP, scene["seat"], scene["teacher_seed"])
            if guided
            else None
        )
        super().__init__(ops.EXPERT_BACKUP, scene)

    def _make_bots(self):
        self.bots = {}
        refs = references()
        bot: Neural | FrozenExpert
        for offset, policy in enumerate(self.spec["opponents"], 1):
            seat = (self.seat + offset) % 4
            seed = credit.seed(
                "opponent", self.spec["stream"], self.spec["table"], self.spec["episode"], seat
            )
            if policy in refs:
                if self.spec["table"] != "D8":
                    raise ValueError("Registered neural opponents belong only to D8")
                bot = Neural(refs[policy], seed, seat)
            else:
                expert = FrozenExpert(self.assets, policy, seed=seed, seat=seat)
                State.compact(expert)
                bot = expert
            self.bots[seat] = bot

    def notify(self):
        super().notify()
        if self.query is not None:
            state = game_state(self.env)
            if state.round_index > 6:
                self.query = None
            else:
                self.query.notify(state)


def game_state(env):
    state = env.state
    if state is None:
        raise ValueError("Whole-game runner has no initialized state")
    return state


def committed(env):
    action = env._last_action
    if action is None:
        raise ValueError("Whole-game runner expected a committed semantic action")
    return action_to_dict(action)


class Preview:
    """A private legal-observation shadow used to consume the original P RNG once."""

    def __init__(self, env):
        self.env = pickle.loads(pickle.dumps(env, protocol=5))
        self.last_semantic_commit = False

    def step(self, action):
        _, _, _, _, info = self.env.step(action)
        self.last_semantic_commit = not info["micro_step"]


def play_micro(lane, actions, check):
    for j, action in enumerate(actions):
        check()
        lane.step(action)
        if lane.last_semantic_commit != (j == len(actions) - 1):
            raise ValueError("Expected exactly one complete semantic action")


def run(scene, model, guided, check, observer_only=False):
    lane = GuidedLane(scene, guided)
    rng = torch.Generator(device="cpu").manual_seed(scene["focal_seed"])
    probes = []
    trigger = None
    queries = 0
    teacher_trace = []
    while not lane.env.done:
        check()
        state = game_state(lane.env)
        round_index = state.round_index
        decision = state.pending_decision
        if decision is None:
            raise ValueError("Active game has no semantic decision")
        kind = decision.kind.value
        early = 1 <= round_index <= 6
        query = lane.query if early else None
        trace = None
        if early:
            trace = dict(
                action_index=len(lane.actions),
                round=round_index,
                kind=kind,
                before_hash=state_hash(state),
                rng_before=fingerprint(rng.get_state()),
            )
        if query is not None:
            if trigger is not None or not guided:
                raise ValueError("Teacher remained attached outside the one-intervention policy")
            lane.notify()
            advice = query.peek(lane.env, check)
            queries += 1
            if trace is None or state_hash(game_state(lane.env)) != trace["before_hash"]:
                raise ValueError("Teacher peek modified the live engine state")
            if kind in KINDS:
                label = labels(lane.env, advice) | {"round": round_index}
                can_intervene = eligible(lane.env, label)
            else:
                can_intervene = False
        else:
            can_intervene = False
        if can_intervene:
            if trace is None:
                raise ValueError("Intervention is outside the registered early-game window")
            shadow = Preview(lane.env)
            proposed = actor_semantic(shadow, model, rng, "H_role", check)
            action = committed(shadow.env)
            if action != advice["action"] and not observer_only:
                play_micro(lane, [row["action"] for row in advice["micro"]], check)
                if committed(lane.env) != advice["action"]:
                    raise ValueError("Intervention changed the E6 semantic action")
                trigger = dict(
                    **trace,
                    p_action=action,
                    e_action=advice["action"],
                    rng_after=fingerprint(rng.get_state()),
                    teacher_uid=advice["uid"],
                    queries=queries,
                )
            else:
                play_micro(lane, proposed, check)
                if state_hash(game_state(lane.env)) != state_hash(game_state(shadow.env)):
                    raise ValueError("Live and shadow parent replay differ")
        else:
            actor_semantic(lane, model, rng, "H_role", check)
            action = committed(lane.env)
        if trace is not None:
            probes.append(trace | dict(p_action=action, rng_after=fingerprint(rng.get_state())))
        if query is not None:
            if trace is None:
                raise ValueError("Teacher query is outside the registered early-game window")
            teacher_trace.append(
                dict(
                    action_index=trace["action_index"],
                    eligible=can_intervene,
                    disagreed=can_intervene and action != advice["action"],
                )
            )
            resolution = query.resolve(lane.env, advice["uid"])
            if trigger is not None:
                if not resolution["accepted"]:
                    raise ValueError("E6 transaction did not accept the actual one-time action")
                lane.query = None
        lane.advance()
    opponents = {
        seat: fingerprint(bot.rng.get_state() if isinstance(bot, Neural) else capture(bot))
        for seat, bot in lane.bots.items()
    }
    return dict(
        result=lane.result(),
        probes=probes,
        trigger=trigger,
        queries=queries,
        final_rng=fingerprint(rng.get_state()),
        final_opponents=opponents,
        teacher_trace=teacher_trace,
    )


def validate_pair(base, guided, observer_only=False):
    p, e = base["result"], guided["result"]
    if (
        p["spec"] != e["spec"]
        or not p["replay_verified"]
        or not e["replay_verified"]
        or base["queries"] != 0
        or base["trigger"] is not None
    ):
        raise ValueError("Unmatched whole-game or invalid baseline")
    root = guided["trigger"]
    teacher_trace = guided["teacher_trace"]
    disagreements = [row["action_index"] for row in teacher_trace if row["disagreed"]]
    if len(teacher_trace) != guided["queries"]:
        raise ValueError("Missing teacher transaction trace")
    if not observer_only and disagreements != ([] if root is None else [root["action_index"]]):
        raise ValueError("Intervention did not occur at the first eligible disagreement")
    if root is None:
        if (
            p != e
            or base["final_rng"] != guided["final_rng"]
            or base["probes"] != guided["probes"]
            or base["final_opponents"] != guided["final_opponents"]
        ):
            raise ValueError("An untriggered game changed the parent trajectory")
        return
    if observer_only:
        raise ValueError("An observer-only qualification must never intervene")
    i = root["action_index"]
    prefix = len([row for row in guided["probes"] if row["action_index"] <= i])
    if (
        p["actions"][:i] != e["actions"][:i]
        or len(p["actions"]) <= i
        or len(e["actions"]) <= i
        or p["actions"][i] != root["p_action"]
        or e["actions"][i] != root["e_action"]
        or root["p_action"] == root["e_action"]
        or guided["queries"] != root["queries"]
        or base["probes"][:prefix] != guided["probes"][:prefix]
        or not prefix
        or guided["probes"][prefix - 1]
        != {k: v for k, v in root.items() if k not in {"e_action", "teacher_uid", "queries"}}
    ):
        raise ValueError("Paired streams or actions differ before the first intervention")


def arm(name, scene, p, model, model_sha, guided, budget, logical, check, observer_only=False):
    expected = dict(
        scene=scene,
        parent=p,
        model=model_sha,
        guided=guided,
        manifest=ops.authority_sha("manifest"),
    )
    if observer_only:
        expected["observer_only"] = True
    if ops.exists(name):
        receipt = ops.get(name)
        if receipt["identity"] != expected:
            raise ValueError("Existing game receipt is for another identity")
        return receipt, ops.load(receipt["payload"], receipt["sha256"])
    check()
    ops.reserve(budget, logical)
    result = run(scene, model, guided, check, observer_only)
    payload = name.removesuffix(".json") + f"_{uuid.uuid4().hex}.pkl.gz"
    receipt = dict(identity=expected, payload=payload, sha256=ops.save(payload, result))
    ops.put(name, receipt)
    return receipt, result


def pair_outcome(scene, p, base, guided, p_receipt, e_receipt):
    validate_pair(base, guided)
    return dict(
        status="PASS",
        scene=scene,
        parent=p,
        triggered=guided["trigger"] is not None,
        trigger=guided["trigger"],
        queries=guided["queries"],
        arms={"P": p_receipt, "E": e_receipt},
    )


def qualify(i, stage, check):
    fixture = ops.schedule()["qualification"][i]
    scene, p = fixture["scene"], fixture["parent"]
    model, model_sha = parent_model(p)
    root = f"qualification/{i}"
    base, value = arm(
        root + "_P.json", scene, p, model, model_sha, False, "qualification", [i, "P"], check
    )
    if stage == "q_base":
        return
    observer, shadow = arm(
        root + "_O.json",
        scene,
        p,
        model,
        model_sha,
        True,
        "qualification",
        [i, "O"],
        check,
        observer_only=True,
    )
    validate_pair(value, shadow, observer_only=True)
    guided, alternative = arm(
        root + "_E.json", scene, p, model, model_sha, True, "qualification", [i, "E"], check
    )
    outcome = pair_outcome(scene, p, value, alternative, base, guided)
    ops.put(root + "_paired.json", outcome | dict(observer=observer, observer_exact=True))


def paired(block, p, check):
    model, model_sha = parent_model(p)
    for scene in ops.schedule()["dev"][block]:
        s = scene["seat"]
        path = runner.pair_path(block, p, s)
        if ops.exists(path):
            continue
        root = path.removesuffix(".json")
        base, value = arm(
            root + "_P.json", scene, p, model, model_sha, False, "dev", [block, p, s, "P"], check
        )
        guided, alternative = arm(
            root + "_E.json", scene, p, model, model_sha, True, "dev", [block, p, s, "E"], check
        )
        ops.put(path, pair_outcome(scene, p, value, alternative, base, guided))
