"""Complete remaining G0 in original budgets; no G1 dispatch in this controller."""

# ruff: noqa: E402 -- standalone controller bootstrap.
from __future__ import annotations

import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiment_ops.core import checked, read
from experiment_ops.native import controller_lock, register

from puerto_rico.core.actions import SubmitColonistAllocation, SubmitStoragePlan
from puerto_rico.core.enums import Good
from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from scripts import e6_student_rev02_monitor as monitor
from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_data import labels


def inherit_parity(attempt):
    name = f"qualification/parity_complete_attempt{attempt:02}.json"
    result = ops.get(name)
    if result["status"] != "PASS" or result["completed_games"] != 32 or result["units"] != 16:
        raise ValueError("independent parity not complete")
    digest = result["freeze_sha256"]
    path = ops.BACKUP / f"control/freeze_versions/{digest}.json"
    checked(path, digest)
    # New isolated G0 modules may be added after parity. Every previously
    # frozen source must still be byte-identical; altered query/codec forbids reuse.
    for row in read(path)["files"]:
        checked(ROOT / row["path"], row["sha256"])
    return name, result


def invoke(command, index=None, seconds=300, tag=None):
    if time.time() + seconds + 240 >= ops.cutoff("07:30"):
        raise TimeoutError("G0 minimum unit cannot fit its protected boundary")
    args = [str(ops.PYTHON), "-m", "scripts.e6_student_qualification", command]
    if index is not None:
        args.append(str(index))
    suffix = tag or command + ("" if index is None else f"_{index:02}")
    result = monitor.run(
        args, ops.CONTROL / ("g0_outer_" + suffix), ops.cutoff("07:30"), seconds + 120
    )
    if result["exit_code"] != 0:
        raise RuntimeError(
            "G0 worker failed: " + json.dumps(dict(command=command, index=index, entry=result))
        )


def resume_plan(paths):
    slots = [
        ("teacher_micro", "colonist_allocation"),
        ("teacher_micro", "storage_plan"),
        ("student_micro", "colonist_allocation"),
        ("student_micro", "storage_plan"),
        ("after_action", None),
        ("after_action", None),
        ("after_resolve", None),
        ("after_resolve", None),
    ]
    options = []
    for path in paths:
        payload = ops.load(path["payload"], path["sha256"])
        for cp in path["checkpoints"]:
            options.append(
                dict(
                    **cp,
                    reference_payload=path["payload"],
                    reference_sha256=path["sha256"],
                    spec=payload["game"]["spec"],
                )
            )
    options.sort(key=lambda r: hashlib.sha256(r["payload"].encode()).hexdigest())

    def choose(i, used, result):
        if i == len(slots):
            return result
        site, kind = slots[i]
        for row in options:
            if (
                row["site"] != site
                or kind is not None
                and row["kind"] != kind
                or row["index"] in used
            ):
                continue
            found = choose(i + 1, used | {row["index"]}, result + [row])
            if found is not None:
                return found
        return None

    selected = choose(0, set(), [])
    if selected is None:
        raise ValueError("G0 genuine nonzero-cursor recovery coverage incomplete")
    ops.put(
        "qualification/resume_plan.json",
        dict(paths=selected, selection="fixed sites, SHA order, distinct games"),
    )


def micro_plan(env, action):
    if isinstance(action, SubmitColonistAllocation):
        placements = dict(action.placements)
        return [
            ActionCodec.mayor_set_base
            + i * ActionCodec.mayor_value_range
            + placements.get(target, 0)
            for i, (target, _) in enumerate(env.state.pending_decision.context["targets"])
        ] + [ActionCodec.mayor_confirm_id]
    if isinstance(action, SubmitStoragePlan):
        kept = dict(action.goods_by_type)
        return [
            ActionCodec.storage_set_base + i * ActionCodec.storage_value_range + kept.get(good, 0)
            for i, good in enumerate(Good)
        ] + [ActionCodec.storage_confirm_id]
    return [ActionCodec.encode(action)]


def coverage(parity, students):
    """Deterministic replay is diagnostic work, not additional sampled games."""
    counts = Counter()
    games = defaultdict(set)
    all_kinds = Counter()
    for row in students:
        value = ops.load(row["payload"], row["sha256"])
        for record in value["candidates"]:
            all_kinds[record["kind"]] += 1
            if record["nonforced"]:
                counts[record["kind"]] += 1
                games[record["kind"]].add("student/" + str(row["index"]))
    for row in parity["receipts"]:
        artifact = row["receipt"].removesuffix(".json") + ".pkl.gz"
        value = ops.load(artifact, row["sha256"])
        game = value["transactional"]
        env = PuertoRicoEnv()
        env.reset(seed=game["spec"]["seed"])
        for sequence, payload in enumerate(game["actions"]):
            action = action_from_dict(payload)
            steps = micro_plan(env, action)
            if env.agent_selection == game["spec"]["seat"]:
                record = labels(
                    env,
                    dict(
                        uid=f"parity-replay/{row['index']}/{sequence}",
                        action=payload,
                        micro=[dict(action=i) for i in steps],
                    ),
                )
                all_kinds[record["kind"]] += 1
                if record["nonforced"]:
                    counts[record["kind"]] += 1
                    games[record["kind"]].add("parity/" + str(row["index"]))
            for item in steps:
                env.step(item)
            if action_to_dict(env._last_action) != payload:
                raise ValueError("coverage replay changed complete semantic plan")
        if state_hash(env.state) != game["state_hash"]:
            raise ValueError("coverage replay changed terminal state")
    required = (
        "choose_role",
        "choose_plantation_or_quarry",
        "colonist_allocation",
        "choose_building_or_pass",
        "choose_good_or_pass",
        "choose_shipment",
        "storage_plan",
    )
    result = {kind: dict(nonforced=counts[kind], games=len(games[kind])) for kind in required}
    missing = [kind for kind, row in result.items() if row["nonforced"] < 32 or row["games"] < 8]
    ops.put(
        "qualification/coverage.json",
        dict(
            status="PASS" if not missing else "INCOMPLETE",
            classes=result,
            all_kinds=dict(all_kinds),
            missing=missing,
            replay_is_diagnostic=True,
        ),
    )
    if missing:
        raise ValueError(
            "G0 coverage requires preregistered synthetic engineering fixtures: " + str(missing)
        )


def main(attempt):
    register(ops.CONTROL)
    with controller_lock(ops.CONTROL):
        ops.freeze_check()
        parity_name, parity = inherit_parity(attempt)
        from scripts.e6_student_entry_acceptance import qualify

        if not (ops.PRIMARY / "qualification/entry_safety.json").exists():
            qualify(parity)
        ops.put(
            "qualification/parity_inheritance.json",
            dict(
                status="PASS",
                source=parity_name,
                current_freeze_sha256=ops.authority_sha("freeze"),
                all_original_files_identical=True,
            ),
        )
        paths = []
        for i in range(24):
            name = f"qualification/student/attempt00/{i:02}.json"
            if not (ops.PRIMARY / name).exists():
                invoke("student", i)
            row = ops.get(name)
            if row["status"] != "PASS" or row["completed_games"] != 1:
                raise ValueError("preserved failed student path requires repair revision")
            paths.append(row)
            ops.put(
                "control/status.json",
                dict(
                    stage="G0_STUDENT",
                    completed=len(paths),
                    total=24,
                    dispatch_allowed=False,
                    formal_updates=0,
                    ppo_updates=0,
                ),
            )
            print(json.dumps(dict(stage="G0_STUDENT", completed=len(paths), last=row)), flush=True)
        ops.put(
            "qualification/student_complete.json",
            dict(status="PASS", paths=paths, completed_games=24),
        )
        coverage(parity, paths)
        resume_plan(paths)
        for i in range(8):
            name = f"qualification/resume/{i:02}.json"
            if not (ops.PRIMARY / name).exists():
                invoke("resume", i)
            if ops.get(name)["status"] != "PASS":
                raise ValueError("cold recovery not qualified")
        invoke("probes")
        for i in range(6):
            name = f"qualification/updates/{i}.json"
            if not (ops.PRIMARY / name).exists():
                invoke("updates", i, 600)
            if ops.get(name)["status"] != "PASS":
                raise ValueError("supervised recovery not qualified")
        invoke("overfit", seconds=600)
        # Safety/fixture/entry acceptance is a distinct prerequisite, never
        # inferred from the computational receipts above.
        safety = ops.get("qualification/entry_safety.json")
        if safety["status"] != "PASS":
            raise ValueError("actual entry safety not qualified")
        ops.put(
            "qualification/G0_complete.json",
            dict(
                status="PASS",
                games=56,
                continuations=8,
                updates=348,
                parity=parity_name,
                source_freeze=ops.authority_sha("freeze"),
                no_formal_data_or_weights=True,
                ppo_updates=0,
            ),
        )
        ops.put(
            "control/status.json",
            dict(
                stage="G0_COMPLETE",
                dispatch_allowed=False,
                next_action="G1 implementation/entry admission; no automatic imitation",
                formal_updates=0,
            ),
        )


if __name__ == "__main__":
    main(int(sys.argv[1]))
