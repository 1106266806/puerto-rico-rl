"""Independent, explicit-checkpoint diagnostic on sealed P2 assets. No training in eval."""
# ruff: noqa: E402 -- repository bootstrap precedes project imports.

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
import time
import uuid

BOOT_TIME = time.perf_counter()
_startup_charged = False
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
CONTROL = ROOT / "runs/engineering_validation/expert_pool_p2_diag_01"
from experiment_ops.core import (
    checked,
    copy_verified,
    encoded,
    io,
    publish,
    publish_bytes,
    read,
    sha,
)

ID = "EXPERT_POOL_P2_DIAG_01"
CONDITIONS = tuple(
    f"{arm}_{point}_{mode}"
    for arm in "AB"
    for point in ("init", "final")
    for mode in ("argmax", "sample")
) + ("Random", "E6")


def seed(*labels):
    return int.from_bytes(hashlib.sha256(encoded([9300000, ID, *labels])).digest()[:4], "big")


def put(m, relative, value):
    """Publish one canonical byte string twice, then an immutable SHA receipt."""
    if time.time() >= m["window"]["writer_end"]:
        raise TimeoutError("writer cutoff reached")
    data = encoded(value)
    for root in (m["primary"], m["backup"]):
        publish_bytes(Path(root) / relative, data)
    fingerprint = sha(Path(m["primary"]) / relative)
    checked(Path(m["backup"]) / relative, fingerprint)
    if os.path.samestat(
        io(Path(m["primary"]) / relative).stat(), io(Path(m["backup"]) / relative).stat()
    ):
        raise ValueError("backup aliases primary")
    return fingerprint


REVISION = CONTROL / "storage_v2/revision_final.json"


def manifest():
    original = read(CONTROL / "manifest.json")
    r = read(REVISION)
    if r["implementation_sha256"] != sha(ROOT / "src/puerto_rico/rl/expert_pool_storage_v2.py"):
        raise ValueError("actual overlay differs from registered implementation")
    if r["parent_manifest_sha256"] != sha(CONTROL / "manifest.json"):
        raise ValueError("revision parent identity conflict")
    original.update(
        primary=r["primary"],
        backup=r["backup"],
        source_primary=original["primary"],
        source_backup=original["backup"],
        behavior=r["behavior"],
        implementation_sha256=r["implementation_sha256"],
    )
    return original


def load_checkpoint(m, key, backup=False):
    import torch

    item = m["checkpoints"][key]
    path = Path(m["source_backup" if backup else "source_primary"]) / item["copy"]
    checked(path, item["sha256"])
    with gzip.open(io(path), "rb") as stream:
        payload = torch.load(stream, map_location="cpu", weights_only=False)
    if (
        payload["manifest_sha256"] != m["parent_manifest_sha256"]
        or payload["revision_sha256"] != item["revision_sha256"]
    ):
        raise ValueError("source checkpoint identity conflict")
    state = payload["state"]
    if (
        state["input_contract"] != "expert-pool-p2-observation-v1"
        or state["contract"] != "expert-pool-p2-training-v3"
    ):
        raise ValueError("source state contract conflict")
    if state["updates"] != item["updates"] or state["kind"] != key[0]:
        raise ValueError("checkpoint step mismatch")
    return state


def prepare():
    import psutil

    parent_path = ROOT / "runs/engineering_validation/expert_pool_p2_01/manifest.json"
    parent = read(parent_path)
    parent_sha = sha(parent_path)
    if parent_sha != "385a92786c2b6ddc46fd61bdce5b1a2f3f3ca8473d92df3642db84e611e684c5":
        raise ValueError("parent manifest changed")
    # Read the actual current fork, not an older similarly named root session.
    sessions = list(Path("C:/Users/Lenovo/.codex/sessions/2026/10/30").glob("*01a18c8a*"))
    contexts = []
    for path in sessions:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if '"type":"turn_context"' in line:
                    row = json.loads(line)
                    contexts.append((row["timestamp"], path, row))
    _, context_path, context = max(contexts, key=lambda row: row[0])
    p = context["payload"]
    if (p.get("model"), p.get("effort")) != ("gpt-6.1-sol", "xhigh"):
        raise ValueError("actual turn_context is not Sol/xhigh")
    m = dict(
        protocol=ID,
        thread_id=parent["thread_id"],
        window=parent["window"],
        primary="D:/PuertoRicoArtifacts/" + ID,
        backup="C:/Users/Lenovo/PuertoRicoArtifactBackup/" + ID,
        experts=parent["experts"],
        expert_backup=parent["expert_backup"],
        parent_manifest_sha256=parent_sha,
        model="gpt-6.1-sol",
        effort="xhigh",
        created_at=time.time(),
        checkpoints={},
        conditions=list(CONDITIONS),
        requests=str(CONTROL / "agent_requests"),
        authorization="prompts/prompt141_EXPERT_POOL_P2_DIAGNOSTIC_EXECUTION.md",
    )
    if time.time() >= m["window"]["network_end"]:
        raise TimeoutError("preparation window closed")
    for arm in "AB":
        for name, update in [("init", 0), ("final", 64)]:
            rel = f"runs/{arm}_pilot_0/receipts/{update:04}.json"
            r = read(Path(parent["primary"]) / rel)
            checked(Path(parent["backup"]) / rel, sha(Path(parent["primary"]) / rel))
            for source_root in (parent["primary"], parent["backup"]):
                checked(Path(source_root) / r["checkpoint"], r["checkpoint_sha256"])
            target_rel = f"sources/{arm}_{name}.pt.gz"
            for target_root in (m["primary"], m["backup"]):
                copy_verified(
                    Path(parent["primary"]) / r["checkpoint"], Path(target_root) / target_rel
                )
            m["checkpoints"][f"{arm}_{name}"] = dict(
                copy=target_rel,
                sha256=r["checkpoint_sha256"],
                receipt_sha256=sha(Path(parent["primary"]) / rel),
                updates=update,
                source=r["checkpoint"],
                revision_sha256=r["revision_sha256"],
            )
    publish(CONTROL / "manifest.json", m)
    put(m, "control/manifest.json", m)
    put(
        m,
        "control/identity.json",
        dict(
            source=str(context_path),
            turn_id=p["turn_id"],
            timestamp=context["timestamp"],
            model=p["model"],
            effort=p["effort"],
            service_tier=p.get("service_tier", "default"),
            origin="manual_implementation",
        ),
    )
    history = (
        ROOT / "runs/engineering_validation/expert_pool_p2_01/revision05/inherited_history13.json"
    )
    put(
        m,
        "control/inherited_history00.json",
        dict(
            parent_sha256=sha(history),
            inherited=read(history),
            new_attempts=[],
            status="INHERITED_NO_RESET",
        ),
    )
    print(
        json.dumps(
            dict(
                manifest_sha256=sha(CONTROL / "manifest.json"),
                free=psutil.virtual_memory().available,
            )
        )
    )


def schedule():
    from puerto_rico.rl.expert_pool_p2 import opponents

    return [
        dict(
            episode=index,
            table=f"T{table}",
            seat=seat,
            opponents=list(opponents(f"T{table}", index, "dev")),
            seed=seed("diagnostic-game", table, index),
            stream=f"{ID}/diagnostic",
        )
        for table in range(1, 7)
        for index in range(4)
        for seat in range(4)
    ]


def validate_game(game, spec):
    # Canonical bytes normalize JSON sequence representation, never values/types of scalars.
    if encoded(game["spec"]) != encoded(spec):
        raise ValueError("schedule mismatch")
    if game["replay_verified"] is not True or not game["actions"] or len(game["state_hash"]) != 64:
        raise ValueError("missing replay")
    if len(game.get("scores", {})) != 4:
        raise ValueError("missing complete scores")
    groups = game["ranking_groups"]
    if sorted(x for group in groups for x in group) != list(range(4)):
        raise ValueError("invalid ranks")
    idx = next(i for i, group in enumerate(groups) if spec["seat"] in group)
    if game["rank"] != 1 + sum(len(g) for g in groups[:idx]):
        raise ValueError("rank mismatch")
    if game["win"] != (1 / len(groups[0]) if idx == 0 else 0):
        raise ValueError("win mismatch")


def choose(logits, mask, mode, generator):
    import torch

    masked = logits.masked_fill(~mask, -torch.inf)
    if mode == "argmax":
        return int(masked.argmax())
    if mode != "sample":
        raise ValueError("unknown action mode")
    return int(torch.multinomial(torch.softmax(masked, -1), 1, generator=generator))


def model_for(m, condition, backup=False):
    from puerto_rico.rl.expert_pool_p2 import ActorCritic

    key = "_".join(condition.split("_")[:2])
    state = load_checkpoint(m, key, backup)
    model = ActorCritic(condition[0]).to("cuda").eval()
    model.load_state_dict(state["model"], strict=True)
    del state
    return model


def evaluate_game(m, condition, spec, model, lease, resources, resume=None, interrupt_at=None):
    import numpy as np
    import torch

    from puerto_rico.rl.expert_pool_storage_v2 import Lane

    lane = (
        Lane(Path(m["experts"]), spec, "E6" if condition == "E6" else None)
        if resume is None
        else Lane.restore(Path(m["experts"]), resume["lane"])
    )
    generator = torch.Generator(device="cuda").manual_seed(
        seed("focal", condition, spec["table"], spec["episode"], spec["seat"])
    )
    random = np.random.default_rng(
        seed("random-focal", spec["table"], spec["episode"], spec["seat"])
    )
    records = []
    if resume is not None:
        generator.set_state(resume["generator"])
        random.bit_generator.state = resume["random"]
        records = resume["records"]
    while not lane.env.done:
        lease.check()
        if len(records) % 32 == 0:
            resources.check()
        frame = lane.frame()
        legal = np.flatnonzero(frame["mask"])
        value = None
        entropy = None
        if model is not None:
            with torch.inference_mode():
                logits, v = model(
                    torch.as_tensor(frame["entities"][None], device="cuda"),
                    torch.as_tensor(frame["padding"][None], device="cuda"),
                )
                if not torch.isfinite(logits).all() or not torch.isfinite(v).all():
                    raise FloatingPointError("nonfinite frozen model")
                mask = torch.as_tensor(frame["mask"], device="cuda")
                distribution = torch.distributions.Categorical(
                    logits=logits[0].masked_fill(~mask, -torch.inf)
                )
                entropy = float(distribution.entropy())
                value = float(v[0])
                action = choose(logits[0], mask, condition.split("_")[-1], generator)
        elif condition == "Random":
            action = int(random.choice(legal))
        else:
            lane.focal.notify(lane.env.state)
            action = lane.focal.act_env(lane.env)
        before = len(lane.actions)
        reward, done = lane.transition(action)
        records.append(
            dict(
                decision=frame["decision"],
                micro=frame["micro_index"],
                action=action,
                legal=legal.tolist(),
                entropy=entropy,
                value=value,
                reward=reward,
                semantic_actions_advanced=len(lane.actions) - before,
            )
        )
        if interrupt_at is not None and len(records) == interrupt_at and not done:
            return dict(
                lane=lane.snapshot(),
                generator=generator.get_state(),
                random=random.bit_generator.state,
                records=records,
            )
    game = lane.result()
    validate_game(game, spec)
    future = 0.0
    for record in reversed(records):
        future = record["reward"] + 0.99 * future
        record["return"] = future
    running = 0.0
    next_value = 0.0
    for distance, record in enumerate(reversed(records)):
        record["terminal_distance"] = distance
        if record["value"] is not None:
            delta = record["reward"] + 0.99 * next_value - record["value"]
            running = delta + 0.99 * 0.95 * running
            record["gae"] = running
            next_value = record["value"]
    values = [r["value"] for r in records if r["value"] is not None]
    returns = [r["return"] for r in records if r["value"] is not None]
    variance = float(np.var(returns)) if returns else 0
    game["diagnostics"] = dict(
        records=records,
        learner_transitions=len(records),
        explained_variance=(1 - float(np.var(np.array(returns) - values)) / variance)
        if variance
        else None,
    )
    return game


def behavior_summary(game):
    """Post-hoc replay only; never pass full engine state to the focal policy."""
    from puerto_rico.core.engine import (
        _occupied_plantations,
        _production_capacity,
        apply_action,
        new_game,
    )
    from puerto_rico.core.enums import Good, PlantationType
    from puerto_rico.core.replay import action_from_dict

    state = new_game(seed=game["spec"]["seed"])
    seat = game["spec"]["seat"]
    counts = {}
    capacity = produced = shipping_vp = 0
    for action in game["actions"]:
        actor = state.pending_decision.actor
        if actor == seat:
            kind = action["action_type"]
            counts[kind] = counts.get(kind, 0) + 1
            if kind == "produce_goods":
                player = state.players[seat]
                capacity += _occupied_plantations(player, PlantationType.CORN)
                for good in (Good.INDIGO, Good.SUGAR, Good.TOBACCO, Good.COFFEE):
                    capacity += min(
                        _occupied_plantations(player, PlantationType(good.value)),
                        _production_capacity(player, good),
                    )
        transition = apply_action(state, action_from_dict(action))
        for event in transition.events:
            if getattr(event, "player", None) == seat:
                if type(event).__name__ == "GoodsProduced":
                    produced += sum(n for _, n in event.goods)
                if type(event).__name__ == "GoodsShipped":
                    shipping_vp += event.victory_points
    return dict(
        focal_semantic_actions=counts,
        produced_barrels=produced,
        occupied_production_potential=capacity,
        production_utilization=produced / capacity if capacity else None,
        shipping_vp=shipping_vp,
    )


def block(m, condition, table, index, qualification=False, backup=False):
    from experiment_ops.core import Deadline

    from puerto_rico.rl.expert_pool_p2_train import Resources, configure

    global _startup_charged
    configure()
    start = time.perf_counter() if _startup_charged else BOOT_TIME
    _startup_charged = True
    if table not in [f"T{i}" for i in range(1, 7)] or index not in range(4):
        raise ValueError("invalid finite schedule block")
    if time.time() + 420 >= m["window"]["compute_end"]:
        raise TimeoutError("block cannot fit")
    lease = Deadline(m["window"]["compute_end"] - 120, 300)
    model = model_for(m, condition, backup) if condition not in ("Random", "E6") else None
    resources = Resources("cuda" if model is not None else "cpu")
    specs = [s for s in schedule() if s["table"] == table and s["episode"] == index]
    games = [evaluate_game(m, condition, spec, model, lease, resources) for spec in specs]
    for game in games:
        game["diagnostics"]["behavior"] = behavior_summary(game)
    row = dict(
        condition=condition,
        table=table,
        index=index,
        games=games,
        resources=resources.check(),
        behavior=m["behavior"],
        implementation_sha256=m["implementation_sha256"],
        source=m["checkpoints"].get("_".join(condition.split("_")[:2])),
        seconds=time.perf_counter() - start,
    )
    lease.check()
    if row["seconds"] > 300:
        raise TimeoutError("block over limit")
    unit = f"{condition}/{table}/{index:02}"
    relative = (
        f"qualification03/{unit}.json"
        if qualification
        else f"attempts/eval/{unit}_{uuid.uuid4().hex}.json"
    )
    fingerprint = put(m, relative, row)
    put(
        m,
        (
            relative.replace(".json", ".receipt.json")
            if qualification
            else f"eval/{unit}.receipt.json"
        ),
        dict(
            sha256=fingerprint,
            payload=relative,
            protocol=m["protocol"],
            seconds_with_save=time.perf_counter() - start,
        ),
    )
    lease.check()
    print(json.dumps(dict(committed=relative, seconds=time.perf_counter() - start)), flush=True)
    return row


def read_block(m, condition, table, index):
    from scripts.p2_diag_storage_ops import read_block as revised_read

    return revised_read(m, condition, table, index)


def evaluate_condition(condition):
    m = manifest()
    from scripts.p2_diag_storage_ops import check_freeze

    check_freeze(admitted=True)
    for table in range(1, 7):
        for index in range(4):
            relative = f"eval/{condition}/T{table}/{index:02}.receipt.json"
            path = Path(m["primary"]) / relative
            if (
                io(path).exists()
                or io(
                    Path(m["primary"]) / f"inheritance/{condition}/T{table}/{index:02}.json"
                ).exists()
            ):
                read_block(m, condition, f"T{table}", index)
                continue
            block(m, condition, f"T{table}", index)


def main():
    global REVISION
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["block", "condition"])
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--revision-manifest", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--condition", choices=CONDITIONS, required=True)
    parser.add_argument("--table", default="T1")
    parser.add_argument("--index", type=int, default=0)
    args = parser.parse_args()
    if args.source_manifest.resolve() != (CONTROL / "manifest.json").resolve():
        raise ValueError("explicit source manifest differs")
    if args.revision_manifest.resolve() != REVISION.resolve():
        raise ValueError("unregistered revision manifest")
    REVISION = args.revision_manifest
    m = manifest()
    if args.output_root.resolve() != Path(m["primary"]).resolve():
        raise ValueError("explicit output root differs")
    if args.mode == "block":
        block(m, args.condition, args.table, args.index, qualification=True)
    else:
        evaluate_condition(args.condition)


if __name__ == "__main__":
    main()
