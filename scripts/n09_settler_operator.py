"""Admit N09 engineering and bounded paired DEV only after N07/N08 close."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import psutil  # noqa: E402
from experiment_ops.core import checked, copy_verified, publish, sha  # noqa: E402
from experiment_ops.native import controller_lock, run  # noqa: E402

import n03_builder_operator as resources  # noqa: E402
import n04_builder_operator as mirrored  # noqa: E402
import n07_policy_operator as n07  # noqa: E402
import n08_ensemble_operator as n08  # noqa: E402
import n08_ensemble_summary as n08_summary  # noqa: E402
import n09_incumbent as incumbent  # noqa: E402

PROTOCOL = incumbent.PROTOCOL
ROOTS = incumbent.ROOTS
STUDY = resources.SHARED / "n09"
OPERATOR = STUDY / "operator"
RUNNER = "scripts/n09_settler_games.py"
PROMPT = "prompts/prompt210_N09_SETTLER_CAPACITY_DEV.md"
AUDIT = "n09-seed-audit.json"
AUDIT_SHA = "4da61097587b89d0cdf1631f4c5d33977d42739c45001335b2bd0e462cf8e990"
TABLES = ("T_X", "T_S", "T_E", "T_E6")
CUTOFF = resources.CUTOFF
QUAL_SECONDS = 420
UNIT_SECONDS = 220
FILES = (
    RUNNER,
    "scripts/n09_settler_operator.py",
    "scripts/n09_settler_policy.py",
    "scripts/n09_settler_summary.py",
    "scripts/n09_incumbent.py",
    "scripts/n08_ensemble_games.py",
    "scripts/n08_ensemble_policy.py",
    "scripts/n08_incumbent.py",
    "scripts/n07_policy_games.py",
    "scripts/n07_public_policy.py",
    "scripts/n03_builder_once.py",
    PROMPT,
    "tests/training/test_n09_settler_policy.py",
)
Chunk = tuple[str, int, int]
Document = dict[str, Any]


def paired_publish(filename: str, record: Document) -> str:
    shared = STUDY / filename
    publish(shared, record)
    for root in ROOTS:
        copy_verified(shared, root / "evidence" / filename)
    return sha(shared)


def note(message: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    text = f"{stamp} N09 {message}"
    print(text, flush=True)
    with (resources.SHARED / "handoff.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n- {text}\n")


def chunk_plan() -> list[Chunk]:
    first = [(table, 0, 0) for table in TABLES]
    rest = [(table, i, min(i + 1, 47)) for i in range(1, 48, 2) for table in TABLES]
    return first + rest


def freeze(commit: str) -> Document:
    git = resources.git
    if git("rev-parse", "HEAD") != commit or git("branch", "--show-current") != (
        "codex/final-n09-settler-capacity"
    ):
        raise ValueError("N09 requires its exact isolated development commit")
    for path in FILES:
        git("cat-file", "-e", f"{commit}:{path}")
    if git("status", "--porcelain", "--", "scripts", "src", "experiment_ops", PROMPT, "tests"):
        raise ValueError("N09 execution scope differs from its local commit")
    for root in (resources.SHARED, *(root / "evidence" for root in ROOTS)):
        checked(root / AUDIT, AUDIT_SHA)
    manifest = {
        "schema": 1,
        "status": "PASS",
        "study": incumbent.STUDY_ID,
        "protocol": PROTOCOL,
        "source_commit": commit,
        "sources": {name: sha(ROOT / name) for name in FILES},
        "seed_audit_sha256": AUDIT_SHA,
        "roots": [str(root) for root in ROOTS],
        "checkpoint_sha256": n08.MODEL_SHA,
        "config_sha256": n08.CONFIG_SHA,
        "engine": "basic-4p-v2",
        "action_schema": 3,
        "observation_schema": 2,
        "teacher": False,
        "arms": ["A", "P"],
        "budget": {"dev_games": 1536, "dev_pairs": 768, "table_seed_blocks": 192},
        "chunk_plan": chunk_plan(),
        "storage": {"encoding": "gzip", "mtime": 0, "compresslevel": 2},
        "compute_end": CUTOFF,
        "hard_end": datetime.fromisoformat("2026-12-02T08:00:00+08:00").timestamp(),
        "bounded_seconds": {"qualification": QUAL_SECONDS, "unit": UNIT_SECONDS},
        "resource_admission": {"base_gib": 9, "new_worker_gib": 1, "running_floor_gib": 6},
        "upstream_priority_extra_gib": 2,
    }
    fingerprint = paired_publish("execution-manifest.json", manifest)
    print("FROZEN", STUDY / "execution-manifest.json", fingerprint, flush=True)
    return manifest


def can_start(seconds: int) -> bool:
    return not (OPERATOR / "STOP").exists() and time.time() + seconds + 10 < CUTOFF


def available_slots(active: int, peak: int, *, upstream_closed: bool) -> int:
    limit = 4 if 0 < peak <= resources.GIB - resources.WRAPPER_BYTES else 3
    extra = 0 if upstream_closed else 2
    return max(0, min((1 if extra else limit) - active, resources.safe_new_workers() - extra))


def run_unit(
    action: str, args: list[str], scope: Path, seconds: int, manifest: Document
) -> Document:
    code = checked(ROOT / RUNNER, manifest["sources"][RUNNER])
    command = [sys.executable, "-X", "utf8", "-B", str(code), action, *args]
    return run(command, ROOT, OPERATOR / scope, CUTOFF, seconds)


def qualified(manifest: Document) -> str:
    row, fingerprint = mirrored.verified_copy_pair(ROOTS, "evidence/qualification.json")
    if (
        row.get("status") != "PASS"
        or row.get("protocol") != PROTOCOL
        or row.get("source_commit") != manifest["source_commit"]
        or row.get("execution_manifest_sha256") != sha(STUDY / "execution-manifest.json")
        or row.get("real_games", 0) < 2
        or row.get("real_pairs", 0) < 1
        or not row.get("seed_provenance")
    ):
        raise ValueError("N09 qualification differs from the frozen paired engineering scope")
    return fingerprint


def upstream_exits_present() -> bool:
    return all((root / n08.NATIVE_EXIT).is_file() for root in (*n07.ROOTS, *n08.ROOTS))


def qualify(manifest: Document) -> None:
    with controller_lock(OPERATOR):
        if not all((root / "evidence/qualification.json").is_file() for root in ROOTS):
            paused = False
            while available_slots(0, 0, upstream_closed=upstream_exits_present()) == 0:
                if not can_start(QUAL_SECONDS):
                    raise SystemExit("N09 engineering stopped at the protected compute cutoff")
                if not paused:
                    note("工程资格等待冻结的内存或磁盘余量，N07/N08 优先。")
                    paused = True
                time.sleep(15)
            if not can_start(QUAL_SECONDS):
                raise SystemExit("N09 engineering stopped before issuing a new native job")
            result = run_unit(
                "qualify",
                ["--seconds", str(QUAL_SECONDS)],
                Path("qualification"),
                QUAL_SECONDS,
                manifest,
            )
            if result["exit_code"] != 0:
                raise ValueError(f"N09 qualification did not attest a full changed pair: {result}")
            note(f"工程原生退出 {result['directory']}。")
        note(f"真实整局资格双盘 SHA256={qualified(manifest)}。")


def production_ready() -> bool:
    if not upstream_exits_present() or not all(
        (root / path).is_file()
        for both_roots, path in (
            (n07.ROOTS, "evidence/n07-policy-summary.json"),
            (n08.ROOTS, n08.CORE_SUMMARY),
        )
        for root in both_roots
    ):
        return False
    core, _ = n08_summary.read_verified_core()
    return core["selection"]["core_candidate"] is None or all(
        (root / n08_summary.FINAL_PATH).is_file() for root in n08.ROOTS
    )


def production_admission(manifest: Document) -> Document:
    policy = incumbent.resolve_incumbent()
    selection_sha = paired_publish("incumbent-selection.json", policy)
    row = {
        "schema": 1,
        "status": "PASS",
        "protocol": PROTOCOL,
        "source_commit": manifest["source_commit"],
        "execution_manifest_sha256": sha(STUDY / "execution-manifest.json"),
        "qualification_sha256": qualified(manifest),
        "incumbent_selection_sha256": selection_sha,
        "selected_incumbent": policy["selected_incumbent"],
    }
    note(
        f"生产锁定 H={policy['selected_incumbent']}，身份 SHA256={selection_sha}，"
        f"准入 SHA256={paired_publish('production-admission.json', row)}。"
    )
    return row


def block_peak(table: str, index: int, manifest: Document, admission: Document) -> int | None:
    key = f"dev/{table}/seed{index:02d}"
    witness = f"evidence/blocks/{key}.json"
    payload = f"{key}.json.gz"
    if not all((root / name).is_file() for root in ROOTS for name in (witness, payload)):
        return None
    receipt, _ = mirrored.verified_copy_pair(ROOTS, witness)
    for root in ROOTS:
        packed = checked(root / payload, receipt["compressed_sha256"]).read_bytes()
        raw = gzip.decompress(packed)
        if hashlib.sha256(raw).hexdigest() != receipt["decompressed_sha256"]:
            raise ValueError(f"N09 original bytes differ: {root / payload}")
    row = json.loads(raw)
    if (
        row["source_commit"] != manifest["source_commit"]
        or row["protocol"] != PROTOCOL
        or row["incumbent_selection_sha256"] != admission["incumbent_selection_sha256"]
        or (row["table"], row["seed_index"], len(row["scenes"])) != (table, index, 4)
    ):
        raise ValueError(f"N09 block identity differs: {key}")
    return row["resources"]["maximum"]["tree_rss"]


def chunk_peak(item: Chunk, manifest: Document, admission: Document) -> int | None:
    table, first, last = item
    peaks = [block_peak(table, i, manifest, admission) for i in range(first, last + 1)]
    return None if None in peaks else max(peak for peak in peaks if peak is not None)


def dispatch(item: Chunk, manifest: Document) -> Document:
    table, first, last = item
    args = [
        "--table",
        table,
        "--seed-index",
        str(first),
        "--last-index",
        str(last),
        "--unit-seconds",
        str(UNIT_SECONDS),
    ]
    return run_unit(
        "play-block",
        args,
        Path("dev-units") / f"{table}-{first:02d}-{last:02d}",
        UNIT_SECONDS,
        manifest,
    )


def supervise(manifest: Document) -> None:
    qualified(manifest)
    with controller_lock(OPERATOR):
        paused = False
        while not production_ready():
            if not can_start(UNIT_SECONDS):
                raise SystemExit("N09 no production admitted before the protected compute cutoff")
            if not paused:
                note("生产等待 N07 和 N08 完整独立结论与双盘原生退出。")
                paused = True
            time.sleep(20)
        if not can_start(UNIT_SECONDS):
            raise SystemExit("N09 reached the protected compute cutoff before admission")
        admission = production_admission(manifest)
        pending = deque(
            item for item in chunk_plan() if chunk_peak(item, manifest, admission) is None
        )
        active: dict[Future[Document], Chunk] = {}
        attempts: Counter[Chunk] = Counter()
        failures: list[Document] = []
        peak = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            while active or (pending and can_start(UNIT_SECONDS)):
                if can_start(UNIT_SECONDS):
                    new = min(
                        len(pending), available_slots(len(active), peak, upstream_closed=True)
                    )
                    if new:
                        batch = [pending.popleft() for _ in range(new)]
                        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                        publish(
                            OPERATOR / "dev-dispatch" / f"{stamp}.json",
                            {
                                "units": batch,
                                "already_active": len(active),
                                "available_bytes": psutil.virtual_memory().available,
                            },
                        )
                        for item in batch:
                            attempts[item] += 1
                            active[pool.submit(dispatch, item, manifest)] = item
                if not active:
                    time.sleep(15)
                    continue
                done, _ = wait(active, timeout=15, return_when=FIRST_COMPLETED)
                for future in done:
                    item = active.pop(future)
                    try:
                        result = future.result()
                        measured = chunk_peak(item, manifest, admission)
                        if result["exit_code"] != 0 or measured is None:
                            raise ValueError(f"missing verified paired block: {result}")
                        peak = max(peak, measured)
                        note(f"DEV {item} 双盘、原生退出 {result['directory']}。")
                    except Exception as error:
                        note(f"DEV {item} 有界退出 {error!r}。")
                        if attempts[item] < 2 and can_start(UNIT_SECONDS):
                            pending.append(item)
                        else:
                            failures.append({"unit": item, "error": repr(error)})
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        publish(
            OPERATOR / f"dev-result-{stamp}.json",
            {
                "pending": list(pending),
                "failed": failures,
                "peak_worker_tree_rss": peak,
            },
        )
        if failures or pending:
            raise SystemExit("N09 saved the complete paired blocks and exact remaining units")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "qualify", "supervise"))
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    manifest = freeze(args.source_commit)
    if args.action == "qualify":
        qualify(manifest)
    elif args.action == "supervise":
        supervise(manifest)


if __name__ == "__main__":
    main()
