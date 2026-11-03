"""Five frozen controllers from a common typed root; inference only."""

# ruff: noqa: E402
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import pickle
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
import torch
from experiment_ops.core import Deadline, checked, encoded, io
from experiment_ops.native import register

from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.replay import state_hash
from puerto_rico.rl.expert_pool_credit import ActorCritic
from puerto_rico.rl.expert_pool_credit_train import Resources, configure
from puerto_rico.rl.rewards import terminal_rank
from scripts import role_confirm_runtime as ops
from scripts.credit_evaluation import EvaluationLane
from scripts.followup_work import choose
from scripts.p2_transactions import fingerprint
from scripts.role_diag_work import frame_fingerprint
from scripts.role_ident_replay import replay
from scripts.role_value_work import output, policy_digest


def model() -> Any:
    row = ops.manifest()["source"]
    for path in row["paths"].values():
        checked(Path(path), row["sha256"])
    with gzip.open(io(Path(row["paths"]["backup"])), "rb") as stream:
        saved = torch.load(stream, map_location="cpu", weights_only=False)["state"]  # type: ignore[arg-type]
    if (saved["group"], saved["updates"], saved["kind"]) != ("C1M", 128, "A") or saved["partial"]:
        raise ValueError("not the frozen C1M128 endpoint")
    m = ActorCritic("A").to("cuda").eval()
    m.load_state_dict(saved["model"], strict=True)
    m.requires_grad_(False)
    return m


def rng_hash(rng: Any) -> str:
    return hashlib.sha256(rng.get_state().cpu().numpy().tobytes()).hexdigest()


def action(lane: Any, m: Any, rng: Any, arm: str, first: bool, bot: Any) -> Any:
    frame = lane.frame()
    logits, _ = output(m, frame)
    mask = torch.as_tensor(frame["mask"], device="cuda")
    base = int(choose(logits, mask, "H_role", frame["decision"], rng))
    use = ops.routed(arm, frame["decision"], first)
    selected = base
    if use:
        obs = lane.env.observe(lane.seat)
        selected = bot.act(obs, lane.env.state.pending_decision, lane.env.action_mask())
    legal = np.flatnonzero(frame["mask"]).tolist()
    if selected not in legal:
        raise ValueError("illegal focal action")
    return dict(
        action=int(selected),
        base=base,
        replaced=use,
        different=selected != base,
        legal=legal,
        decision=frame["decision"],
        micro=frame["micro_index"],
        uid=list(frame["decision_uid"]),
    )


def root_state(domain: str, table: str, index: int, m: Any, lease: Any, resource: Any) -> Any:
    specification = ops.spec(domain, table, index)
    lane: Any = EvaluationLane(Path(ops.manifest()["experts"]), specification)  # type: ignore[no-untyped-call]
    rng = torch.Generator(device="cuda").manual_seed(
        ops.seed(domain, "focal", table, index, lane.seat)
    )
    prefix: list[Any] = []
    while not lane.env.done:
        lease.check()
        resource.check()
        f = lane.frame()
        if f["decision"] == "choose_role" and int(f["mask"].sum()) > 1:
            return dict(
                snapshot=copy.deepcopy(lane.snapshot()),
                rng=rng.get_state().cpu(),
                table=table,
                index=index,
                seat=lane.seat,
                legal=np.flatnonzero(f["mask"]).tolist(),
                input_sha256=frame_fingerprint(f),
                root_hash=state_hash(lane.env.state),
                prefix=prefix,
            )
        r = action(lane, m, rng, "B", False, None)
        prefix.append(r)
        lane.transition(r["action"])
    raise ValueError("missing preregistered nonforced role root; no replacement allowed")


def play(root: Any, m: Any, arm: str, lease: Any, resource: Any, check_inputs: bool = False) -> Any:
    lane: Any = EvaluationLane.restore(
        Path(ops.manifest()["experts"]), copy.deepcopy(root["snapshot"])
    )
    rng = torch.Generator(device="cuda")
    rng.set_state(root["rng"])
    bot = StrategicHeuristicBot(cross_round_enabled=True)
    f = lane.frame()
    if (
        frame_fingerprint(f) != root["input_sha256"]
        or state_hash(lane.env.state) != root["root_hash"]
    ):
        raise ValueError("cold root differs")
    if check_inputs:
        hidden_check(lane, m, bot)
    records: list[Any] = []
    checked_kinds: set[str] = set()
    while not lane.env.done:
        lease.check()
        if len(records) % 32 == 0:
            resource.check()
        if check_inputs:
            kind = lane.frame()["decision"]
            if kind not in checked_kinds:
                hidden_check(lane, m, bot)
                checked_kinds.add(kind)
        row = action(lane, m, rng, arm, len(records) == 0, bot)
        lane.transition(row["action"])
        records.append(row)
    result = lane.result()
    result.update(
        records=records,
        terminal_rank=terminal_rank(result["ranking_groups"], lane.seat),
        focal_rng_sha256=rng_hash(rng),
        replaced=sum(r["replaced"] for r in records),
        different=sum(r["different"] for r in records),
        policy_inferences=len(records),
    )
    result = json.loads(encoded(result))
    trace = replay(result, root, None, lease.check)
    return dict(game=result, trajectory=trace)


def hidden_check(lane: Any, m: Any, bot: Any) -> None:
    f = lane.frame()
    logits, h = output(m, f)
    mask = lane.env.action_mask()
    obs = lane.env.observe(lane.seat)
    original_action = bot.act(obs, lane.env.state.pending_decision, mask)
    st = lane.env.state
    deck, secrets = st.plantation_deck[:], [p.secret_vp for p in st.players]
    try:
        st.plantation_deck.reverse()
        for p in st.players:
            if p.seat != lane.seat:
                p.secret_vp += 101
        changed = lane.frame()
        gl, gh = output(m, changed)
        other_obs = lane.env.observe(lane.seat)
        if (
            frame_fingerprint(changed) != frame_fingerprint(f)
            or not torch.equal(logits, gl)
            or not torch.equal(h, gh)
            or fingerprint(obs) != fingerprint(other_obs)
            or bot.act(other_obs, st.pending_decision, mask) != original_action
        ):
            raise ValueError("hidden information reached a controller")
    finally:
        st.plantation_deck[:] = deck
        for p, n in zip(st.players, secrets, strict=True):
            p.secret_vp = n
        bot.reset()


def run_unit(domain: str, table: str, index: int) -> None:
    register(ops.CONTROL)
    ops.freeze_check()
    ops.input_check()
    configure()
    start = time.perf_counter()
    lease = Deadline(ops.cutoff("07:30") - 120, 300)
    m, resources = model(), Resources("cuda")
    before = policy_digest(m)
    root = root_state(domain, table, index, m, lease, resources)
    blob_name = f"roots/{domain}/{table}/{index:02}.pkl.gz"
    blob_sha = ops.put(blob_name, gzip.compress(pickle.dumps(root, protocol=5), mtime=0), raw=True)
    roots = []
    for base in (ops.PRIMARY, ops.BACKUP):
        checked(base / blob_name, blob_sha)
        roots.append(pickle.loads(gzip.decompress(io(base / blob_name).read_bytes())))
    outcomes = {arm: play(roots[1], m, arm, lease, resources, domain == "Q") for arm in ops.ARMS}
    qualification: Any = None
    if domain == "Q":
        repeated = play(roots[0], m, "J", lease, resources, True)
        if encoded(repeated) != encoded(outcomes["J"]):
            raise ValueError("independent replica cold repeat differs")
        # Run the original H_role implementation from exactly this root and RNG.
        from scripts.role_value_work import play as original_play

        lane = EvaluationLane.restore(
            Path(ops.manifest()["experts"]), copy.deepcopy(root["snapshot"])
        )
        rng = torch.Generator(device="cuda")
        rng.set_state(root["rng"])
        original = json.loads(encoded(original_play(lane, m, "H_role", rng, lease, resources)))
        for key in (
            "actions",
            "scores",
            "state_hash",
            "ranking_groups",
            "rank",
            "focal_rng_sha256",
        ):
            if original[key] != outcomes["B"]["game"][key]:
                raise ValueError("B differs from original H_role: " + key)
        qualification = dict(
            cold_repeat=True, baseline_equivalent=True, extra_J=1, extra_B_equivalence=1
        )
    if before != policy_digest(m):
        raise ValueError("frozen model changed")
    value = dict(
        domain=domain,
        table=table,
        index=index,
        seat=root["seat"],
        root_blob=blob_name,
        root_sha256=blob_sha,
        root_hash=root["root_hash"],
        input_sha256=root["input_sha256"],
        prefix=root["prefix"],
        outcomes=outcomes,
        qualification=qualification,
        resources=resources.check(),
        model_digest=before,
        supervised_updates=0,
        ppo_updates=0,
    )
    lease.check()
    name = ops.relative(domain, table, index)
    h = ops.put(name, gzip.compress(encoded(value), mtime=0), raw=True)
    ops.put(
        "receipts/" + name + ".json",
        dict(
            payload=name,
            sha256=h,
            seconds=time.perf_counter() - start,
            task=ops.ID,
            window=ops.WINDOW,
        ),
    )
    print("COMMITTED", domain, table, index, round(time.perf_counter() - start, 3), flush=True)


if __name__ == "__main__":
    run_unit(sys.argv[1], sys.argv[2], int(sys.argv[3]))
