"""Coverage-aware label selection and pinned, balanced other-layer sampling."""

from __future__ import annotations

import math
import random
import uuid
from collections import Counter, defaultdict
from typing import Any

from experiment_ops.core import checked

from scripts import e6_student_learning as bc
from scripts import e6_teaching_ops as parent
from scripts import e6_teaching_revision as revision
from scripts import e6_teaching_work as original
from scripts.critic_binding import adapted, bind
from scripts.e6_student_qualification import equal
from scripts.p2_transactions import fingerprint

ops = revision.ops
UPDATES = 500
OTHER_PER_BATCH = 8


def select_labels(candidates, count=4096, minimum=32):
    eligible = sorted((r for r in candidates if r["nonforced"]), key=lambda r: r["uid"])
    if len({r["uid"] for r in eligible}) != len(eligible):
        raise ValueError("Duplicate eligible label")
    layers, subtypes = defaultdict(list), defaultdict(list)
    for row in eligible:
        category = bc.layer(row["kind"])
        layers[category].append(row)
        if category == "other":
            subtypes[row["kind"]].append(row)
    if len(eligible) < count or any(len(layers[key]) < minimum for key in bc.LAYERS):
        raise ValueError("DATA_COVERAGE_INSUFFICIENT: initial pool")
    selected = {row["uid"]: row for kind in sorted(subtypes) for row in subtypes[kind][:minimum]}
    for category in bc.LAYERS:
        already = sum(bc.layer(row["kind"]) == category for row in selected.values())
        rest = [r for r in layers[category] if r["uid"] not in selected]
        for row in rest[: max(0, minimum - already)]:
            selected[row["uid"]] = row
    if len(selected) > count:
        raise ValueError("DATA_COVERAGE_INSUFFICIENT: subtype quota exceeds label budget")
    for row in eligible:
        if len(selected) == count:
            break
        selected.setdefault(row["uid"], row)
    return list(selected.values())


def source_game(name, membership):
    for root in (parent.PRIMARY, parent.BACKUP):
        checked(root / name, membership[name])
    receipt = parent.get(name)
    payload, digest = receipt["payload"], receipt["sha256"]
    if membership[payload] != digest:
        raise ValueError("Inherited game payload differs from the sealed inventory")
    return receipt, parent.load(payload, digest)


def shuffle_plan(data, p, dataset_sha, scope):
    uids = sorted(r["uid"] for r in data if bc.layer(r["kind"]) == "other")
    if not uids or len(set(uids)) != len(uids):
        raise ValueError("Missing or nonunique other-layer UIDs")
    draws = []
    for epoch in range(math.ceil(UPDATES * OTHER_PER_BATCH / len(uids))):
        permutation = list(uids)
        random.Random(ops.seed("other-shuffle", scope, p, dataset_sha, epoch)).shuffle(permutation)
        draws.extend(permutation)
    draws = draws[: UPDATES * OTHER_PER_BATCH]
    counts = Counter(draws)
    floor, remainder = divmod(len(draws), len(uids))
    if any(counts[uid] not in {floor, floor + bool(remainder)} for uid in uids):
        raise ValueError("Other-layer exposure is out of bounds")
    return dict(
        scope=scope,
        parent=p,
        dataset_sha=dataset_sha,
        other_count=len(uids),
        draws=draws,
        minimum=floor,
        maximum=floor + bool(remainder),
    )


class FrozenSampler:
    """Read an immutable draw schedule using the optimizer cursor."""

    def __init__(self, data, p, dataset_sha, plan, scope):
        if plan != shuffle_plan(data, p, dataset_sha, scope):
            raise ValueError("Other-layer shuffle differs from the registered plan")
        self.groups = {key: [r for r in data if bc.layer(r["kind"]) == key] for key in bc.LAYERS}
        if any(not rows for rows in self.groups.values()):
            raise ValueError("Missing a supervised layer")
        self.by_uid = {r["uid"]: r for r in self.groups["other"]}
        self.plan, self.parent = plan, p
        self.scope = scope

    def batch(self, p, update):
        if p != self.parent or not 0 <= update < UPDATES:
            raise ValueError("Invalid sampler cursor or parent")
        # Retain the seven original streams and their three draws per slot.
        seed = parent.seed if self.scope == "train" else ops.seed
        rng = random.Random(seed("sampler", p, update))
        batch = []
        for category in bc.LAYERS:
            pool = self.groups[category]
            for j in range(OTHER_PER_BATCH):
                _, _, u = rng.random(), rng.random(), rng.random()
                if category == "other":
                    uid = self.plan["draws"][update * OTHER_PER_BATCH + j]
                    batch.append(self.by_uid[uid])
                else:
                    batch.append(pool[int(u * len(pool))])
        return batch


def read_plan(row):
    for root in (ops.PRIMARY, ops.BACKUP):
        checked(root / row["sampling"], row["sampling_sha"])
    return ops.get(row["sampling"])


def production_sampler(data, p, row):
    return FrozenSampler(data, p, row["sha256"], read_plan(row), "train")


def select(p, check):
    membership = revision.read_evidence()["membership"]
    sources = ops.schedule()["collection"][128 * p : 128 * (p + 1)]
    candidates: list[dict[str, Any]] = []
    receipts = []
    for i, scene in enumerate(sources):
        check()
        name = parent.game_path(p, i)
        receipt, (result, labels) = source_game(name, membership)
        if (
            receipt["scene"] != scene
            or result["spec"] != scene
            or not result["replay_verified"]
            or len(labels) != receipt["labels"]
        ):
            raise ValueError("Inherited game does not match the registered collection")
        receipts.append(dict(receipt=name, sha256=membership[name], payload_sha=receipt["sha256"]))
        candidates.extend(
            dict(uid=r["uid"], kind=r["kind"], nonforced=r["nonforced"], game=i) for r in labels
        )
    eligible = Counter(r["kind"] for r in candidates if r["nonforced"])
    try:
        chosen = select_labels(candidates)
    except ValueError as error:
        if not str(error).startswith("DATA_COVERAGE_INSUFFICIENT"):
            raise
        ops.put(
            ops.dataset_path(p),
            dict(
                status="DATA_COVERAGE_INSUFFICIENT",
                parent=p,
                reason=str(error),
                eligible=dict(eligible),
            ),
        )
        return
    wanted = {row["uid"] for row in chosen}
    data_by_uid = {}
    for receipt in receipts:
        check()
        _, (_, labels) = source_game(receipt["receipt"], membership)
        for row in labels:
            if row["uid"] in wanted:
                original.audit_label(row)
                data_by_uid[row["uid"]] = row
    data = [data_by_uid[r["uid"]] for r in chosen]
    selected = Counter(r["kind"] for r in data)
    layers = Counter(bc.layer(r["kind"]) for r in data)
    if (
        len(data) != 4096
        or min(layers.values()) < 32
        or any(
            selected[kind] < min(32, n) for kind, n in eligible.items() if bc.layer(kind) == "other"
        )
    ):
        raise ValueError("Selected label set violates the registered coverage")
    planned = bc.rows(data)
    if not math.isclose(sum(w for _, w in planned), 1, abs_tol=1e-10):
        raise ValueError("Semantic weights do not sum to one")
    prefix = f"datasets/payloads/P{p}_{uuid.uuid4().hex}"
    payload, sampling = prefix + ".pkl.gz", prefix + "_draws.json"
    digest = ops.save(payload, data)
    plan = shuffle_plan(data, p, digest, "train")
    sampling_sha = ops.put(sampling, plan)
    ops.put(
        ops.dataset_path(p),
        dict(
            status="PASS",
            count=4096,
            parent=p,
            payload=payload,
            sha256=digest,
            eligible=dict(eligible),
            selected=dict(selected),
            layers=dict(layers),
            sampling=sampling,
            sampling_sha=sampling_sha,
            micro_rows=len(planned),
            sources=receipts,
            other_exposure=[plan["minimum"], plan["maximum"]],
            parent_seal=revision.PARENT_SEAL,
        ),
    )


def checkpoint(name, value, **fields):
    payload = f"{name.removesuffix('.json')}_{uuid.uuid4().hex}.pkl.gz"
    digest = ops.save(payload, value)
    return ops.put(name, dict(sha256=digest, payload=payload, **fields))


_work = bind(original, ops=ops, checkpoint=checkpoint, production_sampler=production_sampler)
train = adapted(
    original.train,
    vars(_work),
    [
        ("sampler = Sampler(data)", "sampler = production_sampler(data, p, row)"),
        (
            'identity = (ops.TASK, p, row["sha256"], ops.authority_sha("manifest"))',
            'identity = (ops.TASK, p, row["sha256"], row["sampling_sha"],'
            ' ops.authority_sha("manifest"))',
        ),
        (
            "        learner.restore(restored(ops.get(train_path(p, start))))",
            "        previous = ops.get(train_path(p, start))\n"
            '        if (previous["other_cursor"] != start * 8\n'
            '                or previous["identity"] != list(identity)):\n'
            '            raise ValueError("Invalid training sampler cursor or ancestry")\n'
            "        learner.restore(restored(previous))",
        ),
        (
            "        metrics=metrics,",
            "        metrics=metrics,\n        other_cursor=(start + 50) * 8,",
        ),
    ],
)
# Reuse the preregistered focal seed so both arms see the original paired random streams.
_work.evaluate_game = bind(original, ops=bind(ops, seed=parent.seed)).evaluate_game
evaluate = _work.evaluate


def q_learner(check):
    for p in range(3):
        row = ops.get(ops.dataset_path(p))
        data = _work.restored(row)
        sampler = production_sampler(data, p, row)
        draws = Counter(
            uid
            for i in range(UPDATES)
            for uid in [r["uid"] for r in sampler.batch(p, i) if bc.layer(r["kind"]) == "other"]
        )
        if draws != Counter(sampler.plan["draws"]) or (
            min(draws.values()),
            max(draws.values()),
        ) != (5, 6):
            raise ValueError("The 500-step sampler does not consume the exact registered draws")
        del data, sampler
    labels: list[dict[str, Any]] = []
    source = revision.read_evidence()["membership"]
    for i in range(4):
        _, (_, records) = source_game(f"qualification/game_{i}.json", source)
        labels.extend(r for r in records if r["nonforced"])
    attempt = "qualification/attempts/" + uuid.uuid4().hex
    labels_sha = ops.save(attempt + "/labels.pkl.gz", labels)
    sampling = attempt + "/draws.json"
    plan = shuffle_plan(labels, 0, labels_sha, "Q")
    receipt = dict(sampling=sampling, sampling_sha=ops.put(sampling, plan))
    sampler = FrozenSampler(labels, 0, labels_sha, plan, "Q")
    identity = (ops.TASK, "Q", ops.authority_sha("manifest"), labels_sha, receipt["sampling_sha"])

    def learner():
        check()
        return _work.learner_for(0, identity)

    live = learner()
    initial = live.snapshot()
    _work.register_optimizer(live, 0, True)
    batch0, batch1 = sampler.batch(0, 0), sampler.batch(0, 1)
    first = live.update(batch0, check=check)
    boundary = attempt + "/boundary.json"
    checkpoint(boundary, live.snapshot(), other_cursor=8)
    expected = live.update(batch1, check=check)
    terminal = live.snapshot()
    del live
    cold = learner()
    row = ops.get(boundary)
    cold.restore(_work.restored(row))
    cold_labels = ops.load(attempt + "/labels.pkl.gz", labels_sha)
    cold_sampler = FrozenSampler(cold_labels, 0, labels_sha, read_plan(receipt), "Q")
    if row["other_cursor"] != cold.updates * 8:
        raise ValueError("Qualification sampler cursor disagrees with the F drive snapshot")
    next_batch = cold_sampler.batch(0, cold.updates)
    if [r["uid"] for r in next_batch] != [r["uid"] for r in batch1]:
        raise ValueError("Cold resume changes the next training batch")
    _work.register_optimizer(cold, 0, True)
    equal(expected, cold.update(next_batch, check=check))
    equal(terminal, cold.snapshot())
    del cold
    interrupted = learner()
    interrupted.restore(initial)
    partial = attempt + "/partial.json"

    class Interruption(Exception):
        pass

    def save_partial(state):
        checkpoint(partial, state.snapshot(), other_cursor=0)
        raise Interruption

    try:
        interrupted.update(batch0, chunk=32, check=check, interrupt=save_partial)
    except Interruption:
        del interrupted
    else:
        raise ValueError("Partial-batch recovery was not exercised")
    cold = learner()
    cold.restore(_work.restored(ops.get(partial)))
    if cold.pending is None or not 0 < cold.pending["cursor"] < len(bc.rows(batch0)):
        raise ValueError("Missing strict partial-gradient checkpoint")
    _work.register_optimizer(cold, 0, True)
    actual = cold.update(cold_sampler.batch(0, 0), chunk=32, check=check)
    if not math.isclose(first["ce"], actual["ce"], abs_tol=1e-5, rel_tol=1e-5):
        raise ValueError("Split and unsplit objectives differ")
    cold.update(next_batch, check=check)
    equal(terminal, cold.snapshot())
    ops.put(
        revision.QUAL,
        dict(
            status="PASS",
            manifest=ops.authority_sha("manifest"),
            formal_plans=3,
            qualified_updates=5,
            inherited_qualification=revision.PARENT_QUAL,
            boundary=boundary,
            partial=partial,
            next_batch_sha=fingerprint([r["uid"] for r in next_batch]),
            **receipt,
        ),
    )
