"""Bounded coverage, frozen root selection, and real E6 continuation recovery."""

from __future__ import annotations

import gzip
import hashlib
import pickle
import uuid
from collections import Counter
from types import SimpleNamespace

import torch
from experiment_ops.core import checked, sha

from puerto_rico.core.replay import state_hash
from puerto_rico.rl import expert_pool_credit as credit
from puerto_rico.rl import expert_pool_storage_v2 as storage
from scripts import e6_coverage_ops as ops
from scripts import e6_entry_g1 as entry
from scripts import e6_entry_ops as prior_ops
from scripts import e6_student_data as data
from scripts import e6_student_game as game_source
from scripts import e6_student_guidance_worker as original
from scripts import e6_student_rev02_ops as old
from scripts.critic_binding import adapted, bind
from scripts.e6_student_guidance_selection import KINDS, match_roots
from scripts.e6_student_query import seed as old_seed
from scripts.e6_student_rev02_parity import Lane
from scripts.e6_student_rev02_parity import specification as parity_scene

TOTAL = ops.BLOCKS * ops.BLOCK_SIZE
scene = bind(data, ops=ops, seed=ops.seed).scene
with_globals = entry.with_globals


def coordinates(index):
    if type(index) is not int or not 0 <= index < TOTAL:
        raise ValueError("unregistered coverage root index")
    block, within = divmod(index, ops.BLOCK_SIZE)
    parent, local = divmod(within, 128)
    return block, parent, 128 * block + local


def specification(index):
    _, parent, local = coordinates(index)
    return scene("G", parent, 0, local)


class CoverageLane(Lane):
    _make_bots = with_globals(credit.Lane._make_bots, seed=ops.seed)
    __init__ = with_globals(
        Lane.__init__,
        ops=ops,
        seed=ops.seed,
        _constructor=with_globals(storage.Lane.__init__, seed=ops.seed),
    )


class ContinuationLane(CoverageLane):
    query = None
    notify = storage.Lane.notify


restored = with_globals(entry.restored, ContinuationLane=ContinuationLane, ops=ops)


class CoverageGame(game_source.Game):
    __init__ = with_globals(game_source.Game.__init__, Lane=CoverageLane, seed=ops.seed)

    @staticmethod
    def validate_scene(spec):
        if any(
            type(spec.get(k)) is not int
            for k in ("parent", "episode", "seat", "collection_round", "seed")
        ):
            raise ValueError("Coverage scene type mismatch")
        parent, local = spec["parent"], spec["episode"]
        if not 0 <= parent < 3 or not 0 <= local < 512 or spec != scene("G", parent, 0, local):
            raise ValueError("Coverage scene schedule mismatch")


collect = adapted(
    original.collect,
    {
        **original.collect.__globals__,
        "ops": SimpleNamespace(
            CONTROL=ops.CONTROL, PRIMARY=ops.PRIMARY, cutoff=ops.cutoff, save=ops.save, put=ops.put
        ),
        "admit": lambda: ops.admit("collect", check_sources=False),
        "Game": CoverageGame,
        "scene": scene,
        "coordinates": coordinates,
        "TOTAL": TOTAL,
    },
    [
        ("index not in range(384)", "index not in range(TOTAL)"),
        ("parent, local = divmod(index, 128)", "_, parent, local = coordinates(index)"),
        ("{index:03}", "{index:04}"),
    ],
)


def fixtures():
    rows = entry.inherited_fixture_rows()
    if [r["row"] for r in rows] != ops.previous(ops.QUAL)["fixtures"]:
        raise ValueError("Coverage Q fixture whitelist mismatch")
    return rows


def occupied():
    prior = ops.previous("guidance/root_seeds.json")
    prior_pairs = set()
    if (prior_ops.PRIMARY / ops.SELECTION).exists():
        selected = ops.previous(ops.SELECTION)
        prior_pairs = {r["seed"] for r in selected.get("pair_seeds", [])}
    # Include the declared parity policy streams and the full private-batch namespace.
    additional: list[tuple[str | int, ...]] = [
        ("Q", "private-batch", p, i) for p in range(3) for i in range(300)
    ]

    for i in range(16):
        spec = parity_scene(i)
        table, stream, seat = spec["table"], spec["stream"], spec["seat"]
        additional.extend(
            [
                ("evaluation-focal", stream, table, i, seat),
                *(("opponent", stream, table, i, (seat + j) % 4) for j in range(1, 4)),
            ]
        )
    return (
        entry.old_values()
        | {old_seed(*x) for x in additional}
        | {r["seed"] for r in prior["rows"]}
        | prior_pairs
    )


seed_table = with_globals(entry.seed_table, ops=ops)
parent_model = with_globals(data.parent_model, ops=old)
score = with_globals(entry.score, ops=ops)


def registered_scenes(q_rows):
    scenes = [specification(i) for i in range(TOTAL)]
    labels: list[tuple[str | int, ...]] = [("G", "bootstrap")]
    labels.extend(("Q", "g1-interface", row["uid"]) for row in q_rows)
    for spec in scenes:
        labels.extend(entry.game_labels(spec, "G"))
    used = occupied()
    return scenes, dict(
        task=ops.TASK,
        rows=seed_table(labels, used),
        old_count=len(used),
        old_scope="ENTRY_01 tables; REV02 Q/G/train/private-batch; DEV/TEST declared only",
    )


def root_name(i):
    return f"guidance/collection/attempt00/{i:04}.json"


FIELDS = (
    "uid",
    "kind",
    "parent",
    "seat",
    "scene_group",
    "game",
    "semantic_sequence",
    "round",
    "payload",
    "sha256",
)


def candidates_from(index, receipt):
    base = root_name(index).removesuffix(".json")
    if (receipt["status"], receipt["index"], receipt["completed_games"], receipt["payload"]) != (
        "PASS",
        index,
        1,
        base + ".pkl.gz",
    ):
        raise ValueError("Coverage root receipt identity mismatch")
    checked(ops.PRIMARY / receipt["payload"], receipt["sha256"])
    checked(ops.BACKUP / receipt["payload"], receipt["sha256"])
    digest = sha(ops.BACKUP / root_name(index))
    _, parent, local = coordinates(index)
    kinds = set()
    rows = []
    for candidate in receipt["roots"]:
        row = {key: candidate[key] for key in FIELDS}
        kind = row["kind"]
        if (
            kind not in KINDS
            or kind in kinds
            or (row["game"], row["parent"], row["seat"], row["scene_group"])
            != (index, parent, local % 4, local // 4)
            or not 1 <= row["round"] <= 6
            or row["payload"] != f"{base}_roots/{kind}.pkl.gz"
        ):
            raise ValueError("Coverage candidate identity mismatch")
        checked(ops.PRIMARY / row["payload"], row["sha256"])
        checked(ops.BACKUP / row["payload"], row["sha256"])
        kinds.add(kind)
        rows.append(row | {"source_receipt_sha256": digest})
    return rows


def maximum_slots(rows):
    """Independent augmenting graph over scene IDs, including failed slots."""
    edges: dict[tuple[int, str, int], set[tuple[int, int]]] = {}
    for row in rows:
        slot = row["parent"], row["kind"], row["seat"]
        edges.setdefault(slot, set()).add((row["parent"], row["scene_group"]))
    assigned: dict[tuple[int, int], tuple[int, str, int]] = {}

    def add(slot, visited):
        for group in sorted(edges.get(slot, ())):
            if group in visited:
                continue
            visited.add(group)
            if group not in assigned or add(assigned[group], visited):
                assigned[group] = slot
                return True
        return False

    for p in range(3):
        for k in KINDS:
            for seat in range(4):
                for _ in range(2):
                    add((p, k, seat), set())
    return [sum(group[0] == p for group in assigned) for p in range(3)]


def coverage(rows, block, completed):
    if not 0 <= block < ops.BLOCKS or completed != (block + 1) * ops.BLOCK_SIZE:
        raise ValueError("Cannot select from incomplete block")
    if len({r["uid"] for r in rows}) != len(rows):
        raise ValueError("Duplicate coverage candidate UID")
    counts = Counter((r["parent"], r["kind"], r["seat"]) for r in rows)
    capacity = maximum_slots(rows)
    witness = dict(
        block=block,
        completed=completed,
        candidates=len(rows),
        capacity=capacity,
        counts=[
            dict(parent=p, kind=k, seat=s, candidates=counts[p, k, s])
            for p in range(3)
            for k in KINDS
            for s in range(4)
        ],
    )
    if sum(capacity) != ops.ROOTS:
        return witness | {"status": "INSUFFICIENT"}, None
    roots = match_roots(rows)
    return witness | {"status": "MATCHED"}, roots


def selection(roots, block, witness_sha):
    seeds = ops.bound_input("guidance/root_seeds.json", "seeds")
    used = occupied() | {r["seed"] for r in seeds["rows"]}
    labels = [("G", "continuation", r["uid"], repeat) for r in roots for repeat in range(4)]
    return dict(
        status="PASS",
        roots=roots,
        block=block,
        coverage_sha256=witness_sha,
        root_games=(block + 1) * ops.BLOCK_SIZE,
        pair_seeds=seed_table(labels, used),
        outcome_fields_read=False,
    )


def selected():
    value = ops.get(ops.SELECTION)
    roots = value["roots"]
    block = value["block"]
    checked(ops.PRIMARY / f"guidance/coverage/{block}.json", value["coverage_sha256"])
    checked(ops.BACKUP / f"guidance/coverage/{block}.json", value["coverage_sha256"])
    required = {(p, k, s): 2 for p in range(3) for k in KINDS for s in range(4)}
    if (
        value["status"] != "PASS"
        or len(roots) != 96
        or value["root_games"] != (block + 1) * ops.BLOCK_SIZE
        or not 0 <= block < ops.BLOCKS
        or len(value["pair_seeds"]) != 384
        or len({(r["parent"], r["scene_group"]) for r in roots}) != 96
        or sorted({r["uid"] for r in roots}) != [r["uid"] for r in roots]
        or Counter((r["parent"], r["kind"], r["seat"]) for r in roots) != required
    ):
        raise ValueError("Coverage selected root contract invalid")
    return value


def finish(lane, model, rng, check, capture=False):
    first = entry.next_focal(lane, model, rng, check) if capture else None
    lane.advance()
    while not lane.env.done:
        check()
        data.actor_semantic(lane, model, rng, "H_role", check)
        lane.advance()
    return dict(first=first, result=lane.result(), lane=lane.snapshot(), rng=rng.get_state())


def terminal(prefix, identity, value=None, *, interrupt=False):
    """Prepare digest before payload; recover a durable payload without replay."""
    intent_name, payload, receipt = (prefix + "_intent.json", prefix + ".pkl.gz", prefix + ".json")
    if value is not None:
        raw = gzip.compress(pickle.dumps(value, protocol=5), compresslevel=1, mtime=0)
        digest = hashlib.sha256(raw).hexdigest()
        ops.put(intent_name, dict(identity=identity, payload=payload, sha256=digest))
        ops.put(payload, raw, True)
    intent = ops.get(intent_name)
    if intent["identity"] != identity or intent["payload"] != payload:
        raise ValueError("Terminal transaction identity mismatch")
    saved = ops.load(payload, intent["sha256"])
    lane = restored(saved["lane"])
    if saved["identity"] != identity or not lane.env.done or lane.result() != saved["result"]:
        raise ValueError("Terminal transaction payload mismatch")
    if interrupt:
        return None
    result = saved["result"]
    focal = saved["lane"]["spec"]["seat"]
    scores = result["scores"]
    thirds = 4 * scores[focal] - sum(scores.values())
    row = dict(
        **intent,
        result=dict(
            margin=thirds / 3, margin_thirds=thirds, rank=result["rank"], win=result["win"]
        ),
    )
    ops.put(receipt, row)
    return saved, row


def equal_paths(live, cold):
    if live["result"] != cold["result"] or not torch.equal(live["rng"], cold["rng"]):
        raise ValueError("Cold terminal result or RNG differs")
    entry.equal_lanes(live["lane"], cold["lane"])
    left, right = live["first"], cold["first"]
    entry.equal_lanes(left["lane"], right["lane"])
    if (
        left["micro"] != right["micro"]
        or left["action"] != right["action"]
        or not torch.equal(left["rng"], right["rng"])
    ):
        raise ValueError("Cold next autonomous semantic step differs")


def qualify(branch, mode, check):
    index, arm = divmod(branch, 2)
    side = ("P", "E")[arm]
    registered = ops.bound_input("qualification/fixtures.json", "fixtures")["rows"][index]
    seed = ops.seed("Q", "g1-interface", registered["uid"])
    ident = dict(
        task=ops.TASK,
        manifest=ops.authority_sha("manifest"),
        fixture=registered["uid"],
        branch=branch,
        side=side,
        seed=seed,
        parent_sha=registered["parent_sha256"],
    )
    prefix = f"qualification/branches/{branch:02}"
    start = prefix + "_start.pkl.gz"
    live_id = ident | {"path": "live"}
    cold_id = ident | {"path": "cold"}
    if mode == "qual-commit":
        live, _ = terminal(prefix + "_live", live_id)
        cold, _ = terminal(prefix + "_cold", cold_id)
        equal_paths(live, cold)
        ops.put(
            prefix + "_passed.json",
            dict(
                branch=branch,
                identity=ident,
                live_sha=sha(ops.BACKUP / (prefix + "_live.pkl.gz")),
                cold_sha=sha(ops.BACKUP / (prefix + "_cold.pkl.gz")),
            ),
        )
        return
    model, digest = parent_model(registered["row"]["parent"])
    if digest != ident["parent_sha"]:
        raise ValueError("Qualification parent mismatch")
    rng = torch.Generator(device="cpu").manual_seed(seed)
    if mode == "qual-live":
        row = fixtures()[index]
        if {k: v for k, v in row.items() if k != "joint"} != registered:
            raise ValueError("Qualification fixture changed")
        lane = restored(row["joint"]["lane"])
        entry.intervention(lane, row[side], check)
        digest = ops.save(start, dict(identity=ident, lane=lane.snapshot(), rng=rng.get_state()))
        ops.put(prefix + "_start.json", dict(identity=ident, sha256=digest))
        identity, suffix = live_id, "_live"
    else:
        start_row = ops.get(prefix + "_start.json")
        snap = ops.load(start, start_row["sha256"])
        if snap["identity"] != ident or start_row["identity"] != ident:
            raise ValueError("Qualification checkpoint identity mismatch")
        lane = restored(snap["lane"])
        rng.set_state(snap["rng"])
        identity, suffix = cold_id, "_cold"
    check()
    ops.reserve(branch, mode)
    value = finish(lane, model, rng, check, capture=True) | {"identity": identity}
    terminal(prefix + suffix, identity, value, interrupt=mode == "qual-cold")


def paired(index, repeat, check):
    chosen = selected()
    row = chosen["roots"][index]
    checked(ops.PRIMARY / root_name(row["game"]), row["source_receipt_sha256"])
    checked(ops.BACKUP / root_name(row["game"]), row["source_receipt_sha256"])
    root = ops.load(row["payload"], row["sha256"])
    joint = root["joint"]
    spec = joint["lane"]["spec"]
    CoverageGame.validate_scene(spec)
    tx = joint["query"]["pending"]
    if (
        root["metadata"] != {k: row[k] for k in root["metadata"]}
        or spec != specification(row["game"])
        or tx["uid"] != row["uid"]
        or tx["suggestion"]["action"] != root["E"]
        or root["P"] == root["E"]
        or root["parent_sha"] != ops.PARENT_SHA[row["parent"]]
    ):
        raise ValueError("Coverage pair frozen intervention mismatch")
    model, digest = parent_model(row["parent"])
    if digest != root["parent_sha"]:
        raise ValueError("Coverage pair parent mismatch")
    label = ("G", "continuation", row["uid"], repeat)
    seed = ops.seed(*label)
    if chosen["pair_seeds"][4 * index + repeat] != dict(labels=list(label), seed=seed):
        raise ValueError("Coverage pair seed mismatch")
    prefix = f"guidance/paired/{index:02}_{repeat}"
    results = {}
    for side in ("P", "E"):
        identity = dict(
            task=ops.TASK,
            selection_sha=sha(ops.BACKUP / ops.SELECTION),
            uid=row["uid"],
            root_sha=row["sha256"],
            side=side,
            seed=seed,
            root=index,
            repeat=repeat,
        )
        branch = prefix + "_" + side
        if ops.existing(branch + "_intent.json"):
            _, receipt = terminal(branch, identity)
        else:
            lane = restored(joint["lane"])
            entry.intervention(lane, root[side], check)
            if side == "P" and state_hash(lane.env.state) != root["original_post_hash"]:
                raise ValueError("Coverage P intervention post-state differs")
            rng = torch.Generator(device="cpu").manual_seed(seed)
            check()
            ops.put(f"budget/continuations/{uuid.uuid4().hex}.json", identity)
            value = finish(lane, model, rng, check) | {"identity": identity}
            _, receipt = terminal(branch, identity, value)
        results[side] = receipt["result"]
    ops.put(
        prefix + ".json",
        dict(
            status="PASS",
            root=index,
            repeat=repeat,
            uid=row["uid"],
            root_sha256=row["sha256"],
            parent=row["parent"],
            kind=row["kind"],
            completed_continuations=2,
            **results,
        ),
    )


def report_score(check):
    chosen = selected()
    rows = []
    distribution = []
    for i, root in enumerate(chosen["roots"]):
        spec = specification(root["game"])
        distribution.append(
            {k: spec[k] for k in ("table", "combination", "permutation", "seat")}
            | {"uid": root["uid"], "block": coordinates(root["game"])[0]}
        )
        for repeat in range(4):
            check()
            receipt = ops.get(f"guidance/paired/{i:02}_{repeat}.json")
            if (
                receipt["status"] != "PASS"
                or receipt["completed_continuations"] != 2
                or tuple(
                    receipt[k] for k in ("root", "repeat", "uid", "root_sha256", "parent", "kind")
                )
                != (i, repeat, root["uid"], root["sha256"], root["parent"], root["kind"])
            ):
                raise ValueError("Coverage paired result receipt mismatch")
            for side in ("P", "E"):
                branch = ops.get(f"guidance/paired/{i:02}_{repeat}_{side}.json")
                checked(ops.PRIMARY / branch["payload"], branch["sha256"])
                checked(ops.BACKUP / branch["payload"], branch["sha256"])
                if branch["result"] != receipt[side] or branch["identity"] != dict(
                    task=ops.TASK,
                    selection_sha=sha(ops.BACKUP / ops.SELECTION),
                    uid=root["uid"],
                    root_sha=root["sha256"],
                    side=side,
                    seed=chosen["pair_seeds"][4 * i + repeat]["seed"],
                    root=i,
                    repeat=repeat,
                ):
                    raise ValueError("Coverage branch aggregate identity mismatch")
            rows.append(receipt)
    result = score(rows)
    check()
    ops.put(
        "guidance/result.json",
        result
        | dict(root_games=chosen["root_games"], continuations=768, distribution=distribution),
    )
