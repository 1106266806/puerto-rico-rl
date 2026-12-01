"""Bounded N07 training and independent DEV dispatch with paired generation receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import defaultdict, deque
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import psutil  # noqa: E402
from experiment_ops.core import checked, copy_verified, publish, read, sha  # noqa: E402
from experiment_ops.native import controller_lock, run  # noqa: E402

import n03_builder_operator as resources  # noqa: E402
import n04_builder_operator as mirrored  # noqa: E402
import n06_role_router_operator as n06  # noqa: E402
import n07_es as es  # noqa: E402

PROTOCOL = es.PROTOCOL
STUDY = resources.SHARED / "n07"
OPERATOR = STUDY / "operator"
ID = "FINAL_PROJECT_20261214_N07_PUBLIC_POLICY_SEARCH"
ROOTS = (Path("D:/PuertoRicoArtifacts") / ID, Path("F:/puertorico/PuertoRicoArtifactBackup") / ID)
AUDIT = "n07-seed-audit.json"
AUDIT_SHA = "b7e8e40df9115c1b711cb95a9c1514f149d6e7a15acd43add52a6ef8d50631b3"
DIRECTIONS_SHA = "86679c35098da3b0bfcfdc831f6e166c80ea35d60c7cdac46bfcf1a2f118a8bd"
PROMPT = "prompts/prompt208_N07_PUBLIC_POLICY_SEARCH_DEV.md"
RUNNER = "scripts/n07_policy_games.py"
FILES = (
    "scripts/n07_policy_operator.py",
    RUNNER,
    "scripts/n07_public_policy.py",
    "scripts/n07_es.py",
    "scripts/n07_policy_summary.py",
    "scripts/n06_role_router_games.py",
    "scripts/n05_role_economy_policy.py",
    "scripts/n03_builder_gate.py",
    "scripts/n03_builder_once.py",
    "scripts/final_night01_dev.py",
    PROMPT,
)
N06_SUMMARY = "evidence/n06-role-router-summary.json"
N06_EXIT = "evidence/native-exit.json"
S0M_SHA = "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639"
CUTOFF = resources.CUTOFF
QUAL_SECONDS = 420
UNIT_SECONDS = 215
DEV_TABLES = ("T_X", "T_S", "T_E6", "T_E")
DEV_BASE_ARMS = ("A", "M", "E0", "E1", "E2")
TRAIN_COORDS = tuple((table, i) for i in range(3) for table in ("T_X", "T_S"))

TrainUnit = tuple[int, int, str, int]
DevUnit = tuple[str, int]


def paired_publish(filename: str, value: dict[str, Any]) -> str:
    shared = STUDY / filename
    publish(shared, value)
    for root in ROOTS:
        copy_verified(shared, root / "evidence" / filename)
    return sha(shared)


def freeze(commit: str) -> dict[str, Any]:
    git = resources.git
    if git("rev-parse", "HEAD") != commit or git("branch", "--show-current") != (
        "codex/final-n07-public-policy-search"
    ):
        raise ValueError("N07 requires the exact isolated local development commit")
    tests = tuple(git("ls-files", "--", "tests/*n07*").splitlines())
    if not tests:
        raise ValueError("N07 requires the committed public feature and generation tests")
    sources = (*FILES, *tests)
    for name in sources:
        git("cat-file", "-e", f"{commit}:{name}")
    if git("status", "--porcelain", "--", "scripts", "src", "experiment_ops", PROMPT, *tests):
        raise ValueError("N07 execution source differs from the current local commit")
    for root in (resources.SHARED, *(path / "evidence" for path in ROOTS)):
        checked(root / AUDIT, AUDIT_SHA)
    audit = read(resources.SHARED / AUDIT)
    encoded_dirs = json.dumps(es.DIRECTIONS, separators=(",", ":")).encode("ascii")
    if (
        audit.get("status") != "PASS"
        or audit["directions"]["sha256"] != DIRECTIONS_SHA
        or hashlib.sha256(encoded_dirs).hexdigest() != DIRECTIONS_SHA
    ):
        raise ValueError("N07 search directions differ from the independently registered sequence")
    record = {
        "schema": 1,
        "status": "PASS",
        "study": ID,
        "protocol": PROTOCOL,
        "source_commit": commit,
        "sources": {name: sha(ROOT / name) for name in sources},
        "seed_audit_sha256": AUDIT_SHA,
        "direction_sha256": DIRECTIONS_SHA,
        "s0m_checkpoint_sha256": S0M_SHA,
        "roots": [str(root) for root in ROOTS],
        "compute_stop": "2026-12-02T07:30:00+08:00",
        "compute_end": CUTOFF,
        "hard_end": datetime.fromisoformat("2026-12-02T08:00:00+08:00").timestamp(),
        "budget": {
            "train_games": 2880,
            "generations": 24,
            "train_blocks": 144,
            "dev_blocks": 128,
            "dev_games": [2560, 3072],
        },
        "storage": {"encoding": "gzip", "mtime": 0, "compresslevel": 2},
        "resource_admission": {
            "base_gib": 9,
            "per_new_worker_gib": 1,
            "running_floor_gib": 6,
            "concurrent_n06_extra_gib": 1,
            "concurrent_n06_max_workers": 2,
        },
        "qualification_seconds": QUAL_SECONDS,
        "maximum_unit_seconds": UNIT_SECONDS,
    }
    print(
        "FROZEN",
        STUDY / "execution-manifest.json",
        paired_publish("execution-manifest.json", record),
        flush=True,
    )
    return record


def note(message: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    text = f"{stamp} N07 {message}"
    print(text, flush=True)
    with (resources.SHARED / "handoff.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n- {text}\n")


def upstream_closed() -> bool:
    return all((root / N06_EXIT).is_file() for root in n06.ROOTS)


def new_workers() -> int:
    available = resources.safe_new_workers()
    return available if upstream_closed() else max(0, available - 1)


def can_start(seconds: int = UNIT_SECONDS) -> bool:
    return not (OPERATOR / "STOP").exists() and time.time() + seconds + 10 < CUTOFF


def process_slots(active: int, peak: int) -> int:
    eligible_for_four = 0 < peak <= resources.RESERVE_GIB * resources.GIB - resources.WRAPPER_BYTES
    limit = (4 if eligible_for_four else 3) if upstream_closed() else 2
    return max(0, min(limit - active, new_workers()))


def run_unit(
    action: str, args: list[str], scope: Path, seconds: int, manifest: dict[str, Any]
) -> dict[str, Any]:
    script = checked(ROOT / RUNNER, manifest["sources"][RUNNER])
    argv = [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        str(script),
        action,
        *args,
        "--unit-seconds",
        str(seconds),
    ]
    return run(argv, ROOT, OPERATOR / scope, CUTOFF, seconds)


def qualified(manifest: dict[str, Any]) -> str:
    receipt, fingerprint = mirrored.verified_copy_pair(ROOTS, "evidence/qualification.json")
    if (
        receipt.get("status") != "PASS"
        or receipt.get("protocol") != PROTOCOL
        or receipt.get("source_commit") != manifest["source_commit"]
        or receipt.get("execution_manifest_sha256") != sha(STUDY / "execution-manifest.json")
    ):
        raise ValueError(
            "N07 independent zero-vector qualification differs from this frozen source"
        )
    return fingerprint


def qualification(manifest: dict[str, Any]) -> None:
    with controller_lock(OPERATOR):
        if not all((root / "evidence/qualification.json").is_file() for root in ROOTS):
            paused = False
            while new_workers() == 0:
                if not can_start(QUAL_SECONDS):
                    raise SystemExit("N07 has no resource-qualified engineering slot before cutoff")
                if not paused:
                    note("资格等待现行磁盘和内存入场线，优先给在途 N06 留余量。")
                    paused = True
                time.sleep(15)
            result = run_unit("qualify", [], Path("qualification"), QUAL_SECONDS, manifest)
            if result["exit_code"] != 0:
                raise ValueError(f"N07 qualification failed: {result}")
            note(f"工程资格原生关闭记录 {result['directory']}。")
        note(f"零向量与原策略真实整局资格 SHA256={qualified(manifest)}。")


def path_names(unit: TrainUnit | DevUnit) -> tuple[str, str]:
    if len(unit) == 4:
        replica, generation, table, index = unit
        stem = f"train/r{replica}/g{generation}/{table}/seed{index:02d}"
    else:
        table, index = unit
        stem = f"dev/{table}/seed{index:02d}"
    return f"{stem}.json.gz", f"evidence/blocks/{stem}.json"


def durable(unit: TrainUnit | DevUnit) -> bool:
    return all((root / name).is_file() for root in ROOTS for name in path_names(unit))


def admit_log(domain: str, active: int, batch: list[TrainUnit] | list[DevUnit]) -> None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    publish(
        OPERATOR / f"{domain}-dispatch" / f"{stamp}.json",
        {
            "units": batch,
            "already_active": active,
            "N06_active": not upstream_closed(),
            "available_bytes": psutil.virtual_memory().available,
        },
    )


def execute_train(unit: TrainUnit, manifest: dict[str, Any]) -> dict[str, Any]:
    replica, generation, table, index = unit
    args = [
        "--replica",
        str(replica),
        "--generation",
        str(generation),
        "--table",
        table,
        "--seed-index",
        str(index),
    ]
    scope = Path("train-units") / f"r{replica}-g{generation}-{table}-{index:02d}"
    return run_unit("train-block", args, scope, UNIT_SECONDS, manifest)


def run_training(manifest: dict[str, Any]) -> None:
    from n07_policy_games import load_context, read_train_block, training_rows

    qualified(manifest)
    context = load_context(require_dev=False)
    source = manifest["source_commit"]
    active: dict[Future[dict[str, Any]], TrainUnit] = {}
    attempts: dict[TrainUnit, int] = defaultdict(int)
    generation = {r: 0 for r in range(3)}
    queues = {r: deque() for r in range(3)}
    stopped: set[int] = set()
    failures = []
    peak = 0

    def open_generation(replica: int) -> None:
        while generation[replica] < 8:
            g = generation[replica]
            receipt = es.receipt_path(replica, g)
            if all((root / receipt).is_file() for root in ROOTS):
                es.read_receipt(ROOTS, replica, g)
            else:
                planned = es.write_plan(ROOTS, replica, g, es.generation_seeds(replica, g), source)
                for table, index in TRAIN_COORDS:
                    unit = (replica, g, table, index)
                    if durable(unit):
                        read_train_block(*unit, replay=False, context=context)
                    else:
                        queues[replica].append(unit)
                if queues[replica]:
                    note(
                        f"复本 {replica} 第 {g} 代已冻结，计划 {es.plan_sha256(planned)}，"
                        f"待跑 {len(queues[replica])}/6 块。"
                    )
                    return
                rows = training_rows(replica, g, context=context, replay=True)
                result = es.finish_generation(ROOTS, replica, g, rows)
                note(
                    f"复本 {replica} 第 {g} 代 120 局，胜出 {result['winner']}，"
                    f"收益差 {result['gain']}，更新={result['updated']}。"
                )
            generation[replica] += 1

    with controller_lock(OPERATOR), ThreadPoolExecutor(max_workers=4) as pool:
        for r in generation:
            open_generation(r)
        order = deque(range(3))
        while active or (any(queues.values()) and can_start()):
            if can_start():
                slots = process_slots(len(active), peak)
                batch = []
                while len(batch) < slots and any(queues.values()):
                    r = order[0]
                    order.rotate(-1)
                    if queues[r]:
                        batch.append(queues[r].popleft())
                if batch:
                    admit_log("train", len(active), batch)
                    for unit in batch:
                        attempts[unit] += 1
                        active[pool.submit(execute_train, unit, manifest)] = unit
            if not active:
                time.sleep(15)
                continue
            finished, _ = wait(active, timeout=15, return_when=FIRST_COMPLETED)
            for future in finished:
                unit = active.pop(future)
                r, g, table, index = unit
                try:
                    result = future.result()
                    if result["exit_code"] != 0:
                        raise RuntimeError(str(result))
                    saved = read_train_block(r, g, table, index, replay=False, context=context)
                    peak = max(peak, saved["resources"]["maximum"]["tree_rss"])
                    note(f"训练 {unit} 20 局双盘，原生已关闭 {result['directory']}。")
                except Exception as error:
                    note(f"训练 {unit} 有界退出 {error!r}。")
                    if attempts[unit] < 2 and can_start():
                        queues[r].append(unit)
                    else:
                        failures.append({"unit": unit, "error": repr(error)})
                        queues[r].clear()
                        stopped.add(r)
            active_replicas = {unit[0] for unit in active.values()}
            for r in generation:
                if generation[r] < 8 and not queues[r] and r not in stopped | active_replicas:
                    open_generation(r)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        publish(
            OPERATOR / f"train-result-{stamp}.json",
            {
                "completed_generations": generation,
                "unlaunched": queues_to_json(queues),
                "failures": failures,
                "peak_worker_tree_rss": peak,
            },
        )
        if failures or any(g != 8 for g in generation.values()):
            raise SystemExit("N07 saved partial training by exact generation and block identities")
        es.write_centers(ROOTS)
        digest = sha(ROOTS[1] / es.CENTERS_PATH)
        note(f"三复本 24 代、2,880 局训练完成，坐标中位中心 SHA256={digest}。")


def queues_to_json(queues: dict[int, deque[TrainUnit]]) -> dict[int, list[TrainUnit]]:
    return {replica: list(queue) for replica, queue in queues.items()}


def freeze_dev(manifest: dict[str, Any]) -> dict[str, Any]:
    centers = es.read_centers(ROOTS)
    if (
        centers["generation_count"] != 24
        or centers["game_count"] != 2880
        or centers["source_commit"] != manifest["source_commit"]
    ):
        raise ValueError("N07 DEV requires all three complete generation lineages")
    summary, summary_sha = mirrored.verified_copy_pair(n06.ROOTS, N06_SUMMARY)
    exit_proof, exit_sha = mirrored.verified_copy_pair(n06.ROOTS, N06_EXIT)
    if (
        summary.get("protocol") != n06.PROTOCOL
        or summary.get("games") != 3840
        or summary.get("quartets") != 960
        or summary.get("table_seed_blocks") != 240
        or exit_proof.get("status") != "PASS"
        or exit_proof.get("source_commit") != summary.get("source_commit")
        or exit_proof.get("survivors")
        or exit_proof.get("unknown")
    ):
        raise ValueError("N07 DEV waits for the complete verified N06 result and native exit")
    n06_manifest, n06_manifest_sha = mirrored.verified_copy_pair(
        n06.ROOTS, "evidence/execution-manifest.json"
    )
    selected = summary["selection"]["selected_candidate"]
    if (
        selected not in (None, "F", "L")
        or n06_manifest["source_commit"] != summary["source_commit"]
    ):
        raise ValueError("N06 selected candidate evidence differs")
    arm_vectors = {
        "A": ["0"] * 8,
        "M": centers["median"],
        **{f"E{i}": centers["centers"][f"r{i}"] for i in range(3)},
    }
    dev_plan = {
        "schema": 1,
        "status": "PASS",
        "protocol": PROTOCOL,
        "source_commit": manifest["source_commit"],
        "centers_sha256": sha(ROOTS[1] / es.CENTERS_PATH),
        "arms": list(DEV_BASE_ARMS) + (["H"] if selected is not None else []),
        "vectors": arm_vectors,
        "n06_summary_sha256": summary_sha,
        "n06_exit_sha256": exit_sha,
        "n06_selected_candidate": selected,
        "n06_execution_manifest_sha256": n06_manifest_sha,
        "n06_model_sha256": summary["router_model_sha256"],
        "n06_fixed_selection_sha256": summary["fixed_selection_sha256"],
    }
    digest = paired_publish("dev-plan.json", dev_plan)
    note(f"DEV 已冻结 {len(dev_plan['arms'])} 臂，现行参照 {selected or 'A'}，SHA256={digest}。")
    return dev_plan


def execute_dev(unit: DevUnit, manifest: dict[str, Any]) -> dict[str, Any]:
    table, index = unit
    return run_unit(
        "dev-block",
        ["--table", table, "--seed-index", str(index)],
        Path("dev-units") / f"{table}-{index:02d}",
        UNIT_SECONDS,
        manifest,
    )


def work_dev(
    manifest: dict[str, Any], context: Any, read_block: Callable[..., dict[str, Any]]
) -> None:
    pending: deque[DevUnit] = deque()
    for index in range(32):
        for table in DEV_TABLES:
            unit = (table, index)
            if durable(unit):
                read_block(*unit, replay=False, context=context)
            else:
                pending.append(unit)
    active: dict[Future[dict[str, Any]], DevUnit] = {}
    attempts: dict[DevUnit, int] = defaultdict(int)
    failures = []
    peak = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        while active or (pending and can_start()):
            if can_start():
                slots = min(len(pending), process_slots(len(active), peak))
                if slots:
                    batch = [pending.popleft() for _ in range(slots)]
                    admit_log("dev", len(active), batch)
                    for unit in batch:
                        attempts[unit] += 1
                        active[pool.submit(execute_dev, unit, manifest)] = unit
            if not active:
                time.sleep(15)
                continue
            ready, _ = wait(active, timeout=15, return_when=FIRST_COMPLETED)
            for future in ready:
                unit = active.pop(future)
                try:
                    result = future.result()
                    if result["exit_code"] != 0:
                        raise RuntimeError(str(result))
                    saved = read_block(*unit, replay=False, context=context)
                    peak = max(peak, saved["resources"]["maximum"]["tree_rss"])
                    note(f"DEV {unit} 双盘，原生已关闭 {result['directory']}。")
                except Exception as error:
                    note(f"DEV {unit} 有界退出 {error!r}。")
                    if attempts[unit] < 2 and can_start():
                        pending.append(unit)
                    else:
                        failures.append({"unit": unit, "error": repr(error)})
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        publish(
            OPERATOR / f"dev-result-{stamp}.json",
            {"unlaunched": list(pending), "failures": failures, "peak_worker_tree_rss": peak},
        )
    if failures or pending:
        raise SystemExit(
            "N07 retains only verified independent DEV blocks and exact resume identities"
        )


def run_dev(manifest: dict[str, Any]) -> None:
    from n07_policy_games import load_context, read_block

    qualified(manifest)
    with controller_lock(OPERATOR):
        freeze_dev(manifest)
        work_dev(manifest, load_context(require_dev=True), read_block)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "qualify", "train", "dev"))
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    manifest = freeze(args.source_commit)
    if args.action == "qualify":
        qualification(manifest)
    elif args.action == "train":
        run_training(manifest)
    elif args.action == "dev":
        run_dev(manifest)


if __name__ == "__main__":
    main()
