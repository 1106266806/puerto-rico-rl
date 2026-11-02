"""Frozen-policy counterfactuals and isolated supervised role correction."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
import torch
from experiment_ops.core import Deadline, encoded

from puerto_rico.rl.expert_pool_credit import ActorCritic, choices
from puerto_rico.rl.expert_pool_credit_train import Resources, configure
from puerto_rico.rl.rewards import terminal_rank
from scripts.credit_evaluation import EvaluationLane
from scripts.followup_work import choose
from scripts.role_diag_work import frame_fingerprint
from scripts.role_value_ops import (
    ARMS,
    MODES,
    TABLES,
    check_freeze,
    commit_payload,
    cutoff,
    load_blob,
    manifest,
    payload,
    put,
    save_blob,
    seed,
)


class RoleLane(EvaluationLane):  # type: ignore[misc]
    """Reuse the typed storage/credit snapshot and exact opponent seed semantics."""


def episode(domain: str, table: str, index: int, seat: int) -> Any:
    if domain not in ("Q", "A", "C") or table not in TABLES or not 0 <= seat < 4:
        raise ValueError("invalid episode domain")
    limit = 1 if domain == "Q" else 8
    if not 0 <= index < limit:
        raise ValueError("scene outside preregistered domain")
    pool = choices(table)
    c = int((index + 0.5) * len(pool) // limit)
    permutation = index % 6
    return dict(
        episode=index,
        table=table,
        seat=seat,
        opponents=list(itertools.permutations(pool[c]))[permutation],
        combination=c,
        permutation=permutation,
        seed=seed(domain, "game", table, index),
        stream=f"role-value/{domain}",
    )


def model() -> Any:
    from scripts import followup_work as old

    oldm = old.manifest()
    row = old.get("runs/C1M/receipts/0128.json")
    if row["checkpoint_sha256"] != manifest()["source"]["sha256"]:
        raise ValueError("source mapping changed")
    for k in ("primary", "backup"):
        if Path(oldm[k], row["checkpoint"]) != Path(manifest()["source"]["paths"][k]):
            raise ValueError("source location mismatch")
    state = old.load(row, backup=True)
    if (state["group"], state["updates"], state["kind"], state["partial"]) != (
        "C1M",
        128,
        "A",
        None,
    ) and not (
        state["group"] == "C1M"
        and state["updates"] == 128
        and state["kind"] == "A"
        and not state["partial"]
    ):
        raise ValueError("source is not complete C1M128/A")
    result = ActorCritic("A").to("cuda").eval()
    result.load_state_dict(state["model"], strict=True)
    for p in result.parameters():
        p.requires_grad_(False)
    return result


def tensors(f: Any) -> tuple[Any, Any, Any]:
    return (
        torch.as_tensor(f["entities"][None], device="cuda"),
        torch.as_tensor(f["padding"][None], device="cuda"),
        torch.as_tensor(f["mask"], device="cuda"),
    )


def output(m: Any, f: Any) -> tuple[Any, Any]:
    e, p, mask = tensors(f)
    with torch.inference_mode():
        h = m.encoder(e.masked_fill(p.unsqueeze(-1), 0))
        logits = m.policy(h)[0]
        if not torch.isfinite(logits).all() or not torch.isfinite(h).all():
            raise FloatingPointError("nonfinite frozen inference")
    return logits, h[0]


def policy_digest(m: Any) -> str:
    h = hashlib.sha256()
    for n, p in m.state_dict().items():
        h.update(n.encode())
        h.update(p.cpu().numpy().tobytes())
    return h.hexdigest()


def play(
    lane: Any, m: Any, mode: str, rng: Any, lease: Any, resource: Any, module: Any = None
) -> Any:
    records: list[Any] = []
    while not lane.env.done:
        lease.check()
        if len(records) % 32 == 0:
            resource.check()
        f = lane.frame()
        logits, h = output(m, f)
        mask = torch.as_tensor(f["mask"], device="cuda")
        if module is not None and f["decision"] == "choose_role":
            # Only the first seven stable role IDs can be modified.
            logits = logits.clone()
            with torch.inference_mode():
                logits[:7] += correction(module, h)
        action = choose(logits, mask, mode, f["decision"], rng)
        legal = np.flatnonzero(f["mask"]).tolist()
        if action not in legal:
            raise ValueError("illegal focal action")
        records.append(
            dict(
                action=action,
                legal=legal,
                decision=f["decision"],
                uid=list(f["decision_uid"]),
                micro=f["micro_index"],
                greedy=int(logits.masked_fill(~mask, -torch.inf).argmax()),
            )
        )
        lane.transition(action)
    result = lane.result()  # Includes independent engine semantic replay/state hash.
    result.update(
        records=records,
        terminal_rank=terminal_rank(result["ranking_groups"], lane.seat),
        focal_rng_sha256=hashlib.sha256(rng.get_state().cpu().numpy().tobytes()).hexdigest(),
    )
    return result


def generator(*labels: Any) -> Any:
    return torch.Generator(device="cuda").manual_seed(seed(*labels))


def source_game(
    domain: str, table: str, index: int, seat: int, m: Any, resource: Any, lease: Any
) -> tuple[Any, Any]:
    spec = episode(domain, table, index, seat)
    lane = RoleLane(Path(manifest()["experts"]), spec)
    result = play(
        lane, m, "H_role", generator(domain, "focal", table, index, seat), lease, resource
    )
    eligible = [
        j
        for j, r in enumerate(result["records"])
        if r["decision"] == "choose_role" and len(r["legal"]) > 1
    ]
    if not eligible:
        raise ValueError("no eligible role; substitution forbidden")
    parity = (int(table[1:]) + index + seat) % 2
    position = eligible[(1 + parity) * len(eligible) // 3]
    reconstructed = RoleLane(Path(manifest()["experts"]), spec)
    root = None
    for j, r in enumerate(result["records"]):
        lease.check()
        f = reconstructed.frame()
        if (
            f["decision"],
            f["micro_index"],
            list(f["decision_uid"]),
            np.flatnonzero(f["mask"]).tolist(),
        ) != (r["decision"], r["micro"], r["uid"], r["legal"]):
            raise ValueError("reconstruction domain mismatch")
        if j == position:
            snapshot = copy.deepcopy(reconstructed.snapshot())
            logits, h = output(m, f)
            public = frame_fingerprint(f)
            # Only test input isolation; altered hidden fields are restored before simulation.
            st = reconstructed.env.state
            deck, secrets = st.plantation_deck[:], [p.secret_vp for p in st.players]
            try:
                st.plantation_deck.reverse()
                for other, p in enumerate(st.players):
                    if other != seat:
                        p.secret_vp += 101
                g = reconstructed.frame()
                gl, gh = output(m, g)
                if (
                    public != frame_fingerprint(g)
                    or not torch.equal(logits, gl)
                    or not torch.equal(h, gh)
                ):
                    raise ValueError("hidden information reached policy/module")
            finally:
                st.plantation_deck[:] = deck
                for p, secret in zip(st.players, secrets, strict=True):
                    p.secret_vp = secret
            if any(a >= 7 for a in r["legal"]):
                raise ValueError("unexpected role domain")
            root = dict(
                snapshot=snapshot,
                record=position,
                eligible=len(eligible),
                parity=parity,
                domain=domain,
                table=table,
                index=index,
                seat=seat,
                input_sha256=public,
                logits=logits[:7].cpu().tolist(),
                hidden=h.cpu().tolist(),
                legal=r["legal"],
                greedy=r["greedy"],
            )
        reconstructed.transition(r["action"])
    end = reconstructed.result()
    if any(
        encoded(dict(v=end[k])) != encoded(dict(v=result[k]))
        for k in ("actions", "state_hash", "scores", "ranking_groups")
    ):
        raise ValueError("full reconstruction differs")
    if root is None:
        raise ValueError("root not captured")
    return result, root


def collect(domain: str, table: str, index: int) -> None:
    start = time.perf_counter()
    check_freeze()
    configure()
    m, resource = model(), Resources("cuda")
    lease = Deadline(cutoff("07:30") - 120, 300)
    games, roots = [], []
    for seat in range(4):
        result, root = source_game(domain, table, index, seat, m, resource, lease)
        blob = save_blob(f"roots/{domain}/{table}/{index:02}_{seat}.pkl.gz", root)
        games.append(result)
        roots.append(dict(blob=blob, **{k: v for k, v in root.items() if k != "snapshot"}))
    commit_payload(
        f"collection/{domain}/{table}/{index:02}.json",
        dict(games=games, roots=roots, resources=resource.check()),
        start,
    )
    print("COLLECT", domain, table, index, time.perf_counter() - start, flush=True)


def branches(domain: str, table: str, index: int, seat: int) -> None:
    start = time.perf_counter()
    check_freeze()
    configure()
    m, resource = model(), Resources("cuda")
    lease = Deadline(cutoff("07:30") - 120, 300)
    row = payload(f"collection/{domain}/{table}/{index:02}.json")["roots"][seat]
    root = load_blob(row["blob"])
    records = []
    before = policy_digest(m)
    for rep in range(4):
        for action in root["legal"]:
            lane = RoleLane.restore(Path(manifest()["experts"]), copy.deepcopy(root["snapshot"]))
            f = lane.frame()
            if frame_fingerprint(f) != root["input_sha256"]:
                raise ValueError("restored public root differs")
            if f["decision"] != "choose_role" or not f["mask"][action]:
                raise ValueError("invalid root intervention")
            rng = generator(domain, "continuation", table, index, seat, rep)
            logits, _ = output(m, f)
            choose(logits, torch.as_tensor(f["mask"], device="cuda"), "H_role", "choose_role", rng)
            lane.transition(action)
            result = play(lane, m, "H_role", rng, lease, resource)
            records.append(dict(repeat=rep, role=action, game=result))
    if before != policy_digest(m):
        raise ValueError("base model modified")
    # Re-run one identical branch in engineering only, from independent primary bytes.
    repeat_verified = None
    if domain == "Q":
        alternate = load_blob(row["blob"], backup=False)
        lane = RoleLane.restore(Path(manifest()["experts"]), alternate["snapshot"])
        rng = generator(domain, "continuation", table, index, seat, 0)
        f = lane.frame()
        logits, _ = output(m, f)
        choose(logits, torch.as_tensor(f["mask"], device="cuda"), "H_role", "choose_role", rng)
        lane.transition(root["legal"][0])
        repeated = play(lane, m, "H_role", rng, lease, resource)
        if encoded(repeated) != encoded(records[0]["game"]):
            raise ValueError("same-role cold continuation mismatch")
        repeat_verified = True
    commit_payload(
        f"branches/{domain}/{table}/{index:02}_{seat}.json",
        dict(
            root=row["blob"],
            records=records,
            cold_repeat_verified=repeat_verified,
            base_sha256=before,
            resources=resource.check(),
        ),
        start,
    )
    print(
        "BRANCHES",
        domain,
        table,
        index,
        seat,
        len(records),
        time.perf_counter() - start,
        flush=True,
    )


def dataset(domain: str) -> Any:
    rows = []
    count = 1 if domain == "Q" else 8
    for table in TABLES:
        if table == "T5":
            continue
        for index in range(count):
            roots = payload(f"collection/{domain}/{table}/{index:02}.json")["roots"]
            for seat, root in enumerate(roots):
                branch = payload(f"branches/{domain}/{table}/{index:02}_{seat}.json")
                q: Any = np.zeros(7, dtype=np.float32)
                mask: Any = np.zeros(7, dtype=bool)
                for role in root["legal"]:
                    values = [
                        r["game"]["terminal_rank"] for r in branch["records"] if r["role"] == role
                    ]
                    if len(values) != 4:
                        raise ValueError("incomplete label repeats")
                    q[role], mask[role] = np.mean(values), True
                rows.append(
                    dict(
                        table=table,
                        index=index,
                        seat=seat,
                        hidden=root["hidden"],
                        logits=root["logits"],
                        q=q,
                        mask=mask,
                    )
                )
    if len(rows) != (20 if domain == "Q" else 160):
        raise ValueError("training state count mismatch")
    h = np.asarray([r["hidden"] for r in rows], dtype=np.float32)
    return dict(rows=rows, mean=h.mean(0), std=np.maximum(h.std(0), 1e-6))


def correction(module: Any, hidden: Any) -> Any:
    if module["kind"] == "Bias":
        return module["b"]
    if module["kind"] != "Context":
        raise ValueError("unknown correction module")
    return module["w"] @ ((hidden - module["mean"]) / module["std"]) + module["b"]


def fitting(data: Any, kind: str, s: int, saved: Any = None, stop: int = 500) -> Any:
    """Save the exact next minibatch cursor, optimizer and per-epoch permutation."""
    if kind not in ("Bias", "Context"):
        raise ValueError("unknown training arm")
    rows = data["rows"]
    if any(r["table"] == "T5" for r in rows):
        raise ValueError("reserved table reached fitting")
    device = "cuda"
    h = torch.as_tensor(np.asarray([r["hidden"] for r in rows]), device=device)
    base = torch.as_tensor(np.asarray([r["logits"] for r in rows]), device=device)
    q = torch.as_tensor(np.asarray([r["q"] for r in rows]), device=device)
    mask = torch.as_tensor(np.asarray([r["mask"] for r in rows]), device=device)
    target = torch.softmax((q / 0.25).masked_fill(~mask, -torch.inf), -1)
    module = dict(
        kind=kind,
        b=torch.nn.Parameter(torch.zeros(7, device=device)),
        mean=torch.as_tensor(data["mean"], device=device),
        std=torch.as_tensor(data["std"], device=device),
    )
    if kind == "Context":
        module["w"] = torch.nn.Parameter(torch.zeros(7, 128, device=device))
    params = [module["b"]] + ([module["w"]] if kind == "Context" else [])
    opt = torch.optim.Adam(params, lr=0.001, weight_decay=0)
    rng = np.random.default_rng(manifest()["optimizer_seeds"][s])
    epoch, cursor, updates, order = 0, 0, 0, None
    if saved is not None:
        if (saved["kind"], saved["seed_index"], saved["n"]) != (kind, s, len(rows)):
            raise ValueError("fit resume identity mismatch")
        with torch.no_grad():
            module["b"].copy_(saved["module"]["b"])
            if kind == "Context":
                module["w"].copy_(saved["module"]["w"])
        opt.load_state_dict(saved["optimizer"])
        rng.bit_generator.state = saved["shuffle_rng"]
        epoch, cursor, updates, order = [saved[k] for k in ("epoch", "cursor", "updates", "order")]
        torch.set_rng_state(saved["torch_rng"])
        torch.cuda.set_rng_state_all(saved["cuda_rng"])
    lease = Deadline(cutoff("07:30") - 120, 600)
    losses = []
    while epoch < 100 and updates < stop:
        lease.check()
        if order is None:
            order = rng.permutation(len(rows))
        ids = torch.as_tensor(order[cursor : cursor + 32], device=device)
        shift = (h[ids] - module["mean"]) / module["std"]
        delta = module["b"].expand(len(ids), 7)
        if kind == "Context":
            delta = delta + shift @ module["w"].T
        logp = torch.log_softmax((base[ids] + delta).masked_fill(~mask[ids], -torch.inf), -1)
        loss = -(target[ids] * logp.masked_fill(~mask[ids], 0)).sum(-1).mean()
        if not torch.isfinite(loss):
            raise FloatingPointError("nonfinite role loss")
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
        opt.step()
        losses.append(float(loss.detach()))
        updates += 1
        cursor += len(ids)
        if cursor == len(rows):
            epoch, cursor, order = epoch + 1, 0, None
    from puerto_rico.rl.expert_pool_credit_train import cpu_state

    return dict(
        kind=kind,
        seed_index=s,
        n=len(rows),
        epoch=epoch,
        cursor=cursor,
        updates=updates,
        order=order,
        shuffle_rng=rng.bit_generator.state,
        torch_rng=torch.get_rng_state(),
        cuda_rng=torch.cuda.get_rng_state_all(),
        optimizer=cpu_state(opt.state_dict()),
        module=cpu_state(module),
        losses=losses,
    )


def train(kind: str, s: int, qualification: bool = False) -> None:
    start = time.perf_counter()
    check_freeze()
    configure()
    resource = Resources("cuda")
    domain = "Q" if qualification else "A"
    data = dataset(domain)
    nsteps = 100 if qualification else 500  # Q has 20 states: one update/epoch.
    result = fitting(data, kind, s, stop=nsteps)
    from scripts.qualify_expert_pool_p2 import equal

    if qualification:
        partial = fitting(data, kind, s, stop=37)
        blob = save_blob(f"qualification/fit/{kind}_partial.pkl.gz", partial)
        resumed = fitting(data, kind, s, saved=load_blob(blob), stop=nsteps)
        for key in ("module", "optimizer", "updates", "epoch", "shuffle_rng"):
            equal(result[key], resumed[key])
    blob = save_blob(f"modules/{domain}/{kind}_{s}.pkl.gz", result)
    commit_payload(
        f"training/{domain}/{kind}_{s}.json",
        dict(
            blob=blob,
            updates=result["updates"],
            epoch=result["epoch"],
            qualification=qualification,
            recovery_verified=qualification,
            resources=resource.check(),
        ),
        start,
    )
    print("TRAIN", domain, kind, s, result["updates"], flush=True)


def micro_qualification() -> None:
    """Exercise real typed expert queues inside Mayor/storage, including malformed input."""
    from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
    from scripts.expert_pool_admission import fixture
    from scripts.qualify_expert_pool_p2 import equal

    configure()
    cases = []
    for seat in range(4):
        for scenario in ("mayor", "storage"):
            lane = RoleLane.__new__(RoleLane)
            lane.assets = Path(manifest()["experts"])
            lane.spec = episode("Q", "T2", 0, seat)
            lane.spec.update(episode=seed("micro", scenario, seat), stream="role-value/Q-micro")
            lane.seat, lane.env = seat, fixture(scenario, seat)
            lane.actions, lane.micro_actions, lane.expert_actions = [], 0, 0
            lane.decision_sequence, lane.last_semantic_commit = 0, False
            lane._make_bots()
            lane.focal = FrozenExpert(
                lane.assets, "E6", seed=seed("micro-focal", scenario, seat), seat=seat
            )
            State.compact(lane.focal)
            lane.transition(lane.focal.act_env(lane.env))
            if lane.env._micro is None:
                raise ValueError("fixture did not enter partial allocation/storage")
            snap = copy.deepcopy(lane.snapshot())
            blob = save_blob(f"qualification/micro/{scenario}_{seat}.pkl.gz", snap)
            restored = RoleLane.restore(lane.assets, load_blob(blob))
            equal(lane.snapshot(), restored.snapshot())
            for _ in range(3):
                if frame_fingerprint(lane.frame()) != frame_fingerprint(restored.frame()):
                    raise ValueError("micro input mismatch")
                a, b = lane.focal.act_env(lane.env), restored.focal.act_env(restored.env)
                if a != b or lane.transition(a) != restored.transition(b):
                    raise ValueError("micro behavior mismatch")
            equal(lane.snapshot(), restored.snapshot())
            bad = copy.deepcopy(snap)
            bad["expert_state_codec"] = "invalid"
            try:
                RoleLane.restore(lane.assets, bad)
            except ValueError:
                pass
            else:
                raise ValueError("bad restoration accepted")
            cases.append(dict(seat=seat, scenario=scenario, exact=True))
    put("qualification/micro.json", dict(status="PASS", cases=cases))


def load_module(mode: str, domain: str) -> Any:
    if mode not in ARMS:
        return None
    fitdomain = "Q" if domain == "Q" else "A"
    result = load_blob(payload(f"training/{fitdomain}/{mode}.json")["blob"])
    if result["epoch"] != 100:
        raise ValueError("nonfinal module prohibited")
    return {
        k: (v.to("cuda") if isinstance(v, torch.Tensor) else v) for k, v in result["module"].items()
    }


def evaluate(mode: str, table: str, index: int, qualification: bool = False) -> None:
    start = time.perf_counter()
    check_freeze()
    configure()
    if mode not in MODES:
        raise ValueError("unknown evaluation mode")
    domain = "Q" if qualification else "C"
    m, resource = model(), Resources("cuda")
    module = load_module(mode, domain)
    digest = policy_digest(m)
    lease = Deadline(cutoff("07:30") - 120, 300)
    games = []
    for seat in range(4):
        spec = episode(domain, table, index, seat)
        lane = RoleLane(Path(manifest()["experts"]), spec)
        games.append(
            play(
                lane,
                m,
                "argmax" if module is not None else mode,
                generator(domain, "focal", table, index, seat),
                lease,
                resource,
                module,
            )
        )
    if digest != policy_digest(m):
        raise ValueError("frozen policy changed during evaluation")
    commit_payload(
        f"evaluation/{domain}/{mode}/{table}/{index:02}.json",
        dict(games=games, mode=mode, base_sha256=digest, resources=resource.check()),
        start,
    )
    print("EVAL", domain, mode, table, index, time.perf_counter() - start, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("operation", choices=("collect", "branches", "train", "evaluate", "micro"))
    p.add_argument("args", nargs="*")
    a = p.parse_args()
    if a.operation == "collect":
        collect(a.args[0], a.args[1], int(a.args[2]))
    elif a.operation == "branches":
        branches(a.args[0], a.args[1], int(a.args[2]), int(a.args[3]))
    elif a.operation == "train":
        train(a.args[0], int(a.args[1]), len(a.args) > 2)
    elif a.operation == "evaluate":
        evaluate(a.args[0], a.args[1], int(a.args[2]), len(a.args) > 3)
    else:
        micro_qualification()
