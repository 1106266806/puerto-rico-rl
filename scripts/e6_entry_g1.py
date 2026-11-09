"""Single-suggestion evaluation in the new, separately admitted experiment."""

from __future__ import annotations

import copy
import pickle
from fractions import Fraction
from types import FunctionType, SimpleNamespace

import torch

from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
from puerto_rico.rl import expert_pool_credit as credit
from puerto_rico.rl import expert_pool_storage_v2 as storage
from scripts import e6_entry_ops as ops
from scripts import e6_student_data as data
from scripts import e6_student_game as game_source
from scripts import e6_student_guidance_worker as original
from scripts.critic_binding import bind
from scripts.e6_student_digest import typed_digest
from scripts.e6_student_g0 import micro_plan
from scripts.e6_student_guidance_selection import KINDS, infer, match_roots
from scripts.e6_student_query import seed as old_seed
from scripts.e6_student_rev02_parity import Lane
from scripts.p2_transactions import fingerprint
from scripts.qualify_expert_pool_p2 import equal as structural_equal

scene = bind(data, ops=ops, seed=ops.seed).scene
parent_model = data.parent_model


def with_globals(function, **changes):
    """Reuse reviewed semantics with explicitly scoped dependencies."""
    return FunctionType(
        function.__code__,
        {**function.__globals__, **changes},
        function.__name__,
        function.__defaults__,
        function.__closure__,
    )


class EntryLane(Lane):
    _make_bots = with_globals(credit.Lane._make_bots, seed=ops.seed)
    __init__ = with_globals(
        Lane.__init__,
        ops=ops,
        seed=ops.seed,
        _constructor=with_globals(storage.Lane.__init__, seed=ops.seed),
    )


class EntryGame(game_source.Game):
    __init__ = with_globals(game_source.Game.__init__, Lane=EntryLane, seed=ops.seed)
    validate_scene = staticmethod(
        with_globals(
            game_source.Game.validate_scene,
            ops=ops,
            scene=scene,
        )
    )


class ContinuationLane(EntryLane):
    query = None
    notify = storage.Lane.notify


def seed_table(labels, old_values=()):
    occupied = set(old_values)
    result = []
    for label in dict.fromkeys(labels):
        value = ops.seed(*label)
        if value in occupied:
            raise ValueError(f"Independent E6 seed collision: {label}")
        occupied.add(value)
        result.append(dict(labels=label, seed=value))
    return result


def game_labels(spec, domain):
    parent, local, seat = (spec[k] for k in ("parent", "episode", "seat"))
    return [
        (domain, "game", parent, spec["collection_round"], local // 4),
        ("focal", spec["stream"], local, seat),
        ("evaluation-focal", spec["stream"], spec["table"], local, seat),
        *(("opponent", spec["stream"], spec["table"], local, (seat + i) % 4) for i in range(1, 4)),
    ]


def old_values():
    names = []
    for parent in range(3):
        for local in range(8):
            table = data.TABLES[(2 * parent + local // 4) % 4]
            names.extend(game_labels(data.scene("Q", parent, 0, local, table), "Q"))
        for local in range(128):
            names.extend(game_labels(data.scene("G", parent, 0, local), "G"))
            for round_index in range(4):
                names.extend(game_labels(data.scene("train", parent, round_index, local), "train"))
    names.extend(("Q", "private-batch", 0, i) for i in range(300))
    names.extend(("Q", "parity", "game", i) for i in range(4))
    return {old_seed(*name) for name in names}


def freeze_seeds(fixtures):
    labels = [("G", "bootstrap")]
    for index in range(384):
        parent, local = divmod(index, 128)
        labels.extend(game_labels(scene("G", parent, 0, local), "G"))
    labels.extend(("Q", "g1-interface", row["uid"]) for row in fixtures)
    ops.put(
        "guidance/root_seeds.json",
        dict(
            task=ops.TASK,
            rows=seed_table(labels, old_values()),
            old_scope="Declared REV02 Q/G/train scene schedules, Q parity and private batches",
        ),
    )


def freeze_pair_seeds(selected):
    occupied = old_values() | {r["seed"] for r in ops.get("guidance/root_seeds.json")["rows"]}
    labels = [("G", "continuation", r["uid"], repeat) for r in selected for repeat in range(4)]
    return seed_table(labels, occupied)


def inherited_fixture_rows():
    by_kind = {}
    sources = ops.old_read("qualification/student_complete.json")["paths"]
    for source in sorted(sources, key=lambda r: r["index"]):
        if len(by_kind) == 4:
            break
        rows = sorted(
            (
                r
                for r in source["checkpoints"]
                if r["site"] == "before_action" and r["mode"] == "H_role" and r["kind"] in KINDS
            ),
            key=lambda r: (r["index"], r["payload"]),
        )
        if not rows:
            continue
        game = ops.old.load(source["payload"], source["sha256"])
        candidates = {label["uid"]: label for label in game["candidates"]}
        for row in rows:
            if row["kind"] in by_kind:
                continue
            state = ops.old.load(row["payload"], row["sha256"])
            tx = state["joint"]["query"]["pending"]
            label = candidates[tx["uid"]]
            if (
                label["kind"] != row["kind"]
                or label["action"] != tx["suggestion"]["action"]
                or label["game"][0].split("/")[1] != "Q"
            ):
                raise ValueError("Fixture source transaction identity mismatch")
            if label["action"] == label["actual_action"]:
                continue
            env = pickle.loads(state["joint"]["lane"]["env"])
            if original.eligible(env, label):
                by_kind[row["kind"]] = dict(
                    row=row,
                    uid=label["uid"],
                    joint=state["joint"],
                    E=label["action"],
                    P=label["actual_action"],
                    source_sha256=source["sha256"],
                    parent_sha256=game["parent_sha"],
                )
    if set(by_kind) != set(KINDS):
        raise ValueError(
            f"No inherited eligible before-action fixture for {set(KINDS) - set(by_kind)}"
        )
    return [by_kind[kind] for kind in KINDS]


def equal_lanes(left, right):
    """Compare all state, independent of pickle memo and compression layout."""
    special = {"env", "bots", "focal"}
    for field in special:
        if field not in left or field not in right:
            raise ValueError(f"Complete lane snapshot lacks {field}")
    structural_equal(left["env"], right["env"], "lane/env")
    if left["bots"].keys() != right["bots"].keys():
        raise ValueError("Complete lane opponent identities differ")
    for seat in left["bots"]:
        a, b = (typed_digest(storage.State.loads(x["bots"][seat])) for x in (left, right))
        if a != b:
            raise ValueError(f"Exact typed opponent state differs at seat {seat}")
    if (left["focal"] is None) != (right["focal"] is None):
        raise ValueError("Focal policy presence differs")
    if left["focal"] is not None:
        a, b = (typed_digest(storage.State.loads(x["focal"])) for x in (left, right))
        if a != b:
            raise ValueError("Exact typed focal policy state differs")
    if fingerprint({k: v for k, v in left.items() if k not in special}) != fingerprint(
        {k: v for k, v in right.items() if k not in special}
    ):
        raise ValueError("Complete lane metadata or action history differs")


def restored(snapshot):
    lane = ContinuationLane.restore(ops.EXPERT_BACKUP, copy.deepcopy(snapshot))
    equal_lanes(snapshot, lane.snapshot())
    return lane


def intervention(lane, action, check):
    for micro in micro_plan(lane.env, action_from_dict(action)):
        check()
        lane.step(micro)
    if action_to_dict(lane.env._last_action) != action:
        raise ValueError("Continuation root action identity mismatch")


def next_focal(lane, model, rng, check):
    check()
    lane.advance()
    if lane.env.done:
        raise ValueError("Interface fixture cannot reach a next focal semantic choice")
    moves = data.actor_semantic(lane, model, rng, "H_role", check)
    return dict(
        micro=moves,
        action=action_to_dict(lane.env._last_action),
        lane=lane.snapshot(),
        rng=rng.get_state(),
    )


def qualify(check):
    fixtures = inherited_fixture_rows()
    freeze_seeds(fixtures)
    ops.put(
        "qualification/g1_fixture_manifest.json",
        [{k: v for k, v in row.items() if k != "joint"} for row in fixtures],
    )
    output = []
    for row in fixtures:
        model, digest = parent_model(row["row"]["parent"])
        if digest != row["parent_sha256"]:
            raise ValueError("Fixture parent mismatch")
        seed = ops.seed("Q", "g1-interface", row["uid"])
        for side in ("P", "E"):
            lane = restored(row["joint"]["lane"])
            intervention(lane, row[side], check)
            rng = torch.Generator(device="cpu").manual_seed(seed)
            snap = dict(lane=lane.snapshot(), rng=rng.get_state(), uid=row["uid"], branch=side)
            name = f"qualification/g1/{row['row']['kind']}_{side}.pkl.gz"
            checksum = ops.save(name, snap)
            expected = next_focal(lane, model, rng, check)
            cold = ops.load(name, checksum)
            recovered = restored(cold["lane"])
            rng.set_state(cold["rng"])
            actual = next_focal(recovered, model, rng, check)
            equal_lanes(expected["lane"], actual["lane"])
            if fingerprint({k: v for k, v in expected.items() if k != "lane"}) != fingerprint(
                {k: v for k, v in actual.items() if k != "lane"}
            ):
                raise ValueError("Real independent focal action changed after F cold recovery")
            output.append(
                dict(
                    uid=row["uid"],
                    branch=side,
                    payload=name,
                    sha256=checksum,
                    result_sha256=fingerprint(actual),
                    next_action=actual["action"],
                )
            )
    inherited = ops.get("control/inherited_evidence.json")
    if ops.inherited_evidence() != inherited:
        raise ValueError("Inherited teacher evidence changed")
    ops.put(
        "qualification/teacher_interface_admission.json",
        dict(
            status="PASS",
            private_fit_target_required=False,
            fixtures=[f["row"] for f in fixtures],
            probe_receipts=output,
            next_focal_semantics=16,
            original_evidence=inherited,
            manifest_sha256=ops.authority_sha("manifest"),
            freeze_sha256=ops.authority_sha("freeze"),
        ),
    )


# Reuse the audited collection function, including the transaction and
# outcome-blind per-game candidate reduction. Rebind only the new entry scope.
_collect_ops = SimpleNamespace(
    CONTROL=ops.CONTROL,
    PRIMARY=ops.PRIMARY,
    cutoff=ops.cutoff,
    save=ops.save,
    put=ops.put,
)
collect = with_globals(
    original.collect,
    ops=_collect_ops,
    admit=lambda: ops.admit("collect", check_sources=False),
    Game=EntryGame,
    scene=scene,
)


def paired(index, repeat, check):
    if not (0 <= index < 96 and 0 <= repeat < 4):
        raise ValueError("Unregistered paired continuation")
    selection = ops.get("guidance/selection.json")
    if selection["status"] != "PASS" or len(selection["roots"]) != 96:
        raise ValueError("Selection not qualified")
    row = selection["roots"][index]
    root = ops.load(row["payload"], row["sha256"])
    joint = root["joint"]
    specification = joint["lane"]["spec"]
    EntryGame.validate_scene(specification)
    tx = joint["query"]["pending"]
    if (
        root["metadata"] != {k: row[k] for k in root["metadata"]}
        or specification["parent"] != row["parent"]
        or specification["seat"] != row["seat"]
        or tx["uid"] != row["uid"]
        or tx["suggestion"]["action"] != root["E"]
        or root["E"] == root["P"]
    ):
        raise ValueError("Pair root action or state identity mismatch")
    model, digest = parent_model(row["parent"])
    if digest != root["parent_sha"]:
        raise ValueError("Pair parent identity mismatch")
    label = ("G", "continuation", row["uid"], repeat)
    seed_row = selection["pair_seeds"][4 * index + repeat]
    if seed_row != dict(labels=list(label), seed=ops.seed(*label)):
        raise ValueError("Pair continuation stream mismatch")
    path = f"guidance/paired/{index:02}_{repeat}"
    results = {}
    for side in ("P", "E"):
        name = f"{path}_{side}.json"
        if (ops.PRIMARY / name).exists():
            receipt = ops.get(name)
            if receipt["root_sha256"] != row["sha256"] or receipt["seed"] != seed_row["seed"]:
                raise ValueError("Committed branch identity mismatch")
            ops.load(receipt["payload"], receipt["sha256"])
            results[side] = receipt["result"]
            continue
        lane = restored(joint["lane"])
        intervention(lane, root[side], check)
        if side == "P" and state_hash(lane.env.state) != root["original_post_hash"]:
            raise ValueError("Saved student action did not reproduce original root outcome")
        rng = torch.Generator(device="cpu").manual_seed(seed_row["seed"])
        ops.save(f"{path}_{side}_start.pkl.gz", dict(lane=lane.snapshot(), rng=rng.get_state()))
        lane.advance()
        while not lane.env.done:
            check()
            data.actor_semantic(lane, model, rng, "H_role", check)
            lane.advance()
        result = lane.result()
        scores = result["scores"]
        margin_thirds = 4 * scores[lane.seat] - sum(scores.values())
        results[side] = dict(
            margin=margin_thirds / 3,
            margin_thirds=margin_thirds,
            rank=result["rank"],
            win=result["win"],
        )
        payload = f"{path}_{side}.pkl.gz"
        sha = ops.save(payload, dict(result=result, lane=lane.snapshot(), rng=rng.get_state()))
        ops.put(
            name,
            dict(
                root_sha256=row["sha256"],
                seed=seed_row["seed"],
                payload=payload,
                sha256=sha,
                result=results[side],
            ),
        )
    ops.put(
        f"{path}.json",
        dict(
            status="PASS",
            root=index,
            repeat=repeat,
            parent=row["parent"],
            kind=row["kind"],
            uid=row["uid"],
            completed_continuations=2,
            root_sha256=row["sha256"],
            **results,
        ),
    )


def score(rows):
    result = infer(rows, ops.seed("G", "bootstrap"))
    root_thirds = [0] * 96
    root_ranks = [0] * 96
    for row in rows:
        root_thirds[row["root"]] += row["E"]["margin_thirds"] - row["P"]["margin_thirds"]
        root_ranks[row["root"]] += row["P"]["rank"] - row["E"]["rank"]
    for root, delta, rank in zip(result["roots"], root_thirds, root_ranks, strict=True):
        if abs(root["margin"] - float(Fraction(delta, 12))) > 1e-12 or root["rank"] != rank / 4:
            raise ValueError("Independent per-root rational result disagrees")
    if (
        abs(result["point"]["margin"] - float(Fraction(sum(root_thirds), 96 * 12))) > 1e-12
        or abs(result["point"]["rank"] - sum(root_ranks) / (96 * 4)) > 1e-12
    ):
        raise ValueError("Independent aggregate rational result disagrees")
    return result


def select(candidates):
    roots = match_roots(candidates)
    return dict(
        status="PASS",
        roots=roots,
        candidate_count=len(candidates),
        pair_seeds=freeze_pair_seeds(roots),
        outcome_fields_read=False,
    )
