"""Restore the same engine state and swap just the root action and continuation actor."""

from __future__ import annotations

import gzip
import pickle
import uuid
from typing import Any

import torch
from experiment_ops.core import checked, read

from puerto_rico.core.replay import action_to_dict, state_hash
from scripts import e6_coverage_g1 as legacy
from scripts import e6_teaching_transfer as transfer
from scripts.e6_coverage_replay import repair_history
from scripts.e6_entry_g1 import intervention, with_globals
from scripts.e6_student_data import actor_semantic, parent_model
from scripts.p2_transactions import fingerprint

ops = transfer.ops
ARMS = ("PP", "EP", "SP", "PS", "ES", "SS")
NEW = ("PS", "ES", "SP", "SS")
terminal = with_globals(legacy.terminal, ops=ops)


def old_json(catalog, task, name):
    return read(transfer.source_file(task, name, catalog[task][name]))


def old_payload(catalog, task, name):
    path = transfer.source_file(task, name, catalog[task][name])
    with gzip.open(path, "rb") as stream:
        return pickle.load(stream)


def load_root(catalog, row):
    payload = row["payload"]
    if catalog[transfer.G1][payload] != row["sha256"]:
        raise ValueError("Root payload lost its original identity")
    source_name = f"guidance/collection/attempt00/{row['game']:04}.json"
    if catalog[transfer.G1][source_name] != row["source_receipt_sha256"]:
        raise ValueError("Root receipt lost its original identity")
    root = old_payload(catalog, transfer.G1, payload)
    proof = old_json(catalog, transfer.G1, transfer.HISTORY)["roots"][payload]
    if proof["sha256"] != row["sha256"]:
        raise ValueError("Root replay prefix is for a different source")
    root = repair_history(root, proof)
    tx = root["joint"]["query"]["pending"]
    if (
        root["metadata"] != {k: row[k] for k in root["metadata"]}
        or root["P"] == root["E"]
        or tx["uid"] != row["uid"]
        or tx["suggestion"]["action"] != root["E"]
        or root["joint"]["lane"]["spec"] != legacy.specification(row["game"])
    ):
        raise ValueError("Frozen root or teacher action identity mismatch")
    return root


def models(catalog, parent):
    model, parent_sha = parent_model(parent)
    receipt = old_json(catalog, transfer.TEACH, ops.train_path(parent, 500))
    name = receipt["payload"]
    if catalog[transfer.TEACH][name] != receipt["sha256"]:
        raise ValueError("Teaching model lost its sealed identity")
    saved = old_payload(catalog, transfer.TEACH, name)
    if saved["updates"] != 500 or saved["pending"] is not None:
        raise ValueError("Teaching model is not the fixed committed endpoint")
    student, _ = parent_model(parent)
    student.load_state_dict(saved["model"], strict=True)
    if not all(torch.isfinite(p).all().item() for p in student.parameters()):
        raise FloatingPointError("Nonfinite teaching endpoint")
    return {"P": model, "S": student}, {"P": parent_sha, "S": receipt["sha256"]}


def checkpoint(name, value, **fields):
    payload = name.removesuffix(".json") + f"_{uuid.uuid4().hex}.pkl.gz"
    digest = ops.save(payload, value)
    return ops.put(name, dict(payload=payload, sha256=digest, **fields))


def root_rng(root):
    rng = torch.Generator(device="cpu")
    rng.set_state(root["joint"]["student_rng"])
    return rng


def roots(start, check):
    catalog = transfer.evidence()
    plan = ops.schedule()
    for i in range(start, start + 4):
        name = transfer.root_name(i)
        if ops.exists(name):
            continue
        row = plan["roots"][i]
        root = load_root(catalog, row)
        policies, digests = models(catalog, row["parent"])
        if digests["P"] != root["parent_sha"]:
            raise ValueError("Parent differs from the frozen root")
        check()
        ops.reserve("root_probe", [i, row["uid"]])
        old = legacy.restored(root["joint"]["lane"])
        old_rng = root_rng(root)
        actor_semantic(old, policies["P"], old_rng, "H_role", check)
        if (
            action_to_dict(old.env._last_action) != root["P"]
            or state_hash(old.env.state) != root["original_post_hash"]
        ):
            raise ValueError("Stored P root decision cannot be exactly reproduced")
        fresh = legacy.restored(root["joint"]["lane"])
        rng = root_rng(root)
        micro = actor_semantic(fresh, policies["S"], rng, "H_role", check)
        action, post = action_to_dict(fresh.env._last_action), state_hash(fresh.env.state)
        comparison = legacy.restored(root["joint"]["lane"])
        intervention(comparison, action, check)
        if state_hash(comparison.env.state) != post:
            raise ValueError("Frozen S action cannot be reapplied to the exact root")
        match = "P" if action == root["P"] else "E" if action == root["E"] else "third"
        checkpoint(
            name,
            dict(action=action, micro=micro, rng=rng.get_state(), lane=fresh.snapshot()),
            status="PASS",
            root=i,
            uid=row["uid"],
            root_sha=row["sha256"],
            models=digests,
            post_hash=post,
            match=match,
            before_rng_sha=fingerprint(root["joint"]["student_rng"]),
        )


def frozen_root(i, catalog, plan, check):
    name = transfer.root_name(i)
    digest = ops.get(transfer.FROZEN)["receipts"][i]
    for storage in (ops.PRIMARY, ops.BACKUP):
        checked(storage / name, digest)
    receipt = ops.get(name)
    row = plan["roots"][i]
    if (receipt["root"], receipt["uid"], receipt["root_sha"]) != (i, row["uid"], row["sha256"]):
        raise ValueError("Frozen student action differs from the original root")
    root = load_root(catalog, row)
    action = ops.load(receipt["payload"], receipt["sha256"])["action"]
    policies, digests = models(catalog, row["parent"])
    if receipt["models"] != digests or root["parent_sha"] != digests["P"]:
        raise ValueError("Root action is for different policies")
    check()
    return root, receipt, action, policies


def post_root(root, receipt, action, arm, check):
    lane = legacy.restored(root["joint"]["lane"])
    intervention(lane, action if arm[0] == "S" else root[arm[0]], check)
    expected = {"P": root["original_post_hash"], "S": receipt["post_hash"]}.get(arm[0])
    if expected is not None and state_hash(lane.env.state) != expected:
        raise ValueError("Intervention post-state differs from the exact frozen root")
    return lane


def qualify(check):
    plan, catalog = ops.schedule(), transfer.evidence()
    evidence = []
    for case in plan["qualification"]:
        i, arm, seed = case["root"], case["arm"], case["seed"]
        root, receipt, action, policies = frozen_root(i, catalog, plan, check)
        prefix = f"qualification/{i:02}_{arm}_{uuid.uuid4().hex}"
        lane = post_root(root, receipt, action, arm, check)
        rng = torch.Generator(device="cpu").manual_seed(seed)
        snap = dict(lane=lane.snapshot(), rng=rng.get_state(), case=case)
        name = prefix + "_start.pkl.gz"
        digest = ops.save(name, snap)
        check()
        ops.reserve("qualification", [i, arm, "live"])
        live = legacy.finish(lane, policies[arm[1]], rng, check, capture=True)
        snap = ops.load(name, digest)
        if snap["case"] != case:
            raise ValueError("Cold qualification case identity differs")
        fresh = legacy.restored(snap["lane"])
        rng = torch.Generator(device="cpu")
        rng.set_state(snap["rng"])
        check()
        ops.reserve("qualification", [i, arm, "cold"])
        cold = legacy.finish(fresh, policies[arm[1]], rng, check, capture=True)
        legacy.equal_paths(live, cold)
        identity = dict(case=case, models=receipt["models"], manifest=ops.authority_sha("manifest"))
        terminal(prefix, identity, cold | {"identity": identity}, interrupt=True)
        _, recovered = terminal(prefix, identity)
        evidence.append(
            dict(case=case, recovered=recovered["sha256"], first=cold["first"]["action"])
        )
    ops.put(
        transfer.QUAL,
        dict(
            status="PASS",
            manifest=ops.authority_sha("manifest"),
            terminal_paths=8,
            fixtures=evidence,
        ),
    )


def original_pair(catalog, i, rep, seed, row):
    prefix = f"guidance/paired/{i:02}_{rep}"
    receipt = old_json(catalog, transfer.G1, prefix + ".json")
    if (
        receipt["status"] != "PASS"
        or receipt["completed_continuations"] != 2
        or (receipt["root"], receipt["repeat"], receipt["uid"], receipt["root_sha256"])
        != (i, rep, row["uid"], row["sha256"])
    ):
        raise ValueError("Inherited paired outcomes do not match the registered root")
    for arm in ("P", "E"):
        branch = old_json(catalog, transfer.G1, prefix + "_" + arm + ".json")
        identity = branch["identity"]
        if branch["result"] != receipt[arm] or identity != dict(
            root=i,
            repeat=rep,
            uid=row["uid"],
            root_sha=row["sha256"],
            seed=seed,
            side=arm,
            selection_sha=catalog[transfer.G1][transfer.SELECT],
            task="E6_GUIDANCE_COVERAGE_VALUE_02",
        ):
            raise ValueError("Inherited arm outcome or random stream differs")
    return {"PP": receipt["P"], "EP": receipt["E"]}


def paired(i, rep, check):
    plan, catalog = ops.schedule(), transfer.evidence()
    root, receipt, action, policies = frozen_root(i, catalog, plan, check)
    seed = plan["seeds"][4 * i + rep]
    outcomes = original_pair(catalog, i, rep, seed, plan["roots"][i])
    aliases: dict[str, str] = {}
    physical: dict[str, str] = {}
    match = receipt["match"]
    for arm in NEW:
        if arm[0] == "S" and match in {"P", "E"}:
            alias = match + arm[1]
            outcomes[arm] = outcomes[alias]
            aliases[arm] = alias
            continue
        check()
        name = f"continuations/{i:02}_{rep}_{arm}"
        identity: dict[str, Any] = dict(
            manifest=ops.authority_sha("manifest"),
            root=i,
            repeat=rep,
            uid=receipt["uid"],
            root_sha=receipt["root_sha"],
            arm=arm,
            seed=seed,
            models=receipt["models"],
            student_root_sha=ops.get(transfer.FROZEN)["receipts"][i],
        )
        if ops.exists(name + "_intent.json"):
            _, row = terminal(name, identity)
        else:
            lane = post_root(root, receipt, action, arm, check)
            rng = torch.Generator(device="cpu").manual_seed(seed)
            ops.reserve("continuation", [i, rep, arm])
            result = legacy.finish(lane, policies[arm[1]], rng, check)
            _, row = terminal(name, identity, result | {"identity": identity})
        outcomes[arm] = row["result"]
        physical[arm] = row["sha256"]
    ops.put(
        transfer.pair_name(i, rep),
        dict(
            status="PASS",
            root=i,
            repeat=rep,
            uid=receipt["uid"],
            seed=seed,
            parent=plan["roots"][i]["parent"],
            kind=plan["roots"][i]["kind"],
            outcomes=outcomes,
            aliases=aliases,
            physical=physical,
        ),
    )
