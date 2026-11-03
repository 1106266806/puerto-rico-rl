"""Single-owner conditional learning schedule, full-budget gates and native jobs."""

# ruff: noqa: E402
from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import sha
from experiment_ops.native import controller_lock, register

from scripts import p2_diag_monitor, p2_native
from scripts import role_confirm_runtime as confirm
from scripts import role_learn_ops as ops


class DispatchWindowClosed(RuntimeError):
    """The next bounded unit and its recovery no longer fit before compute cutoff."""


def prepare() -> None:
    from scripts.role_window_control import actual_context

    actual = actual_context()
    result = confirm.get("analysis/summary.json")
    if result["status"] != "COMPLETE" or result["independent_full_audit"]["status"] != "PASS":
        raise ValueError("confirmation not fully audited")
    gate = result["learning_gate"]
    arms = ["P"] + [a for a in ("R", "J") if gate[a]]
    if len(arms) == 1:
        raise ValueError("no learning route admitted; preserve confirmation and stop learning")
    if ops.PRIMARY.exists() or ops.BACKUP.exists() or time.time() >= confirm.cutoff("07:00"):
        raise ValueError("learning identity used or preparation cutoff")
    for base in (ops.PRIMARY, ops.BACKUP, ops.CONTROL):
        base.mkdir(parents=True, exist_ok=False)
    parent = confirm.manifest()
    conditions = ["mother"] + [f"{a}_s{s}_bc" for a in arms if a != "P" for s in range(3)]
    conditions += [f"{a}_s{s}_ppo" for a in arms for s in range(3)]
    expected_games = len(conditions) * 3 * 192 + 192
    if expected_games != (9408 if len(arms) == 3 else 5952):
        raise ValueError("evaluation condition matrix changed")
    ops.put(
        "control/manifest.json",
        dict(
            task=ops.ID,
            window=ops.WINDOW,
            actual_context=actual,
            thread=parent["thread"],
            source=parent["source"],
            experts=parent["experts"],
            expert_backup=parent["expert_backup"],
            parent_confirmation=confirm.ID,
            confirmation_sha256=sha(confirm.PRIMARY / "analysis/summary.json"),
            gate=gate,
            arms=arms,
            seeds=3,
            conditions=conditions,
            modes=ops.MODES,
            demonstration_games=dict(train=512, validation=128),
            bc_updates=2000,
            ppo_updates=128,
            learner_samples_per_update=2048,
            evaluation_games=expected_games,
            bootstrap_repetitions=10000,
            source_optimizer_inherited=False,
            bc_in_ppo=False,
            primary=str(ops.PRIMARY),
            backup=str(ops.BACKUP),
            control=str(ops.CONTROL),
            authorization_sha256=parent["authorization_sha256"],
            window_cutoffs=parent["window"],
        ),
    )
    # Repeated training-game seeds across four seats are intentional common scenarios.
    identities: dict[str, int] = {}
    for domain, count in (("train", 512), ("validation", 128), ("Q", 8)):
        for i in range(count):
            row = ops.data_spec(domain, i)
            identities[f"demo/{domain}/game_group/{row['episode'] // 4}"] = row["seed"]
    for s in range(3):
        identities[f"optimizer/{s}"] = ops.run_seed(s)
        identities[f"bc/{s}"] = ops.seed("bc", s)
        for engine in ("random", "numpy", "torch"):
            identities[f"bc/{s}/{engine}"] = ops.seed("bc", s, engine)
    identities["Q/bc/sampler"] = ops.seed("Q", "bc", 0)
    for engine in ("random", "numpy", "torch"):
        identities[f"Q/bc/{engine}"] = ops.seed("Q", "bc", 0, engine)
    for arm in arms:
        identities[f"Q/ppo/{arm}"] = ops.seed("Q", "ppo", arm)
    for table in confirm.TABLES:
        for i in range(32):
            identities[f"eval/game/{table}/{i}"] = ops.evaluation_spec(table, i)["seed"]
            identities[f"eval/focal/{table}/{i}"] = ops.seed("evaluation", "focal", table, i)
            if i < 4:
                identities[f"Q/eval/game/{table}/{i}"] = ops.seed(
                    "Q", "evaluation", "game", table, i
                )
                identities[f"Q/eval/focal/{table}/{i}"] = ops.seed(
                    "Q/evaluation", "focal", table, i
                )
    identities["bootstrap"] = ops.seed("bootstrap")
    if len(identities.values()) != len(set(identities.values())):
        raise ValueError("independent learning RNG labels collide")
    ops.put(
        "control/seeds.json",
        dict(
            identities=identities,
            shared_four_seat_game_seeds=True,
            sampler_rule="SHA256 compact JSON [task,10100000,*labels] first4bytes big-endian 31bit",
        ),
    )
    ops.put("control/inherited_history.json", confirm.get("control/inherited_history.json"))
    confirm.put(
        "control/learning_handoff.json",
        dict(
            task=ops.ID,
            primary=str(ops.PRIMARY),
            manifest_sha256=sha(ops.PRIMARY / "control/manifest.json"),
            window=ops.WINDOW,
        ),
    )
    print("LEARNING PREPARED", arms, expected_games, flush=True)


def freeze() -> None:
    from scripts.role_window_control import actual_context

    actual_context()
    original = confirm.get(os.environ.get("ROLE_CONFIRM_FREEZE", "control/freeze01.json"))
    names = set(original["files"])
    names.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "scripts").glob("role_learn_*.py"))
    names.add("tests/training/test_role_learn_components.py")
    names.add("tests/training/test_role_learn_night.py")
    names.update(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "tests/training").glob("test_role_learn_*.py")
    )
    if ops.REVISION:
        names.add("prompts/prompt159_ROLE_ECONOMY_LEARNING_CONTINUATION.md")
        names.add("prompts/prompt160_ROLE_ECONOMY_ACTIVE_SUPERVISION_START.md")
    tracked = set(confirm.git("ls-files").splitlines())
    if (
        not names <= tracked
        or subprocess.run(
            ["git", "diff", "HEAD", "--quiet", "--", *sorted(names)], cwd=ROOT
        ).returncode
    ):
        raise ValueError("learning dependencies not committed")
    ops.put(
        os.environ.get("ROLE_LEARN_FREEZE", "control/freeze01.json"),
        dict(
            task=ops.ID,
            window=ops.WINDOW,
            commit=confirm.git("rev-parse", "HEAD"),
            files={n: sha(ROOT / n) for n in sorted(names)},
            inputs={
                n: sha(ops.PRIMARY / n)
                for n in (
                    "control/manifest.json",
                    "control/seeds.json",
                    "control/component_acceptance.json",
                    "control/preproduction_history.json",
                    *(
                        [
                            "control/continuation.json",
                            "control/qualification.json",
                            "control/continuation_engineering_history.json",
                            "control/active_supervision_start.json",
                            "control/active_start_acceptance.json",
                        ]
                        if ops.REVISION
                        else []
                    ),
                )
            },
        ),
    )
    print("LEARNING FROZEN", len(names), flush=True)


def dispatch(label: str, args: list[str], maximum: int = 300) -> float:
    ops.freeze_check()
    if time.time() + maximum + 120 >= confirm.cutoff("07:30"):
        raise DispatchWindowClosed("next bounded unit and recovery exceed compute cutoff")
    directory = ops.CONTROL / "commands" / (label + "_" + uuid.uuid4().hex[:8])
    begin = time.perf_counter()
    result = p2_native.run(
        [sys.executable, "-X", "utf8", *args],
        ROOT,
        directory,
        confirm.cutoff("07:30") - 120,
        maximum,
    )
    elapsed = time.perf_counter() - begin
    ops.put("control/commands/" + directory.name + ".json", dict(result=result, seconds=elapsed))
    if result["exit_code"] != 0:
        raise RuntimeError("learning command failed: " + str(directory))
    print(label, round(elapsed, 3), flush=True)
    return elapsed


def qualify() -> None:
    if (ops.PRIMARY / "control/qualification.json").exists():
        if ops.get("control/qualification.json")["status"] != "PASS":
            raise ValueError("qualification not passed")
        return
    m = ops.manifest()
    costs: dict[str, Any] = {"demo": [], "bc": {}, "ppo": {}, "evaluation": {}}
    for i in range(8):
        costs["demo"].append(
            dispatch(f"Qdemo_{i}", ["scripts/role_learn_work.py", "demo", "Q", str(i)])
        )
    dispatch("Qcompile", ["scripts/role_learn_work.py", "compile", "Q", "8"], 900)
    for arm in m["arms"]:
        if arm != "P":
            costs["bc"][arm] = {
                mode: dispatch(
                    f"Qbc_{arm}_{mode}", ["scripts/role_learn_qualify.py", "bc", arm, mode], 600
                )
                for mode in ("base", "stop", "resume")
            }
        costs["ppo"][arm] = {}
        for mode in (
            "base",
            "stop_collection",
            "resume_collection",
            "stop_optimization",
            "resume_optimization",
            "cold",
        ):
            elapsed = dispatch(
                f"Qppo_{arm}_{mode}", ["scripts/role_learn_qualify.py", "ppo", arm, mode], 600
            )
            costs["ppo"][arm][mode] = dict(
                seconds=elapsed, receipt=ops.get(f"qualification/ppo/{arm}/{mode}_receipt.json")
            )
    for mode in ops.MODES:
        costs["evaluation"][mode] = {}
        for table in confirm.TABLES:
            costs["evaluation"][mode][table] = dispatch(
                f"Qeval_{mode}_{table}", ["scripts/role_learn_work.py", "qual_eval", table, mode]
            )
    ops.put(
        "control/qualification.json",
        dict(
            status="PASS",
            costs=costs,
            real_cold_restore=True,
            model_weights_discarded=True,
            production_updates=0,
        ),
    )


def estimate_budget(final: bool = False) -> Any:
    existing = f"control/budgets/{'full_dataset' if final else 'initial'}.json"
    if (ops.PRIMARY / existing).exists():
        return ops.get(existing)
    m, q = ops.manifest(), ops.get("control/qualification.json")
    costs = q["costs"]
    bc_costs = []
    for a in m["arms"]:
        if a != "P":
            bc_costs.append(
                ops.get(f"qualification/bc/{a}/cost_receipt.json")["seconds"]
                if final
                else costs["bc"][a]["base"] * 10
            )
    bc_seconds = sum(bc_costs) * 20 * 3
    ppo_seconds = 0.0
    for a in m["arms"]:
        observed = costs["ppo"][a]["base"]
        units = observed["receipt"]["update_seconds"]
        overhead = max(0, observed["seconds"] - sum(units))
        ppo_seconds += (max(units) + overhead) * 128 * 3
    evaluation_seconds = sum(
        sum(costs["evaluation"][mode].values()) * 8 * len(m["conditions"]) for mode in ops.MODES
    )
    evaluation_seconds += sum(costs["evaluation"]["argmax"].values()) * 8
    demonstration_seconds = 0 if final else 640 * max(costs["demo"])
    raw = demonstration_seconds + bc_seconds + ppo_seconds + evaluation_seconds + 3600
    required = 1.5 * raw + 7200
    remaining = confirm.cutoff("07:30") - time.time()
    result = dict(
        advisory_only=True,
        would_fit_complete_matrix=required < remaining,
        final=final,
        required_seconds=required,
        available_seconds=remaining,
        raw_seconds=raw,
        components=dict(
            demonstration=demonstration_seconds,
            bc=bc_seconds,
            ppo=ppo_seconds,
            evaluation=evaluation_seconds,
            audit_and_validation=3600,
        ),
        at=time.time(),
    )
    ops.put(f"control/budgets/{'full_dataset' if final else 'initial'}.json", result)
    return result


def pipeline() -> None:
    if (ops.PRIMARY / "control/window_delivery_seal.json").exists():
        raise ValueError("sealed execution cannot restart; use authorized continuation")
    m = ops.manifest()
    qualify()
    estimate_budget()
    for domain, count in (("train", 512), ("validation", 128)):
        for i in range(count):
            path = f"data/{domain}/receipts/{i:04}.json"
            if (ops.PRIMARY / path).exists():
                row = ops.get(path)
                ops.load_bundle(row["payload"], row["sha256"])
            else:
                dispatch(
                    f"demo_{domain}_{i}", ["scripts/role_learn_work.py", "demo", domain, str(i)]
                )
        if not (ops.PRIMARY / f"data/{domain}/index.json").exists():
            dispatch(
                "compile_" + domain,
                ["scripts/role_learn_work.py", "compile", domain, str(count)],
                900,
            )
    for arm in m["arms"]:
        if arm != "P":
            if not (ops.PRIMARY / f"qualification/bc/{arm}/cost_receipt.json").exists():
                dispatch("BCcost_" + arm, ["scripts/role_learn_qualify.py", "bc", arm, "cost"], 600)
    estimate_budget(final=True)
    for seed_index in range(3):
        for chunk in range(20):
            for arm in m["arms"]:
                if arm != "P":
                    receipt = ops.receipt(f"{arm}/s{seed_index}", "bc", 100 * (chunk + 1))
                    if (ops.PRIMARY / receipt).exists():
                        ops.get(receipt)
                    else:
                        dispatch(
                            f"BC_{arm}_{seed_index}_{chunk}",
                            ["scripts/role_learn_work.py", "bc", arm, str(seed_index)],
                            600,
                        )
        for arm in m["arms"]:
            if arm != "P":
                if not (ops.PRIMARY / f"validation/{arm}_s{seed_index}.json").exists():
                    dispatch(
                        f"validation_{arm}_{seed_index}",
                        ["scripts/role_learn_work.py", "validate_bc", arm, str(seed_index)],
                        900,
                    )
    for seed_index in range(3):
        for update in range(128):
            for arm in m["arms"]:
                receipt = ops.receipt(f"{arm}/s{seed_index}", "ppo", update + 1)
                if (ops.PRIMARY / receipt).exists():
                    ops.get(receipt)
                else:
                    dispatch(
                        f"PPO_{arm}_{seed_index}_{update}",
                        ["scripts/role_learn_work.py", "ppo", arm, str(seed_index)],
                        600,
                    )
    for begin in range(0, 32, 4):
        for table in confirm.TABLES:
            for mode in ops.MODES:
                for condition in m["conditions"]:
                    dispatch(
                        f"eval_{condition}_{mode}_{table}_{begin}",
                        [
                            "scripts/role_learn_work.py",
                            "evalblock",
                            condition,
                            mode,
                            table,
                            str(begin),
                        ],
                    )
            dispatch(
                f"eval_Strategic_{table}_{begin}",
                [
                    "scripts/role_learn_work.py",
                    "evalblock",
                    "Strategic",
                    "argmax",
                    table,
                    str(begin),
                ],
            )
    for arm in m["arms"]:
        for seed_index in range(3):
            dispatch(
                f"cold_endpoint_{arm}_{seed_index}",
                ["scripts/role_learn_work.py", "cold_endpoint", arm, str(seed_index)],
                600,
            )
    dispatch("analysis", ["scripts/role_learn_analysis.py"], 900)
    ops.put("control/status.json", dict(status="COMPLETE", at=time.time(), promotion=False))


def controller() -> None:
    register(ops.CONTROL)
    with controller_lock(ops.CONTROL):
        try:
            pipeline()
        except DispatchWindowClosed as error:
            ops.put(
                "control/status.json",
                dict(
                    status="PARTIAL_TIME_LIMIT",
                    reason=str(error),
                    scientific_complete=False,
                    automatic_scale_reduction=False,
                    at=time.time(),
                ),
            )
            return
        except BaseException as error:
            ops.put(
                "control/failures/" + uuid.uuid4().hex + ".json",
                dict(error=repr(error), at=time.time()),
            )
            raise


def outer(phase: str = "run") -> None:
    result = p2_diag_monitor.run(  # type: ignore[no-untyped-call]
        [sys.executable, "scripts/role_learn_control.py", phase],
        ops.CONTROL / ("outer_" + uuid.uuid4().hex[:8]),
        confirm.cutoff("07:30"),
        confirm.cutoff("07:30") - time.time(),
    )
    ops.put("control/outer/" + uuid.uuid4().hex + ".json", result)
    if result["exit_code"] != 0:
        raise RuntimeError("learning outer failed")


if __name__ == "__main__":
    dict(prepare=prepare, freeze=freeze, qualify=qualify, run=controller, outer=outer)[
        sys.argv[1]
    ]()
