"""Reproduce the original 300-update diagnostic with durable observations."""

from __future__ import annotations

import copy
import math
import uuid
from collections import Counter, defaultdict

import numpy as np
import torch
from torch.nn import functional as F

from puerto_rico.core.replay import action_from_dict
from puerto_rico.rl.expert_pool_p2_observation import CONTRACT
from scripts import e6_entry_ops as ops
from scripts.e6_student_data import parent_model
from scripts.e6_student_learning import prepare_chunk, rows
from scripts.e6_student_learning_state import Learner
from scripts.e6_student_qualification import dataset, equal, private_batch
from scripts.p2_transactions import fingerprint


def audit(data):
    if fingerprint(data) != ops.DATA_SHA or len({row["uid"] for row in data}) != 128:
        raise ValueError("D0 data identity mismatch")
    groups = defaultdict(lambda: defaultdict(float))
    counts = defaultdict(Counter)
    manifest = []
    for record in data:
        if (
            record["input_contract"] != CONTRACT
            or record["source"] != "teacher-shadow-prefix"
            or not record["nonforced"]
            or not record["steps"]
        ):
            raise ValueError("D0 record provenance or schema mismatch")
        action_from_dict(record["action"])
        action_from_dict(record["actual_action"])
        for row in record["steps"]:
            entities, pad, mask, action = (
                row[k] for k in ("entities", "padding", "mask", "action")
            )
            if (
                entities.shape != (192, 32)
                or pad.shape != (192,)
                or mask.shape != (3393,)
                or entities.dtype != np.float32
                or pad.dtype != np.bool_
                or mask.dtype != np.bool_
                or not np.isfinite(entities).all()
                or not 0 <= action < 3393
                or not mask[action]
                or row["forced"] != (int(mask.sum()) == 1)
            ):
                raise ValueError(f"Invalid D0 observation or legal label: {record['uid']}")
        manifest.append(
            {
                k: record[k]
                for k in (
                    "uid",
                    "kind",
                    "game",
                    "round",
                    "semantic_sequence",
                    "action",
                    "actual_action",
                )
            }
            | {"micro_rows": len(record["steps"])}
        )
    planned = rows(data)
    if len(planned) != 165 or not math.isclose(sum(w for _, w in planned), 1.0):
        raise ValueError("D0 micro row or semantic weighting mismatch")
    for row, weight in planned:
        effective = np.where(row["padding"][:, None], np.float32(0), row["entities"])
        # Signed zeros have the same model input value.
        effective[effective == 0] = 0
        key = fingerprint((effective, row["mask"]))
        groups[key][row["action"]] += weight
        counts[key][row["action"]] += 1
    conflicts = [key for key, values in counts.items() if len(values) > 1]
    return dict(
        data_sha256=ops.DATA_SHA,
        records=manifest,
        micro_rows=165,
        class_counts=dict(Counter(r["kind"] for r in data)),
        collisions=[dict(key=k, counts=dict(counts[k])) for k in conflicts],
        minimum_empirical_ce=-sum(
            weight * math.log(weight / sum(values.values()))
            for values in groups.values()
            for weight in values.values()
        ),
        maximum_empirical_top1=sum(max(v.values()) for v in counts.values()) / len(planned),
    )


def diagnose(learner, data):
    planned = rows(data)
    with torch.inference_mode():
        x, padding, mask, actions, weights = prepare_chunk(planned, learner.device)
        raw, _ = learner.model(x, padding)
        if not torch.isfinite(raw).all():
            raise FloatingPointError("Nonfinite D0 diagnostic logits")
        logits = raw.masked_fill(~mask, -torch.inf)
        losses = F.cross_entropy(logits, actions, reduction="none")
        ce = float((losses * weights).sum())
        predicted = logits.argmax(-1)
        hit = (predicted == actions).tolist()
        actual, pred, errors = actions.tolist(), predicted.tolist(), losses.tolist()
    groups = defaultdict(list)
    predictions = []
    cursor = 0
    for record in data:
        count = sum(not row["forced"] for row in record["steps"])
        end = cursor + count
        correct = sum(hit[cursor:end])
        groups[record["kind"]].append((sum(errors[cursor:end]) / count, correct, count))
        predictions.append(
            dict(
                uid=record["uid"],
                predicted=pred[cursor:end],
                actual=actual[cursor:end],
                correct=hit[cursor:end],
            )
        )
        cursor = end

    def summarize(values):
        n = len(values)
        return dict(
            ce=sum(loss for loss, _, _ in values) / n,
            top1=sum(h for _, h, _ in values) / sum(m for _, _, m in values),
            semantic_correctness=sum(h / m for _, h, m in values) / n,
            teacher_prefix_plan_match=sum(h == m for _, h, m in values) / n,
            semantic_rows=n,
            micro_rows=sum(m for _, _, m in values),
        )

    return dict(
        overall={**summarize([v for g in groups.values() for v in g]), "ce": ce},
        by_kind={key: summarize(group) for key, group in groups.items()},
        predictions=predictions,
    )


def configure_ledger(learner, stage):
    def before_step(_optimizer, _args, _kwargs):
        ops.reserve_step(stage, learner.updates + 1)

    learner.optimizer.register_step_pre_hook(before_step)


def checkpoint(prefix, learner, **fields):
    name = f"{prefix}/{learner.updates:03}_{uuid.uuid4().hex}.pkl.gz"
    digest = ops.save(name, learner.snapshot())
    return dict(payload=name, sha256=digest, update=learner.updates, **fields)


def cursor():
    folder = "d0/cursors"
    paths = sorted(p.name for p in (ops.PRIMARY / folder).glob("*.json"))
    if paths != sorted(p.name for p in (ops.BACKUP / folder).glob("*.json")):
        raise ValueError("D0 cursor replicas diverged")
    if not paths:
        return None
    receipt = ops.get(f"{folder}/{paths[-1]}")
    if paths != [f"{index:03}.json" for index in range(0, receipt["update"] + 1, 50)]:
        raise ValueError("D0 cursor sequence is inconsistent")
    return receipt


def qualify(data, check):
    model, digest = parent_model(0)
    identity = (ops.TASK, "D0_RECORD_QUALIFICATION", digest, ops.DATA_SHA)
    baseline = None
    receipts = []
    for variant in ("continuous", "partial", "boundary", "diagnostics_off"):
        learner = Learner(copy.deepcopy(model), identity)
        configure_ledger(learner, "qualification")
        recovery = None
        for index in range(2):
            check()
            batch = private_batch(data, 0, index)
            if variant == "partial" and index == 0:

                class InterruptFixture(Exception):
                    pass

                def interrupt(_learner):
                    raise InterruptFixture

                try:
                    learner.update(batch, check=check, interrupt=interrupt)
                except InterruptFixture:
                    recovery = checkpoint("qualification/d0/partial", learner)
                    learner = Learner(copy.deepcopy(model), identity)
                    learner.restore(ops.load(recovery["payload"], recovery["sha256"]))
                    configure_ledger(learner, "qualification")
                else:
                    raise ValueError("Partial fixture failed to interrupt before optimizer")
            learner.update(batch, check=check)
            if variant != "diagnostics_off":
                diagnose(learner, data)
            if variant == "boundary" and index == 0:
                recovery = checkpoint("qualification/d0/boundary", learner)
                learner = Learner(copy.deepcopy(model), identity)
                learner.restore(ops.load(recovery["payload"], recovery["sha256"]))
                configure_ledger(learner, "qualification")
        end = learner.snapshot()
        if baseline is None:
            baseline = end
        else:
            equal(baseline, end)
        receipts.append(dict(variant=variant, updates=2, recovery=recovery))
    ops.put(
        "qualification/d0_recording.json",
        dict(
            status="PASS",
            fixtures=receipts,
            data_sha256=ops.DATA_SHA,
            freeze_sha256=ops.authority_sha("freeze"),
        ),
    )


def update_observed(learner, batch, check):
    before = [param.detach().clone() for param in learner.parameters]
    record = learner.update(batch, check=check)
    with torch.no_grad():
        squares = [
            (new - old).square().sum() for new, old in zip(learner.parameters, before, strict=True)
        ]
        changes = {
            "encoder": float(torch.stack(squares[:-2]).sum().sqrt()),
            "policy": float(torch.stack(squares[-2:]).sum().sqrt()),
        }
    return record | {
        "uids": [row["uid"] for row in batch],
        "changes_l2": changes,
        "clip_coefficient": min(1.0, 0.5 / (record["norm"] + 1e-6)),
        "actual_reservation_count": len(ops.reservations()),
    }


def run(start, data, check):
    gate = ops.get("qualification/d0_recording.json")
    if (
        gate["status"] != "PASS"
        or gate["freeze_sha256"] != ops.authority_sha("freeze")
        or gate["data_sha256"] != ops.DATA_SHA
    ):
        raise ValueError("D0 recording and restore qualification required")
    model, digest = parent_model(0)
    learner = Learner(model, (ops.TASK, "D0", digest, ops.DATA_SHA))
    receipt = cursor()
    if receipt is not None:
        learner.restore(ops.load(receipt["payload"], receipt["sha256"]))
        if learner.updates != receipt["update"] or learner.pending is not None:
            raise ValueError("Invalid D0 committed cursor")
    if learner.updates < start or learner.updates >= start + 50:
        raise ValueError("D0 worker block does not match committed cursor")
    configure_ledger(learner, "d0")
    batch_table = ops.get("d0/batches.json")["uids"]

    def publish(observation=None):
        return ops.put(
            f"d0/cursors/{learner.updates:03}.json",
            checkpoint("d0/snapshots", learner, observation=observation, data_sha256=ops.DATA_SHA),
        )

    if receipt is None:
        observation = diagnose(learner, data)
        ops.put("d0/metrics/000.json", observation)
        publish(observation["overall"])
    try:
        while learner.updates < start + 50:
            check()
            index = learner.updates
            batch = private_batch(data, 0, index)
            if [row["uid"] for row in batch] != batch_table[index]:
                raise ValueError("D0 frozen batch mismatch")
            record = update_observed(learner, batch, check)
            ops.put(
                f"d0/steps/{record['update']:03}_{record['actual_reservation_count']:03}.json",
                record,
            )
            if learner.updates % 10 == 0:
                observation = diagnose(learner, data)
                ops.put(f"d0/metrics/{learner.updates:03}.json", observation)
        publish(observation["overall"])
    except BaseException as error:
        receipt = checkpoint("d0/failures", learner, error=repr(error))
        ops.put(f"d0/failures/{uuid.uuid4().hex}.json", receipt)
        raise
    if learner.updates == 300:
        final = observation["overall"]
        old = ops.old_read("qualification/overfit.json")["metrics"]
        reproduced = all(
            math.isclose(final[k], old[k], rel_tol=1e-5, abs_tol=1e-5) for k in ("ce", "top1")
        )
        ops.put(
            "d0/result.json",
            dict(
                status="REPRODUCED" if reproduced else "REPRODUCTION_DIFFERENCE",
                fit="FIT_TARGET_MET"
                if final["ce"] <= 0.1 and final["top1"] >= 0.95
                else "FIT_TARGET_NOT_MET",
                update=300,
                metrics=final,
                old_metrics=old,
                actual_reservations=len(ops.reservations()),
                cursor=cursor(),
            ),
        )


def checked_data():
    data = dataset()
    identity = audit(data)
    name = "d0/data_audit.json"
    if (ops.PRIMARY / name).exists():
        if ops.get(name)["data_sha256"] != identity["data_sha256"]:
            raise ValueError("D0 data changed")
    else:
        ops.put(name, identity)
        ops.put(
            "d0/batches.json",
            dict(
                data_sha256=ops.DATA_SHA,
                uids=[
                    [row["uid"] for row in private_batch(data, 0, index)] for index in range(300)
                ],
            ),
        )
    if identity["collisions"]:
        raise ValueError("Effective input collisions require provenance adjudication")
    return data
