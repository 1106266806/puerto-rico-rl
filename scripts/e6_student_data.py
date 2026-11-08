"""Fixed E6 scenes, actor decisions and semantic teacher-label extraction."""

from __future__ import annotations

import gzip
import itertools
import pickle

import torch
from experiment_ops.core import checked

from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.rl.expert_pool_p2 import ActorCritic
from puerto_rico.rl.expert_pool_p2_observation import CONTRACT as INPUT_CONTRACT
from puerto_rico.rl.expert_pool_p2_observation import encode
from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_learning import LAYERS, layer
from scripts.e6_student_query import seed
from scripts.e6_student_rev02_parity import Lane

TABLES = ("T_E", "T_M", "T_X", "T_S")
EXPERTS = ("E6", "E1973", "E1996", "E1910")
MODELS = ("s0M", "s1M", "s2M")


def pool(table):
    if table == "T_E":
        return sorted(itertools.combinations(EXPERTS, 3))
    if table == "T_M":
        return [MODELS]
    if table == "T_X":
        return sorted((e, m, "Strategic") for e in EXPERTS for m in MODELS)
    if table == "T_S":
        return [("Strategic",) * 3]
    raise ValueError("unregistered E6 training table")


def scene(domain, parent, round_, index, table=None):
    if (
        domain not in {"Q", "G", "train"}
        or parent not in range(3)
        or type(index) is not int
        or index < 0
    ):
        raise ValueError("unregistered collection identity")
    group, seat = divmod(index, 4)
    table = table or TABLES[group % 4]
    occurrence = group // 4
    combinations = pool(table)
    c = occurrence % len(combinations)
    permutation = (occurrence // len(combinations)) % 6
    return dict(
        episode=index,
        table=table,
        seat=seat,
        opponents=list(list(itertools.permutations(combinations[c]))[permutation]),
        seed=seed(domain, "game", parent, round_, group),
        stream=f"{ops.TASK}/{domain}/{parent}/{round_}",
        parent=parent,
        collection_round=round_,
        combination=c,
        permutation=permutation,
    )


def parent_model(parent):
    rows = ops.get("control/input_inventory.json")["parents"]
    entry = next(r for r in rows if r["name"] == f"P{parent}")
    for root in (ops.PRIMARY, ops.BACKUP):
        checked(root / f"inputs/P{parent}.pkl.gz", entry["sha256"])
    with gzip.open(ops.BACKUP / f"inputs/P{parent}.pkl.gz", "rb") as stream:
        value = pickle.load(stream)
    if value["kind"] != "A" or value["input_contract"] != INPUT_CONTRACT:
        raise ValueError("parent actor/observation mismatch")
    with torch.random.fork_rng(devices=[]):
        model = ActorCritic("A")
    model.load_state_dict(value["model"], strict=True)
    if not all(torch.isfinite(t).all() for t in model.state_dict().values()):
        raise ValueError("nonfinite parent model")
    model.eval().requires_grad_(False)
    return model, entry["sha256"]


def actor_step(env, model, rng, mode):
    if mode not in ("H_role", "sample", "argmax"):
        raise ValueError("unknown actor action mode")
    frame = encode(env, env.agent_selection)
    with torch.inference_mode():
        logits, _ = model(
            torch.from_numpy(frame.entities)[None], torch.from_numpy(frame.padding)[None]
        )
        mask = torch.from_numpy(frame.action_mask)
        probs = logits[0].masked_fill(~mask, -torch.inf).softmax(-1)
        # Match the established evaluation action clock, including draws whose
        # result is unused for argmax decisions.
        sampled = int(torch.multinomial(probs, 1, generator=rng))
        kind = env.state.pending_decision.kind.value
        return (
            sampled
            if mode == "sample" or mode == "H_role" and kind == "choose_role"
            else int(probs.argmax())
        )


def actor_semantic(lane, model, rng, mode, check=lambda: None, on_micro=None):
    result = []
    while True:
        check()
        action = actor_step(lane.env, model, rng, mode)
        lane.step(action)
        result.append(action)
        if lane.last_semantic_commit:
            return result
        if on_micro is not None:
            on_micro(lane)


def labels(env, suggestion):
    """Replay only this plan in a runner-owned shadow; never label a student prefix."""
    shadow = pickle.loads(pickle.dumps(env, protocol=5))
    steps = []
    kind = shadow.state.pending_decision.kind.value
    for i, item in enumerate(suggestion["micro"]):
        frame = encode(shadow, shadow.agent_selection)
        action = item["action"]
        if not frame.action_mask[action]:
            raise ValueError("teacher label prefix/mask mismatch")
        steps.append(
            dict(
                entities=frame.entities,
                padding=frame.padding,
                mask=frame.action_mask,
                action=action,
                forced=int(frame.action_mask.sum()) == 1,
            )
        )
        _, _, _, _, info = shadow.step(action)
        if bool(info["micro_step"]) != (i < len(suggestion["micro"]) - 1):
            raise ValueError("teacher complete semantic boundary mismatch")
    if action_to_dict(shadow._last_action) != suggestion["action"]:
        raise ValueError("teacher label final semantic mismatch")
    return dict(
        uid=suggestion["uid"],
        kind=kind,
        steps=steps,
        action=suggestion["action"],
        source="teacher-shadow-prefix",
        input_contract=INPUT_CONTRACT,
        nonforced=any(not row["forced"] for row in steps),
    )


def joint(lane, rng):
    return dict(
        lane=lane.snapshot(), query=lane.query.snapshot(), student_rng=rng.get_state().clone()
    )


def restore_joint(value):
    from scripts.e6_student_query_v2 import SemanticQuery

    lane = Lane.restore(ops.EXPERT_BACKUP, value["lane"])
    lane.query = SemanticQuery(ops.EXPERT_BACKUP, lane.seat, 0)
    lane.query.restore(value["query"])
    rng = torch.Generator(device="cpu")
    rng.set_state(value["student_rng"])
    return lane, rng


def select_labels(candidates, count=4096, minimum=32):
    eligible = [r for r in candidates if r["nonforced"]]
    if len({r["uid"] for r in eligible}) != len(eligible):
        raise ValueError("duplicate semantic label UID")
    chosen, seen = [], set()
    for category in LAYERS:
        group = sorted(
            (r for r in eligible if layer(r["kind"]) == category), key=lambda r: r["uid"]
        )
        if len(group) < minimum:
            raise ValueError("DATA_COVERAGE_INSUFFICIENT: " + category)
        for r in group[:minimum]:
            chosen.append(r)
            seen.add(r["uid"])
    remaining = sorted((r for r in eligible if r["uid"] not in seen), key=lambda r: r["uid"])
    need = count - len(chosen)
    if need < 0 or len(remaining) < need:
        raise ValueError("DATA_COVERAGE_INSUFFICIENT: total")
    return chosen + remaining[:need]


def run_game(spec, model, mode="H_role", teacher_acts=False, check=lambda: None, on_record=None):
    torch.set_num_threads(1)
    lane = Lane(spec, True)
    rng = torch.Generator(device="cpu").manual_seed(
        seed("focal", spec["stream"], spec["episode"], spec["seat"])
    )
    candidates = []
    while not lane.env.done:
        check()
        lane.notify()
        suggestion = lane.query.peek(lane.env, check)
        label = labels(lane.env, suggestion)
        label.update(
            game=(spec["stream"], spec["episode"], spec["seat"]),
            semantic_sequence=lane.decision_sequence,
            round=lane.env.state.round_index,
        )
        if on_record is not None:
            on_record("before", lane, rng, label)
        if teacher_acts:
            for item in suggestion["micro"]:
                lane.step(item["action"])
        else:
            actor_semantic(lane, model, rng, mode, check)
        if on_record is not None:
            on_record("committed", lane, rng, label)
        receipt = lane.query.resolve(lane.env, suggestion["uid"])
        label["accepted"] = receipt["accepted"]
        candidates.append(label)
        lane.advance()
    result = lane.result()
    result.update(
        student_rng=rng.get_state(),
        teacher=lane.query.snapshot(),
        candidate_count=len(candidates),
        query_contract="e6-semantic-query-transaction-v2",
    )
    if state_hash(lane.env.state) != result["state_hash"]:
        raise ValueError("collection terminal state mismatch")
    return result, candidates
